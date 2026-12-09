# ==============================================================================
# Proyecto: BlindSpot AI (BS-AI) - Detector de Personas en Puntos Ciegos
# Objetivo: Imprimir la direccion MAC de esta tarjeta ESP32. Se ejecuta en el
#           RECEPTOR para copiar su MAC en MAC_RECEPTOR dentro de emisor.py.
# Integrantes: Diego Martinez Caudillo y Axel Salazar
# ==============================================================================
import network

sta = network.WLAN(network.STA_IF)
sta.active(True)
mac = sta.config("mac")

print("MAC:", ":".join("{:02x}".format(b) for b in mac))
print("Para emisor.py -> MAC_RECEPTOR =", mac)
