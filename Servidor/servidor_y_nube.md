# Servidor PC, Inteligencia Artificial y Nube

- **Proyecto:** BlindSpot AI (BS-AI)
- **Objetivo:** Documentar el servidor que corre en la PC: lectura de los ESP32, IA YOLOv8, reglas de fusión, registro y conexión a la nube.
- **Integrantes:** Diego Martínez Caudillo y Axel Salazar

## ¿Por qué un servidor en la PC?

- **La IA no cabe en un ESP32:** ~520 KB de RAM contra ~3.2 millones de parámetros de YOLOv8 nano. La PC la ejecuta localmente (*edge computing*): baja latencia, las imágenes no salen de la red y no cuesta nada.
- **Un solo punto que junta todo:** el dashboard ya no depende de que el emisor reciba el aviso UDP de la cámara (que antes dependía de una IP y una MAC escritas a mano). El servidor pide las fotos directamente.

## Hilos del servidor (`servidor_pc.py`)

| Hilo | Qué hace |
| :--- | :--- |
| Lector del emisor | `GET http://EMISOR/data` cada ~0.1 s. Si no responde 8 s, barre la red `x.x.x.2–254` y lo vuelve a encontrar. |
| Lector de la cámara | `GET http://CAM:81/capture` cada ~0.12 s (~5 fotos/s), con la misma auto-búsqueda. |
| IA | YOLOv8 nano (`imgsz=320`, confianza ≥ 35 %); clasifica en vehículo, persona, animal u objeto y dibuja los recuadros. |
| Registro | Agrega una fila a `registro.csv` cada 2 s (fecha, distancia, sensores, alarma, estado de la IA, objetos). |
| Túnel | `ssh -R 80:localhost:8000 nokey@localhost.run`; detecta la URL `https://….lhr.life` y se reconecta si se cae. |
| Alertas | Publica en `https://ntfy.sh/<canal>` (alarma, ALTO, persona cerca, falsa alarma, cajón ocupado, desconexiones), con foto y un mínimo de 20 s entre alertas del mismo tipo. |

## Rutas HTTP (puerto 8000)

| Ruta | Respuesta |
| :--- | :--- |
| `/` | Dashboard (`Interfaz/index.html`) |
| `/data` | JSON del emisor + `ia_estado`, `ia_texto`, `ia_dets`, `ia_fps`, `alarma`, `nube`, `url_publica`, `ntfy_url` |
| `/cam.jpg` | Última foto con los recuadros de la IA |
| `/cam_raw.jpg` | Última foto sin procesar |
| `/registro.csv` | Historial local |

## Nube sin cuentas

- **localhost.run:** túnel SSH inverso cifrado; da una dirección HTTPS pública sin registro y sin abrir puertos del router. La dirección cambia en cada reinicio (se muestra en la consola, en el dashboard y en una alerta).
- **ntfy.sh:** notificaciones push por publicar/suscribir. El nombre del canal es aleatorio y se guarda en `nube_tema.txt` (no se sube al repositorio, porque quien conozca el nombre puede leer las alertas).
- **Degradación elegante:** sin internet, el dashboard local, la IA y el registro siguen funcionando.
