# ==============================================================================
# Proyecto: BlindSpot AI (BS-AI) - Auxiliar de estacionamiento inteligente
# Objetivo: ESP32-CAM: capturar imagenes JPEG, detectar movimiento por cambio de
#           tamano entre cuadros, avisar al emisor por UDP y servir /capture (puerto 81).
#           Se carga en la ESP32-CAM como main.py.
# Integrantes: Diego Martinez Caudillo y Axel Salazar
# ==============================================================================

import network, socket, camera, machine, ubinascii, gc, _thread
from machine import Pin
from time import sleep_ms, ticks_ms, ticks_diff

WIFI_SSID = "pruebaesp"
WIFI_PASS = "12345678"
EMISOR_IP = "192.168.137.236"
PUERTO_UDP = 4210
PUERTO_WEB = 81

ENVIO_MS = 200
DET_HOLD_MS = 900
UMBRAL_JPEG = 8.0
CUADROS_CALENTAR = 10

led = Pin(33, Pin.OUT)
led.value(1)

sta = network.WLAN(network.STA_IF)
sta.active(False)
sleep_ms(120)
sta.active(True)
try:
    sta.config(pm=sta.PM_NONE)
except Exception:
    pass

MAC_TXT = ubinascii.hexlify(sta.config('mac'), ':').decode()

udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.setblocking(False)
destino = (EMISOR_IP, PUERTO_UDP)

srv_cam = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv_cam.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv_cam.bind(("0.0.0.0", PUERTO_WEB))
srv_cam.listen(2)
srv_cam.setblocking(False)

lock_cam = _thread.allocate_lock()
ultimo_cuadro = None

t_wifi = None
wifi_previo = False
enviados = 0
t_reporte = ticks_ms()

def revisar_wifi():
    global t_wifi, wifi_previo
    if sta.isconnected():
        if not wifi_previo:
            print("WiFi conectado, IP:", sta.ifconfig()[0])
            wifi_previo = True
        return True
    if wifi_previo:
        print("WiFi perdido")
    wifi_previo = False
    if t_wifi is None or ticks_diff(ticks_ms(), t_wifi) > 8000:
        t_wifi = ticks_ms()
        print("Conectando a", WIFI_SSID, "...")
        try:
            sta.disconnect()
        except Exception:
            pass
        try:
            sta.connect(WIFI_SSID, WIFI_PASS)
        except Exception as e:
            print("Error WiFi:", e)
    return False

def enviar(det):
    global enviados, t_reporte
    if not revisar_wifi():
        return
    try:
        udp.sendto("CAM,{},{}".format(1 if det else 0, MAC_TXT).encode(), destino)
        enviados += 1
    except Exception as e:
        print("Error UDP:", e)

    if ticks_diff(ticks_ms(), t_reporte) >= 5000:
        t_reporte = ticks_ms()
        print("UDP enviados:", enviados, "| det:", int(det), "| RAM:", gc.mem_free())
        enviados = 0

def iniciar_camara():
    try:
        camera.deinit()
    except Exception:
        pass
    camera.init(0, format=camera.JPEG)
    try:
        camera.framesize(camera.FRAME_QVGA)
    except Exception:
        pass
    try:
        camera.quality(14)
    except Exception:
        pass

def atender_cam_web():
    for _ in range(2):
        try:
            cl, _addr = srv_cam.accept()
        except OSError:
            return
        try:
            cl.setblocking(True)
            cl.settimeout(1.2)
            req = cl.recv(512)
            primera = req.split(b"\r\n", 1)[0].split(b" ")
            ruta = primera[1] if len(primera) > 1 else b"/"

            if ruta.startswith(b"/capture") or ruta.startswith(b"/stream"):
                with lock_cam:
                    cuadro = ultimo_cuadro
                if cuadro:
                    cab = (
                        "HTTP/1.1 200 OK\r\n"
                        "Content-Type: image/jpeg\r\n"
                        "Content-Length: {}\r\n"
                        "Cache-Control: no-store\r\n"
                        "Connection: close\r\n\r\n"
                    ).format(len(cuadro)).encode()
                    cl.sendall(cab)
                    cl.sendall(cuadro)
                else:
                    cl.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\nSin cuadro")
            else:
                cl.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\nESP32-CAM OK")
        except Exception:
            pass
        finally:
            try:
                cl.close()
            except Exception:
                pass

def hilo_web_cam():
    while True:
        try:
            atender_cam_web()
        except Exception:
            pass
        sleep_ms(10)

iniciar_camara()
gc.collect()
print("Camara activa en modo JPEG | MAC:", MAC_TXT, "| RAM:", gc.mem_free())
revisar_wifi()

for _ in range(3):
    led.value(0); sleep_ms(100)
    led.value(1); sleep_ms(100)

_thread.start_new_thread(hilo_web_cam, ())

previo_tam = None
cuadros = 0
t_det = None
t_envio = 0
det_previa = None

try:
    while True:
        f = camera.capture()
        ahora = ticks_ms()

        if f:
            with lock_cam:
                ultimo_cuadro = f
            cuadros += 1
            tam = len(f)
            if previo_tam is not None and cuadros > CUADROS_CALENTAR and previo_tam > 0:
                cambio = abs(tam - previo_tam) * 100.0 / previo_tam
                if cambio >= UMBRAL_JPEG:
                    t_det = ahora
            previo_tam = tam
            if cuadros % 25 == 0:
                gc.collect()
        else:
            sleep_ms(15)

        det = (t_det is not None) and (ticks_diff(ahora, t_det) < DET_HOLD_MS)
        led.value(0 if det else 1)

        if det != det_previa or ticks_diff(ahora, t_envio) >= ENVIO_MS:
            enviar(det)
            t_envio = ahora
            det_previa = det

        sleep_ms(20)

except Exception as e:
    print("Error fatal:", e)
    sleep_ms(1000)
    machine.reset()