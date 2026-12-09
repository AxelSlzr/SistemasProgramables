# Interfaz: Dashboard Web y Teléfono

- **Proyecto:** BlindSpot AI (BS-AI)
- **Objetivo:** Especificar la interfaz de usuario del sistema: dashboard web en tiempo real y alertas en el celular.
- **Integrantes:** Diego Martínez Caudillo y Axel Salazar

## Dashboard (`index.html`)

Se abre en `http://localhost:8000` (PC), en `http://192.168.137.1:8000` (celular en el hotspot) o en el enlace público del túnel. Pide `/data` continuamente (~8 veces por segundo) y muestra:

| Elemento | Contenido |
| :--- | :--- |
| Encabezado | Estado del emisor, ESP-CAM, IA y nube; enlaces al dashboard público y al canal de alertas; botón de sonido. |
| Banner de alarma | Aparece cuando 2 o más fuentes están activas; indica cuáles. |
| Medidor | Distancia en cm, zona (Libre, Precaución, Cuidado, ¡Alto!), tendencia (acercándose/alejándose) y regla de zonas. |
| Análisis IA | Diagnóstico (`ia_texto`), objetos detectados con su confianza y fps de la IA. |
| Estadísticas | Distancia mínima en 60 s, número de alarmas y tiempo encendido. |
| Sensores | PIR, ultrasónico, infrarrojo y ESP-CAM; se iluminan en rojo cuando están activos. |
| Historial | Gráfica de los últimos 60 s con las zonas de color. |
| Cámara | Imagen de la ESP32-CAM con los recuadros de la IA (~5 por segundo). |
| Eventos | Registro de alarmas, cambios de zona, cambios de la IA y conexiones. |

Lógica en el navegador: histéresis de 5 cm entre zonas, retención de la última distancia válida durante 1.5 s y sonido generado con Web Audio (pitidos más rápidos conforme el objeto se acerca; tono distinto en alarma), que sustituye al buzzer.

## Teléfono

- **Dashboard público:** el mismo dashboard, por HTTPS, desde cualquier lugar.
- **App ntfy:** notificaciones push con la foto de la cámara; al tocarlas se abre el dashboard público.

El teléfono es un complemento: la detección y la alarma se calculan en el servidor y se ven en el dashboard local aunque no haya internet.
