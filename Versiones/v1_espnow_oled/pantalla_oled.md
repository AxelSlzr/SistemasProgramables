# Interfaz Visual de Cabina (Pantalla OLED SSD1306 + Teléfono)

- **Proyecto:** BlindSpot AI (BS-AI)
- **Objetivo:** Describir la interfaz hombre-máquina de la cabina.
- **Integrantes:** Diego Martínez Caudillo y Axel Salazar

## Pantalla OLED (indicador principal)

Pantalla I2C de 128x64 píxeles conectada al ESP32 receptor (`GPIO 21` SDA, `GPIO 22` SCL, 400 kHz). Muestra los niveles de proximidad con histéresis de 5 cm (`LIBRE`, `PRECAUCION`, `CUIDADO`, `!! ALTO !!`), la distancia en cm, una barra gráfica y la alerta crítica `!! ALARMA !!` al activarse 2 o más sensores. En `ALTO` y `ALARMA` la pantalla se invierte (fondo blanco) para llamar la atención. Solo se redibuja cuando cambia el texto (y como máximo cada 150 ms) para evitar parpadeo.

## Teléfono celular (aviso complementario) en lugar de actuadores

El diseño inicial (`Docs/BlindSpot AI - Sensores y Actuadores.pdf`) contemplaba un semáforo de LEDs tricolor, un buzzer y una ESP32-CAM. En el prototipo final **no se instalaron** y se usó el teléfono del conductor como aviso complementario:

- **Ya hace el trabajo de los actuadores:** pantalla a color (semáforo LED), bocina y vibración (buzzer) y cámara (ESP32-CAM).
- **Costo y tiempo:** no hubo que comprar, soldar ni probar LEDs, resistencias, buzzer ni una tercera tarjeta; se priorizó que los sensores y el enlace ESP-NOW fueran confiables.
- **Menos puntos de falla:** menos piezas soldadas en la placa perforada = menos falsos contactos y menos consumo de la fuente de 5 V.
- **Fácil de ajustar:** cambiar colores, sonidos o mensajes no requiere volver a soldar.
- **Listo para crecer:** `receptor.py` conserva `BUZZER_PIN = None`; para agregar un buzzer basta con cambiarlo a `25` (arquitectura HAL).

> El teléfono **no sustituye a ESP-NOW**. Los celulares no implementan ese protocolo, así que la detección y la alarma siempre viajan de ESP32 a ESP32 y se muestran en la OLED aunque el teléfono esté apagado o sin batería.
