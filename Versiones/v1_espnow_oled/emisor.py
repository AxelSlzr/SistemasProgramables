# ==============================================================================
# Proyecto: BlindSpot AI (BS-AI) - Detector de Personas en Puntos Ciegos
# Objetivo: Leer sensores PIR SR501, ultrasonico HC-SR04 e IR TCRT5000, filtrar
#           mediciones y enviarlas por ESP-NOW al modulo receptor.
# Integrantes: Diego Martinez Caudillo y Axel Salazar
# ==============================================================================

import network, espnow, machine
from machine import Pin, time_pulse_us
from time import sleep_ms, sleep_us, ticks_ms, ticks_diff

PIR_PIN  = 27
TRIG_PIN = 5
ECHO_PIN = 18
IR_PIN   = 26

MAC_RECEPTOR = b'\x6c\xc8\x40\x55\x4e\xa0'  # 6c:c8:40:55:4e:a0

DIST_MIN_CM = 2
DIST_MAX_CM = 450
TIMEOUT_US  = 35000
PIR_HOLD_MS = 5000      # el PIR se mantiene activo este tiempo tras el ultimo movimiento

pir  = Pin(PIR_PIN, Pin.IN)
trig = Pin(TRIG_PIN, Pin.OUT)
echo = Pin(ECHO_PIN, Pin.IN)
ir   = Pin(IR_PIN, Pin.IN)

sta = network.WLAN(network.STA_IF)
sta.active(True)
en = espnow.ESPNow()
en.active(True)
en.add_peer(MAC_RECEPTOR)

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
    lecturas = []
    for _ in range(3):
        c = una_lectura()
        if c is not None:
            lecturas.append(c)
        sleep_ms(30)
    if len(lecturas) < 2:
        return -1
    lecturas.sort()
    return lecturas[len(lecturas) // 2]

ultimo_pir = None

try:
    while True:
        if pir.value() == 1:
            ultimo_pir = ticks_ms()
        movimiento = (ultimo_pir is not None and
                      ticks_diff(ticks_ms(), ultimo_pir) < PIR_HOLD_MS)

        obstaculo = ir.value() == 1
        dist = leer_distancia_cm()

        msg = "{},{:.1f},{}".format(1 if movimiento else 0, dist, 1 if obstaculo else 0)
        try:
            en.send(MAC_RECEPTOR, msg)
            print("Enviado:", msg)
        except Exception as e:
            print("Error al enviar:", e)

        sleep_ms(50)

except Exception as e:
    print("Error fatal:", e)
    sleep_ms(1000)
    machine.reset()