# ==============================================================================
# Proyecto: BlindSpot AI (BS-AI) - Auxiliar de estacionamiento inteligente
# Objetivo: Servidor en la PC: lee sensores y camara, IA local YOLOv8, reglas de
#           fusion, registro CSV, dashboard web, tunel publico y alertas ntfy.
#           Uso: python Servidor/servidor_pc.py   (sin nube: --sin-nube)
#           IA:  pip install ultralytics (la 1a vez descarga yolov8n.pt)
# Integrantes: Diego Martinez Caudillo y Axel Salazar
# ==============================================================================

import csv, json, os, re, secrets, shutil, socket, subprocess, sys, threading, time, urllib.parse, urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---------------- Configuracion ----------------
EMISOR_IP   = "192.168.137.236"   # si cambia, el servidor la busca solo
CAM_IP      = "192.168.137.207"
CAM_PUERTO  = 81
PUERTO_WEB  = 8000

NUBE           = "--sin-nube" not in sys.argv
NTFY_SERVIDOR  = "https://ntfy.sh"
AVISO_PAUSA_S  = 20               # minimo entre alertas del mismo tipo
REGISTRO_CADA_S = 2

MODELO   = "yolov8n.pt"
CONF_MIN = 0.35
VEHICULOS = {"car", "truck", "bus", "motorcycle", "bicycle"}
PERSONAS  = {"person"}
ANIMALES  = {"dog", "cat"}
ES = {"car": "auto", "truck": "camioneta", "bus": "autobus", "motorcycle": "moto",
      "bicycle": "bici", "person": "persona", "dog": "perro", "cat": "gato"}

CFG_DEF = {"precaucion": 150, "cuidado": 80, "alto": 40, "hist": 5,
           "alarma": 100, "n_alarma": 2, "hold": 1500}

AQUI = os.path.dirname(os.path.abspath(__file__))
# index.html junto a este archivo, o en ../Interfaz/ (estructura del repositorio)
INDEX = next((p for p in (os.path.join(AQUI, "index.html"), os.path.join(AQUI, "..", "Interfaz", "index.html"))
              if os.path.exists(p)), os.path.join(AQUI, "index.html"))
REGISTRO = os.path.join(AQUI, "registro.csv")
TOPIC_TXT = os.path.join(AQUI, "nube_tema.txt")


def tema_ntfy():
    """Nombre de canal aleatorio y fijo (se guarda en nube_tema.txt)."""
    try:
        with open(TOPIC_TXT, encoding="utf-8") as f:
            t = f.read().strip()
            if t:
                return t
    except OSError:
        pass
    t = "estacionamiento-" + secrets.token_hex(5)
    with open(TOPIC_TXT, "w", encoding="utf-8") as f:
        f.write(t)
    return t


NTFY_TEMA = tema_ntfy()
NTFY_URL = NTFY_SERVIDOR + "/" + NTFY_TEMA

# ---------------- Estado compartido ----------------
lock = threading.Lock()
st = {
    "emisor_ip": EMISOR_IP, "emisor": None, "t_emisor": 0.0,
    "cam_ip": CAM_IP, "frame": None, "t_frame": 0.0,
    "frame_ia": None, "t_ia": 0.0, "dets": [], "ia_ok": False,
    "ia_msg": "IA cargando...", "ia_fps": 0.0,
    "nube": None if not NUBE else False, "nube_msg": "nube apagada" if not NUBE else "conectando...",
    "url_publica": "", "ntfy_ok": None,
}
hist_dist = deque()   # (t, cm) para calcular tendencia


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def http_get(url, timeout=1.5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def subred(ip):
    return ip.rsplit(".", 1)[0] + "."


def buscar(puerto, ruta, valida, base):
    """Barre la subred buscando el dispositivo (por si el hotspot cambio su IP)."""
    def probar(ip):
        try:
            return ip if valida(http_get("http://%s:%d%s" % (ip, puerto, ruta), 1.0)) else None
        except Exception:
            return None
    ips = [subred(base) + str(i) for i in range(2, 255)]
    with ThreadPoolExecutor(64) as ex:
        for ip in ex.map(probar, ips):
            if ip:
                return ip
    return None


def es_json_emisor(b):
    try:
        return "dist" in json.loads(b)
    except Exception:
        return False


def es_jpeg(b):
    return b[:2] == b"\xff\xd8"


# ---------------- Hilos de lectura ----------------
def hilo_lector(nombre, clave_ip, puerto, ruta, valida, guardar, pausa):
    ultimo_ok = time.time()
    ultimo_scan = 0.0
    avisado = False
    conectado = False
    while True:
        ip = st[clave_ip]
        try:
            b = http_get("http://%s:%d%s" % (ip, puerto, ruta), 2.0)
            if not valida(b):
                raise ValueError("respuesta invalida")
            guardar(b)
            if not conectado:
                log(nombre, "conectado en", ip)
            conectado = True
            ultimo_ok = time.time()
            avisado = False
            time.sleep(pausa)
        except Exception as e:
            ahora = time.time()
            if not avisado and ahora - ultimo_ok > 3:
                log(nombre, "sin respuesta en", ip, "->", e)
                avisado = True
                conectado = False
            if ahora - ultimo_ok > 8 and ahora - ultimo_scan > 30:
                ultimo_scan = ahora
                log("Buscando", nombre, "en la red", subred(ip) + "x ...")
                nueva = buscar(puerto, ruta, valida, ip)
                if nueva:
                    log(nombre, "encontrado en", nueva)
                    st[clave_ip] = nueva
                else:
                    log(nombre, "no encontrado; reintento en 30 s")
            time.sleep(0.4)


def guardar_emisor(b):
    d = json.loads(b)
    ahora = time.time()
    with lock:
        st["emisor"] = d
        st["t_emisor"] = ahora
        if d.get("dist", -1) > 0:
            hist_dist.append((ahora, d["dist"]))
        while hist_dist and ahora - hist_dist[0][0] > 3:
            hist_dist.popleft()


def guardar_frame(b):
    with lock:
        st["frame"] = b
        st["t_frame"] = time.time()


# ---------------- IA local (YOLOv8) ----------------
def hilo_ia():
    try:
        import cv2
        import numpy as np
        from ultralytics import YOLO
        modelo = YOLO(MODELO)
    except Exception as e:
        st["ia_msg"] = "IA no disponible: pip install ultralytics"
        log("IA desactivada ->", e)
        return
    st["ia_ok"] = True
    st["ia_msg"] = "IA lista"
    log("IA YOLOv8 cargada")
    t_visto = 0.0
    while True:
        with lock:
            f, t = st["frame"], st["t_frame"]
        if f is None or t == t_visto:
            time.sleep(0.03)
            continue
        t_visto = t
        img = cv2.imdecode(np.frombuffer(f, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        t0 = time.time()
        try:
            r = modelo.predict(img, conf=CONF_MIN, imgsz=320, verbose=False)[0]
        except Exception as e:
            log("Error IA:", e)
            time.sleep(1)
            continue
        dets = []
        for b in r.boxes:
            cls = r.names[int(b.cls[0])]
            conf = float(b.conf[0])
            x1, y1, x2, y2 = [int(v) for v in b.xyxy[0].tolist()]
            tipo = ("vehiculo" if cls in VEHICULOS else "persona" if cls in PERSONAS
                    else "animal" if cls in ANIMALES else "objeto")
            nombre = ES.get(cls, cls)
            dets.append({"n": nombre, "c": round(conf * 100), "tipo": tipo})
            color = {"vehiculo": (68, 68, 239), "persona": (8, 179, 234),
                     "animal": (22, 115, 249)}.get(tipo, (180, 180, 180))
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            txt = "%s %d%%" % (nombre, conf * 100)
            (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(img, (x1, max(0, y1 - th - 6)), (x1 + tw + 6, y1), color, -1)
            cv2.putText(img, txt, (x1 + 3, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        dt = time.time() - t0
        with lock:
            st["dets"] = sorted(dets, key=lambda x: -x["c"])
            st["t_ia"] = time.time()
            st["ia_fps"] = round(0.8 * st["ia_fps"] + 0.2 * (1 / max(dt, 1e-3)), 1)
            if ok:
                st["frame_ia"] = jpg.tobytes()


# ---------------- Analisis (sensores + camara) ----------------
def tendencia():
    """>0 se acerca, <0 se aleja, 0 estable"""
    if len(hist_dist) < 2:
        return 0
    ahora = time.time()
    viejos = [d for t, d in hist_dist if ahora - t >= 0.8]
    if not viejos:
        return 0
    dd = viejos[-1] - hist_dist[-1][1]
    return 1 if dd > 4 else -1 if dd < -4 else 0


def armar_datos():
    ahora = time.time()
    with lock:
        d = dict(st["emisor"] or {})
        emisor_ok = st["emisor"] is not None and ahora - st["t_emisor"] < 3
        cam_ok = st["frame"] is not None and ahora - st["t_frame"] < 4
        ia_fresca = st["ia_ok"] and ahora - st["t_ia"] < 3
        dets = list(st["dets"]) if ia_fresca else []
        trend = tendencia()
        ia_fps = st["ia_fps"] if ia_fresca else 0
    if not emisor_ok:
        d.update({"pir": 0, "ir": 0, "dist": -1, "up": d.get("up", 0)})
    cfg = d.get("cfg") or CFG_DEF
    d["cfg"] = cfg
    dist = d.get("dist", -1)

    veh = [x for x in dets if x["tipo"] == "vehiculo"]
    per = [x for x in dets if x["tipo"] in ("persona", "animal")]
    relevante = bool(veh or per)

    # cam: -1 offline | 0 vigilando | 1 deteccion
    if not cam_ok:
        cam = -1
    elif ia_fresca:
        cam = 1 if relevante else 0
    else:
        cam = 1 if d.get("cam") == 1 else 0   # deteccion por movimiento (UDP)

    ult = 0 < dist <= cfg["alarma"]
    activos = int(d.get("pir") == 1) + int(d.get("ir") == 1) + int(ult) + int(cam == 1)
    alarma = activos >= cfg["n_alarma"]

    # Reglas de la IA
    cerca = 0 < dist <= cfg["precaucion"]
    if per and 0 < dist <= cfg["cuidado"]:
        est, txt = "persona_cerca", "Cuidado: %s detectada a %d cm" % (per[0]["n"], dist)
    elif 0 < dist <= cfg["alto"] and (veh or not ia_fresca):
        est, txt = "alto_critico", "ALTO: %s a %d cm" % (veh[0]["n"] if veh else "objeto", dist)
    elif cerca and trend > 0:
        est, txt = "vehiculo_acercandose", "%s acercandose (%d cm)" % ((veh[0]["n"] if veh else "Objeto").capitalize(), dist)
    elif ia_fresca and alarma and not relevante:
        est, txt = "falsa_alarma", "Sensores activos, pero la camara no ve vehiculo"
    elif cerca and (veh or not ia_fresca):
        est, txt = "cajon_ocupado", "Cajon ocupado (%d cm)" % dist
    elif veh:
        est, txt = "vehiculo_detectado", "%s a la vista" % veh[0]["n"].capitalize()
    elif per:
        est, txt = "persona_detectada", "%s en la zona" % per[0]["n"].capitalize()
    else:
        est, txt = "libre", "Cajon libre"
    if not emisor_ok:
        txt += " (sin emisor)"
    elif not cam_ok:
        txt += " (solo sensores)"

    d.update({
        "emisor": emisor_ok, "cam": cam, "cam_url": "/cam.jpg" if cam_ok else "",
        "ia_estado": est, "ia_texto": txt, "ia_dets": dets[:5],
        "ia_ok": st["ia_ok"], "ia_msg": st["ia_msg"], "ia_fps": ia_fps,
        "alarma": alarma, "nube": st["nube"], "nube_msg": st["nube_msg"],
        "url_publica": st["url_publica"], "ntfy_url": NTFY_URL if NUBE else "",
    })
    return d


# ---------------- Nube (tunel publico + alertas ntfy) + registro local ----------------
CODIGOS = {"libre": 0, "persona_detectada": 1, "vehiculo_detectado": 2, "cajon_ocupado": 3,
           "vehiculo_acercandose": 4, "falsa_alarma": 5, "persona_cerca": 6, "alto_critico": 7}


def actualizar_nube():
    partes = []
    if st["url_publica"]:
        partes.append("dashboard publico: " + st["url_publica"])
    if st["ntfy_ok"] is True:
        partes.append("alertas: " + NTFY_URL)
    elif st["ntfy_ok"] is False:
        partes.append("alertas sin internet")
    st["nube"] = bool(st["url_publica"] or st["ntfy_ok"])
    st["nube_msg"] = " | ".join(partes) or "conectando..."


def ascii_(s):
    return s.encode("ascii", "ignore").decode()


def avisar(titulo, mensaje, prioridad=3, tags="", foto=None):
    """Manda una notificacion a ntfy.sh (sin cuenta). Con foto si se da."""
    cab = {"Title": ascii_(titulo), "Priority": str(prioridad), "Tags": tags}
    if st["url_publica"]:
        cab["Click"] = st["url_publica"]
    try:
        if foto:
            cab["Filename"] = "camara.jpg"
            cab["Message"] = ascii_(mensaje)
            req = urllib.request.Request(NTFY_URL, data=foto, headers=cab, method="PUT")
        else:
            req = urllib.request.Request(NTFY_URL, data=mensaje.encode("utf-8"), headers=cab, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
        st["ntfy_ok"] = True
    except Exception as e:
        st["ntfy_ok"] = False
        log("Alerta no enviada:", e)
    actualizar_nube()


def hilo_tunel():
    """Publica el dashboard en internet con un tunel SSH gratis (localhost.run)."""
    ssh = shutil.which("ssh")
    if not ssh:
        log("Tunel: no se encontro ssh.exe (Windows > Caracteristicas opcionales > Cliente OpenSSH)")
        return
    cmd = [ssh, "-T", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30",
           "-o", "ExitOnForwardFailure=yes", "-R", "80:localhost:%d" % PUERTO_WEB, "nokey@localhost.run"]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    while True:
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1, creationflags=flags)
            for linea in p.stdout:
                m = re.search(r"https://[\w.-]+\.(?:lhr\.life|localhost\.run)\b", linea)
                if m and "admin.localhost.run" not in m.group(0) and m.group(0) != st["url_publica"]:
                    st["url_publica"] = m.group(0)
                    actualizar_nube()
                    log("NUBE: dashboard publico ->", st["url_publica"])
                    avisar("Dashboard en linea", "Abrelo desde cualquier lugar: " + st["url_publica"],
                           3, "globe_with_meridians")
            p.wait()
        except Exception as e:
            log("Tunel error:", e)
        st["url_publica"] = ""
        actualizar_nube()
        log("Tunel cerrado; reconectando en 10 s")
        time.sleep(10)


def hilo_alertas():
    """Vigila el estado y manda alertas al celular cuando pasa algo importante."""
    ultimo = {}
    prev = {"alarma": False, "ia": "libre", "emisor": None, "cam": None}
    avisar("Auxiliar de estacionamiento", "Servidor iniciado. Aqui llegaran las alertas.", 2, "white_check_mark")

    def puede(tipo):
        if time.time() - ultimo.get(tipo, 0) < AVISO_PAUSA_S:
            return False
        ultimo[tipo] = time.time()
        return True

    while True:
        time.sleep(0.5)
        try:
            d = armar_datos()
        except Exception:
            continue
        with lock:
            foto = st["frame_ia"] or st["frame"] if d["cam"] >= 0 else None
        dist = d.get("dist", -1)
        txt_dist = (" a %d cm" % dist) if dist > 0 else ""
        if d["alarma"] and not prev["alarma"] and puede("alarma"):
            avisar("ALARMA" + txt_dist, d["ia_texto"], 5, "rotating_light", foto)
        ia = d["ia_estado"]
        if ia != prev["ia"]:
            if ia == "alto_critico" and puede(ia):
                avisar("ALTO" + txt_dist, d["ia_texto"], 5, "stop_sign", foto)
            elif ia == "persona_cerca" and puede(ia):
                avisar("Persona cerca", d["ia_texto"], 4, "warning", foto)
            elif ia == "falsa_alarma" and puede(ia):
                avisar("Posible falsa alarma", d["ia_texto"], 3, "grey_question", foto)
            elif ia == "cajon_ocupado" and puede(ia):
                avisar("Cajon ocupado", d["ia_texto"], 2, "car", foto)
        if prev["emisor"] is not None and d["emisor"] != prev["emisor"] and puede("emisor"):
            avisar("Emisor " + ("en linea" if d["emisor"] else "desconectado"), "Sensores ESP32", 3, "electric_plug")
        cam_on = d["cam"] >= 0
        if prev["cam"] is not None and cam_on != prev["cam"] and puede("cam"):
            avisar("Camara " + ("en linea" if cam_on else "desconectada"), "ESP32-CAM", 3, "camera")
        prev.update({"alarma": d["alarma"], "ia": ia, "emisor": d["emisor"], "cam": cam_on})


def hilo_registro():
    nuevo = not os.path.exists(REGISTRO)
    while True:
        try:
            d = armar_datos()
            with open(REGISTRO, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if nuevo:
                    w.writerow(["fecha", "dist_cm", "pir", "ir", "cam", "alarma", "ia_estado", "ia_texto", "objetos"])
                    nuevo = False
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), d.get("dist", -1), d.get("pir", 0),
                            d.get("ir", 0), d["cam"], int(d["alarma"]), d["ia_estado"], d["ia_texto"],
                            " ".join("%s:%d" % (x["n"], x["c"]) for x in d["ia_dets"])])
        except Exception as e:
            log("Error registro:", e)
        time.sleep(REGISTRO_CADA_S)


# ---------------- Servidor web ----------------
class Web(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def enviar(self, code, tipo, cuerpo):
        try:
            self.send_response(code)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(cuerpo)
        except (ConnectionError, OSError):
            pass

    def do_GET(self):
        ruta = self.path.split("?", 1)[0]
        if ruta in ("/", "/index.html"):
            try:
                with open(INDEX, "rb") as f:
                    self.enviar(200, "text/html; charset=utf-8", f.read())
            except OSError:
                self.enviar(500, "text/plain", b"Falta index.html junto a servidor_pc.py")
        elif ruta == "/data":
            self.enviar(200, "application/json", json.dumps(armar_datos()).encode())
        elif ruta in ("/cam.jpg", "/cam_raw.jpg"):
            with lock:
                ia_ok = st["frame_ia"] is not None and time.time() - st["t_ia"] < 2
                img = st["frame_ia"] if (ia_ok and ruta == "/cam.jpg") else st["frame"]
            if img:
                self.enviar(200, "image/jpeg", img)
            else:
                self.enviar(503, "text/plain", b"Sin imagen de la ESP32-CAM")
        elif ruta == "/registro.csv":
            try:
                with open(REGISTRO, "rb") as f:
                    self.enviar(200, "text/csv; charset=utf-8", f.read())
            except OSError:
                self.enviar(404, "text/plain", b"Aun no hay registro")
        else:
            self.enviar(404, "text/plain", b"404")


def ips_locales():
    try:
        return sorted({i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)})
    except Exception:
        return []


if __name__ == "__main__":
    hilos = [
        (hilo_lector, ("Emisor", "emisor_ip", 80, "/data", es_json_emisor, guardar_emisor, 0.1)),
        (hilo_lector, ("ESP32-CAM", "cam_ip", CAM_PUERTO, "/capture", es_jpeg, guardar_frame, 0.12)),
        (hilo_ia, ()), (hilo_registro, ()),
    ]
    if NUBE:
        hilos += [(hilo_tunel, ()), (hilo_alertas, ())]
        log("Alertas al celular: instala la app 'ntfy' y suscribete a:", NTFY_TEMA)
        log("  (o abre en el navegador:", NTFY_URL + ")")
    else:
        log("Nube apagada (--sin-nube)")
    for fn, args in hilos:
        threading.Thread(target=fn, args=args, daemon=True).start()
    ThreadingHTTPServer.allow_reuse_address = False   # en Windows evita 2 servidores en el mismo puerto
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", PUERTO_WEB), Web)
    except OSError:
        log("ERROR: el puerto %d ya esta ocupado. Cierra el otro servidor_pc.py y vuelve a correrlo." % PUERTO_WEB)
        sys.exit(1)
    log("Dashboard: http://localhost:%d" % PUERTO_WEB)
    for ip in ips_locales():
        log("  desde el celular: http://%s:%d" % (ip, PUERTO_WEB))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("Servidor detenido")
