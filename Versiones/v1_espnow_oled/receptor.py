# ==============================================================================
# Proyecto: BlindSpot AI (BS-AI) - Detector de Personas en Puntos Ciegos
# Objetivo: Recibir datos via ESP-NOW, calcular zonas de riesgo con histeresis,
#           fusionar los 3 sensores y mostrar alertas en pantalla OLED.
# Integrantes: Diego Martinez Caudillo y Axel Salazar
# ==============================================================================
import network, espnow, machine
from machine import Pin, I2C
from time import sleep_ms, ticks_ms, ticks_diff
import ssd1306

# ==================================
# CONFIGURACION (cm)
# ==================================
ZONA_PRECAUCION = 150
ZONA_CUIDADO    = 80
ZONA_ALTO       = 40
HISTERESIS_CM   = 5
SIN_SENAL_MS    = 2000
HOLD_MS         = 1500

ALARMA_DIST_CM  = 100
SENSORES_ALARMA = 2
BUZZER_PIN      = None   # ejemplo: 25

buzzer = Pin(BUZZER_PIN, Pin.OUT) if BUZZER_PIN is not None else None

def sonar(si):
    if buzzer is not None:
        buzzer.value(1 if si else 0)

# ==================================
# WIFI + ESP-NOW
# ==================================
sta = network.WLAN(network.STA_IF)
sta.active(True)
en = espnow.ESPNow()
en.active(True)
sleep_ms(500)

# ==================================
# OLED
# ==================================
i2c = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)
oled = None
invertida = False
ultimo_texto = None
ultimo_dibujo = 0

def iniciar_oled():
    global oled, invertida, ultimo_texto
    try:
        oled = ssd1306.SSD1306_I2C(128, 64, i2c)
        invertida = False
        ultimo_texto = None
    except Exception as e:
        print("Error OLED:", e)

def invertir(si):
    global invertida
    if si == invertida:
        return
    try:
        oled.write_cmd(0xA7 if si else 0xA6)
        invertida = si
    except Exception as e:
        print("Error invertir:", e)

def mostrar(m1, m2="", m3="", m4=""):
    global ultimo_texto, ultimo_dibujo
    texto = (m1, m2, m3, m4)
    if texto == ultimo_texto:
        return
    if ticks_diff(ticks_ms(), ultimo_dibujo) < 150:
        return
    try:
        oled.fill(0)
        oled.text(m1, 0, 0)
        oled.text(m2, 0, 16)
        oled.text(m3, 0, 32)
        oled.text(m4, 0, 48)
        oled.show()
        ultimo_texto = texto
        ultimo_dibujo = ticks_ms()
    except Exception as e:
        print("Error al dibujar:", e)
        iniciar_oled()

def barra(dist):
    llenos = int((1 - min(dist, ZONA_PRECAUCION) / ZONA_PRECAUCION) * 16)
    return "#" * llenos + "-" * (16 - llenos)

# ==================================
# ZONAS CON HISTERESIS
# ==================================
NIVEL = {"LIBRE": 0, "PRECAUCION": 1, "CUIDADO": 2, "ALTO": 3}
LIM = {"PRECAUCION": ZONA_PRECAUCION, "CUIDADO": ZONA_CUIDADO, "ALTO": ZONA_ALTO}
TEXTO_ZONA = {"LIBRE": "LIBRE", "PRECAUCION": "PRECAUCION",
              "CUIDADO": "CUIDADO", "ALTO": "!! ALTO !!"}

def zona_base(d):
    if d <= ZONA_ALTO:
        return "ALTO"
    if d <= ZONA_CUIDADO:
        return "CUIDADO"
    if d <= ZONA_PRECAUCION:
        return "PRECAUCION"
    return "LIBRE"

def calcular_zona(d, actual):
    nueva = zona_base(d)
    if NIVEL[nueva] < NIVEL[actual] and d <= LIM[actual] + HISTERESIS_CM:
        return actual
    return nueva

# ==================================
# INICIO
# ==================================
iniciar_oled()
mostrar("AUXILIAR ESTAC.", "ESP-NOW ACTIVO", "Esperando datos...")
print("Esperando datos...")

ultimo_dato = ticks_ms()
ultima_valida = None
t_valida = 0
zona_actual = "LIBRE"

# ==================================
# LOOP
# ==================================
try:
    while True:
        mac, msg = en.recv(500)

        if msg is None:
            if ticks_diff(ticks_ms(), ultimo_dato) > SIN_SENAL_MS:
                sonar(False)
                invertir(False)
                mostrar("SIN SENAL", "Revisa el emisor")
            continue

        ultimo_dato = ticks_ms()

        try:
            pir_s, dist_s, ir_s = msg.decode().split(",")
            dist_raw = float(dist_s)
            ahora = ticks_ms()

            if dist_raw > 0:
                dist = dist_raw
                ultima_valida = dist
                t_valida = ahora
            elif ultima_valida is not None and ticks_diff(ahora, t_valida) <= HOLD_MS:
                dist = ultima_valida
            else:
                dist = -1
            valida = dist > 0

            pir_on = pir_s == "1"
            ir_on = ir_s == "1"
            ultra_on = valida and dist <= ALARMA_DIST_CM

            activos = []
            if pir_on:
                activos.append("PIR")
            if ultra_on:
                activos.append("ULT")
            if ir_on:
                activos.append("IR")

            dist_txt = "{:.0f} cm".format(dist) if valida else "---"

            if len(activos) >= SENSORES_ALARMA:
                invertir(True)
                sonar((ticks_ms() // 250) % 2 == 0)
                mostrar("!! ALARMA !!",
                        "+".join(activos),
                        "Dist: " + dist_txt,
                        "Sensores: {}/3".format(len(activos)))
            else:
                sonar(False)
                pir_txt = "SI" if pir_on else "NO"
                ir_txt = "SI" if ir_on else "NO"

                if not valida:
                    zona_actual = "LIBRE"
                    invertir(False)
                    mostrar("SIN OBSTACULO", "(sin eco)", "",
                            "PIR:{} IR:{}".format(pir_txt, ir_txt))
                else:
                    zona_actual = calcular_zona(dist, zona_actual)
                    invertir(zona_actual == "ALTO")
                    mostrar(TEXTO_ZONA[zona_actual],
                            "Dist: " + dist_txt,
                            barra(dist),
                            "PIR:{} IR:{}".format(pir_txt, ir_txt))

            print("Recibido:", msg, "| activos:", activos)

        except Exception as e:
            print("Error al procesar:", e)

except Exception as e:
    print("Error fatal:", e)
    sleep_ms(1000)
    machine.reset()