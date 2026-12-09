# BlindSpot AI (BS-AI) — Auxiliar de Estacionamiento Inteligente con Sensores, Visión Artificial y Nube

- **Institución:** Tecnológico Nacional de México — Instituto Tecnológico de León
- **Carrera:** Ingeniería en Sistemas Computacionales
- **Materia:** Sistemas Programables
- **Asesora:** Ma. Verónica Tapia Ibarra
- **Proyecto:** BlindSpot AI (BS-AI) — Auxiliar de estacionamiento que no solo mide, también entiende lo que tiene enfrente
- **Objetivo:** Detectar a tiempo vehículos, personas u obstáculos al estacionarse combinando tres sensores (ultrasónico HC-SR04, PIR SR501 e infrarrojo) con visión artificial (ESP32-CAM + YOLOv8), alertando en un dashboard web en tiempo real, en internet y en el celular.
- **Integrantes:**
  - Diego Martínez Caudillo
  - Axel Salazar
- **Video demostrativo:** <https://youtu.be/e1yDdBYt5DE>
- **Repositorio:** <https://github.com/AxelSlzr/SistemasProgramables>
- **Reporte final:** [`Docs/Reporte Final.docx`](Docs/Reporte%20Final.docx) · [PDF](Docs/Reporte%20Final.pdf)

---

## Cómo funciona

![Diagrama del sistema](Docs/diagrama_sistema.png)

```
 MÓDULO EMISOR (ESP32)            SERVIDOR PC (hotspot "pruebaesp")         SALIDAS
 PIR · HC-SR04 · IR  ──HTTP /data──►  Lectores ─► IA YOLOv8 ─► Reglas  ──►  Dashboard web (:8000)
        ▲ UDP "CAM,det,mac"           Registro CSV · Servidor web       ──►  Internet (túnel SSH)
 MÓDULO CÁMARA (ESP32-CAM) ─HTTP /capture─►                             ──►  Celular (alertas ntfy)
```

1. El **emisor** lee los tres sensores y publica un JSON en `http://IP/data`.
2. La **ESP32-CAM** toma fotos, detecta movimiento y las comparte en `http://IP:81/capture`; además avisa al emisor por UDP.
3. El **servidor en la PC** junta todo, corre la **IA YOLOv8** sobre las fotos, aplica las **reglas de fusión** (alarma si 2 o más fuentes coinciden), guarda un **registro** y sirve el **dashboard**.
4. Si la PC tiene internet, publica el dashboard con un **túnel SSH** (localhost.run) y manda **alertas con foto** al celular (ntfy). Sin internet todo sigue funcionando en local.

## ¿Por qué usamos lo que usamos?

| Decisión | Por qué |
| :--- | :--- |
| **ESP32** | Barato, WiFi integrado y programable en MicroPython. |
| **3 sensores + cámara** | Cada uno cubre lo que al otro le falta; la alarma necesita **2 o más** fuentes (votación) para evitar falsas alarmas. |
| **Histéresis 5 cm + hold 1.5 s** | El indicador no parpadea en el límite de una zona ni se pierde si falla un eco. |
| **ESP32-CAM aparte + UDP** | Procesar imágenes consume mucha memoria; separada, los sensores siguen en tiempo real. UDP es ligero: si se pierde un aviso, el siguiente llega en 200 ms. |
| **IA en la PC (edge computing)** | Un ESP32 tiene ~520 KB de RAM; YOLOv8 nano (~3.2 M parámetros, 6 MB) corre en CPU a ~7 fps. Sin latencia de internet, sin subir imágenes y sin costo. |
| **Túnel SSH + ntfy** | No había internet estable ni se podían crear cuentas: ambos funcionan **sin registro** y el SSH ya viene en Windows. |
| **Registro CSV local** | Si se cae internet no se pierde ningún dato. |

## Evolución del proyecto

La primera versión (en [`Versiones/v1_espnow_oled/`](Versiones/v1_espnow_oled/)) enlazaba dos ESP32 por **ESP-NOW** y mostraba la alerta en una **pantalla OLED**. Se evolucionó a WiFi con servidor porque ESP-NOW solo admite mensajes de 250 bytes (no imágenes) y la IA necesita la potencia de una PC. El dashboard sustituye a la OLED y el sonido del navegador al buzzer. Detalles en la sección 4.8 del reporte.

---

## Estructura del Repositorio

- `HAL/`: Código MicroPython de las tarjetas.
  - `emisor.py`: Lectura de PIR (retención 2 s), HC-SR04 (2 lecturas promediadas) e IR; servidor HTTP `/data` (JSON); recepción UDP del estado de la cámara con validación de MAC.
  - `camara.py`: ESP32-CAM en JPEG QVGA; detección de movimiento por cambio de tamaño JPEG (≥ 8 %); aviso UDP cada 200 ms; servidor `/capture` en el puerto 81 en un hilo aparte.
- `Servidor/`: `servidor_pc.py` (lectores con auto-búsqueda de IP, IA YOLOv8, reglas de fusión, registro CSV, servidor web, túnel y alertas) y su documentación ([`servidor_y_nube.md`](Servidor/servidor_y_nube.md)).
- `Interfaz/`: Dashboard web `index.html` y su documentación ([`dashboard.md`](Interfaz/dashboard.md)).
- `Docs/`: Reporte final (Word y PDF), diagrama, especificación de sensores y actuadores y guion del video.
- `Versiones/v1_espnow_oled/`: Primera versión con ESP-NOW y OLED (historial del proyecto).
- `requirements.txt`: Herramientas de la PC (carga de firmware e IA).

---

## Tabla de Conexiones (HAL)

| Nodo | Componente | Pin / Puerto | Protocolo / Modo | Función |
| :--- | :--- | :--- | :--- | :--- |
| **Emisor** | Sensor PIR SR501 | `GPIO 27` | Entrada digital | Movimiento; aviso retenido 2 s |
| **Emisor** | HC-SR04 `TRIG` | `GPIO 5` | Salida digital | Pulso de disparo de 10 µs |
| **Emisor** | HC-SR04 `ECHO` | `GPIO 18` | Entrada digital | Tiempo de rebote (límite 18 ms ≈ 3 m) |
| **Emisor** | Sensor infrarrojo | `GPIO 26` | Entrada digital | 1 = obstáculo cercano |
| **Emisor** | Radio WiFi | TCP `80` / UDP `4210` | HTTP / UDP | Sirve `/data`; recibe `CAM,det,mac` |
| **Cámara** | OV2640 | Bus interno | Captura JPEG | QVGA 320×240, calidad 14 |
| **Cámara** | LED integrado | `GPIO 33` | Salida digital | Encendido = detección |
| **Cámara** | Radio WiFi | TCP `81` | HTTP | Sirve `/capture` |
| **PC** | Servidor web | TCP `8000` | HTTP | `/`, `/data`, `/cam.jpg`, `/registro.csv` |
| **PC** | Nube | SSH / HTTPS | Salida a internet | localhost.run y ntfy.sh |

---

## Zonas y Alarma

| Estado | Condición | Dashboard |
| :--- | :--- | :--- |
| **LIBRE** | > 150 cm o sin eco | Medidor verde |
| **PRECAUCIÓN** | 81 – 150 cm | Medidor amarillo, tono lento |
| **CUIDADO** | 41 – 80 cm | Medidor naranja, tono rápido |
| **¡ALTO!** | ≤ 40 cm | Medidor rojo, tono muy rápido |
| **ALARMA** | ≥ 2 fuentes activas (`PIR`, `IR`, `ULT ≤ 100 cm`, `CAM`) | Banner rojo + evento + alerta al celular |

Estados de la IA: `persona_cerca`, `alto_critico`, `vehiculo_acercandose`, `falsa_alarma`, `cajon_ocupado`, `vehiculo_detectado`, `persona_detectada`, `libre` (ver sección 7.2 del reporte).

---

## Instalación y Ejecución

1. En la PC, instala las herramientas y la IA:
   ```bash
   pip install -r requirements.txt
   ```
2. Activa la **zona con cobertura inalámbrica** de Windows con la red `pruebaesp` (o cambia `WIFI_SSID` / `WIFI_PASS` en `HAL/emisor.py` y `HAL/camara.py`).
3. Graba MicroPython en el **emisor** (ESP32 genérico) y carga su programa (cambia `COM3` por tu puerto):
   ```bash
   mpremote connect COM3 cp HAL/emisor.py :main.py
   mpremote connect COM3 cp Interfaz/index.html :index.html   # opcional: dashboard directo desde el ESP
   ```
4. Graba en la **ESP32-CAM** un firmware de MicroPython con soporte de cámara y carga su programa:
   ```bash
   mpremote connect COM4 cp HAL/camara.py :main.py
   ```
   Al arrancar imprime su MAC: cópiala en `MAC_CAM_TXT` de `HAL/emisor.py`.
5. Arranca el servidor en la PC:
   ```bash
   python Servidor/servidor_pc.py
   ```
   Abre `http://localhost:8000`. En la consola aparecen el **enlace público** (`https://….lhr.life`) y el **canal de alertas**: instala la app **ntfy** en el celular y suscríbete a ese canal. Para trabajar sin nube: `python Servidor/servidor_pc.py --sin-nube`.

> Si el hotspot asigna otras IP a los ESP32, el servidor las encuentra solo en la red.
