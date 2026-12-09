# ==============================================================================
# Proyecto: BlindSpot AI (BS-AI) - Auxiliar de estacionamiento inteligente
# Objetivo: Leer PIR SR501, ultrasonico HC-SR04 e IR, publicar los datos por WiFi
#           en JSON (http://IP/data) y recibir por UDP el estado de la ESP32-CAM.
#           Se carga en la ESP32 como main.py (opcional: index.html para el dashboard).
# Integrantes: Diego Martinez Caudillo y Axel Salazar
# ==============================================================================

import network, machine, socket, json, ubinascii
from machine import Pin, time_pulse_us
from time import sleep_ms, sleep_us, ticks_ms, ticks_diff

PIR_PIN  = 27
TRIG_PIN = 5
ECHO_PIN = 18
IR_PIN   = 26

DIST_MIN_CM = 2
DIST_MAX_CM = 450
TIMEOUT_US  = 18000
PIR_HOLD_MS = 2000

WIFI_SSID      = "pruebaesp"
WIFI_PASS      = "12345678"
CAM_STREAM_URL = "http://192.168.137.207:81/capture"
CAM_TIMEOUT_MS = 6000
CAM_UDP_PUERTO = 4210
MAC_CAM_TXT    = "ec:e3:34:d6:9e:3c"

CFG = {
    "precaucion": 150,
    "cuidado": 80,
    "alto": 40,
    "hist": 5,
    "alarma": 100,
    "n_alarma": 2,
    "hold": 1500,
}

pir  = Pin(PIR_PIN, Pin.IN)
trig = Pin(TRIG_PIN, Pin.OUT)
echo = Pin(ECHO_PIN, Pin.IN)
ir   = Pin(IR_PIN, Pin.IN)

sta = network.WLAN(network.STA_IF)
sta.active(False)
sleep_ms(100)
sta.active(True)
try:
    sta.config(pm=sta.PM_NONE)
except Exception:
    pass

print("Conectando Emisor a", WIFI_SSID, "...")
sta.connect(WIFI_SSID, WIFI_PASS)
t0_wifi = ticks_ms()
while not sta.isconnected() and ticks_diff(ticks_ms(), t0_wifi) < 15000:
    sleep_ms(200)

IP = sta.ifconfig()[0] if sta.isconnected() else "0.0.0.0"
print("Dashboard listo -> http://" + IP + ":80")
print("MAC STA de este emisor:", ubinascii.hexlify(sta.config('mac'), ':').decode())

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("0.0.0.0", 80))
srv.listen(4)
srv.setblocking(False)

udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("0.0.0.0", CAM_UDP_PUERTO))
udp.setblocking(False)

est_pir = 0
est_ir = 0
est_dist = -1.0
t_cam = None
cam_det = False
t_inicio = ticks_ms()

def json_datos():
    ahora = ticks_ms()
    cam = -1
    if t_cam is not None and ticks_diff(ahora, t_cam) < CAM_TIMEOUT_MS:
        cam = 1 if cam_det else 0
    return json.dumps({
        "pir": est_pir,
        "dist": round(est_dist, 1),
        "ir": est_ir,
        "cam": cam,
        "oled": False,
        "ok": 0,
        "fail": 0,
        "up": ticks_diff(ahora, t_inicio) // 1000,
        "cam_url": CAM_STREAM_URL,
        "cfg": CFG,
    })

def responder(cl, estado, tipo, cuerpo=None, largo=None):
    cab = "HTTP/1.1 {}\r\nContent-Type: {}\r\nCache-Control: no-store\r\nConnection: close\r\n".format(estado, tipo)
    if largo is not None:
        cab += "Content-Length: {}\r\n".format(largo)
    cl.sendall(cab.encode() + b"\r\n")
    if cuerpo:
        cl.sendall(cuerpo)

def atender_web():
    for _ in range(4):
        try:
            cl, _addr = srv.accept()
        except OSError:
            return
        try:
            cl.setblocking(True)
            cl.settimeout(1.5)
            req = cl.recv(1024)
            partes = req.split(b"\r\n", 1)[0].split(b" ")
            ruta = partes[1] if len(partes) > 1 else b"/"

            if ruta.startswith(b"/data"):
                cuerpo = json_datos().encode()
                responder(cl, "200 OK", "application/json", cuerpo, len(cuerpo))
            elif ruta == b"/" or ruta.startswith(b"/index"):
                try:
                    f = open("index.html", "rb")
                except OSError:
                    responder(cl, "500 Error", "text/plain", b"Falta index.html en el ESP")
                else:
                    responder(cl, "200 OK", "text/html; charset=utf-8")
                    buf = bytearray(1024)
                    while True:
                        n = f.readinto(buf)
                        if not n:
                            break
                        cl.sendall(buf[:n] if n < len(buf) else buf)
                    f.close()
            else:
                responder(cl, "404 Not Found", "text/plain", b"404")
        except Exception as e:
            print("Error web:", e)
        finally:
            cl.close()

def revisar_udp():
    global t_cam, cam_det
    for _ in range(12):
        try:
            data, addr = udp.recvfrom(128)
        except OSError:
            break
        try:
            txt = data.decode().strip()
            p = txt.split(",")
            if len(p) >= 3 and p[0] == "CAM" and p[2].lower() == MAC_CAM_TXT:
                det = p[1] == "1"
                if t_cam is None or det != cam_det:
                    print("CAM ({}): {}".format(addr[0], "MOVIMIENTO" if det else "nada"))
                cam_det = det
                t_cam = ticks_ms()
        except Exception as e:
            print("Error UDP:", e, data)

def esperar(ms):
    t0 = ticks_ms()
    while ticks_diff(ticks_ms(), t0) < ms:
        atender_web()
        revisar_udp()
        sleep_ms(2)

def una_lectura():
    trig.value(0)
    sleep_us(5)
    trig.value(1)
    sleep_us(10)
    trig.value(0)
    d = time_pulse_us(echo, 1, TIMEOUT_US)
    if d <= 0:
        return None
    cm = d * 0.0343 / 2
    if cm < DIST_MIN_CM or cm > DIST_MAX_CM:
        return None
    return cm

def leer_distancia_cm():
    c1 = una_lectura()
    esperar(8)
    c2 = una_lectura()
    if c1 is not None and c2 is not None:
        return (c1 + c2) * 0.5
    if c1 is not None:
        return c1
    if c2 is not None:
        return c2
    return -1

ultimo_pir = None

try:
    while True:
        revisar_udp()

        if pir.value() == 1:
            ultimo_pir = ticks_ms()
        movimiento = (ultimo_pir is not None and
                      ticks_diff(ticks_ms(), ultimo_pir) < PIR_HOLD_MS)
        obstaculo = ir.value() == 1
        dist = leer_distancia_cm()

        est_pir = 1 if movimiento else 0
        est_ir = 1 if obstaculo else 0
        est_dist = dist

        esperar(15)

except Exception as e:
    print("Error fatal:", e)
    sleep_ms(1000)
    machine.reset()