# Arquitectura de Comunicación Directa (ESP-NOW)

- **Proyecto:** BlindSpot AI (BS-AI)
- **Objetivo:** Documentar el protocolo de comunicación peer-to-peer entre los microcontroladores ESP32.
- **Integrantes:** Diego Martínez Caudillo y Axel Salazar

> La carpeta se llama `Servidor/` por la plantilla del curso, pero el sistema **no usa servidor**: las dos tarjetas se comunican directamente entre sí por ESP-NOW.

## ¿Qué es ESP-NOW?

Protocolo inalámbrico de Espressif que envía tramas cortas (hasta 250 bytes) de un ESP32 a otro identificándolos por su dirección MAC. Usa la misma radio de 2.4 GHz del Wi-Fi, pero **sin router, sin IP, sin internet y sin emparejamiento**.

## ¿Por qué ESP-NOW?

| Criterio | Cable | Wi-Fi + router | Bluetooth BLE | **ESP-NOW** |
| :--- | :--- | :--- | :--- | :--- |
| Necesita infraestructura | Cableado por la carrocería | Router / punto de acceso | Emparejamiento | **Ninguna** |
| Latencia típica | Muy baja | Cientos de ms | Decenas de ms | **Pocos ms** |
| Qué pasa si falla algo externo | — | Se cae el sistema con el router | Hay que reconectar | **No depende de nada externo** |
| Complejidad en MicroPython | Baja | Media | Alta | **Baja** (`espnow` integrado) |

## Cómo está implementado

| Paso | Emisor (`HAL/emisor.py`) | Receptor (`HAL/receptor.py`) |
| :--- | :--- | :--- |
| 1. Radio | `network.WLAN(STA_IF).active(True)` sin conectarse a red | Igual |
| 2. ESP-NOW | `espnow.ESPNow().active(True)` | Igual |
| 3. Peer | `add_peer(MAC_RECEPTOR)` → `6c:c8:40:55:4e:a0` | No necesita registrar al emisor para recibir |
| 4. Datos | `send(MAC_RECEPTOR, "pir,dist,ir")` | `recv(500)` con tiempo límite de 500 ms |
| 5. Fallas | Si `send` falla, lo reporta y sigue; si hay error fatal, `machine.reset()` | Si pasan > 2 s sin tramas → pantalla `SIN SENAL / Revisa el emisor` |

## Trama

Texto CSV, menos de 15 bytes, por ejemplo `1,75.4,0`:

| Campo | Significado |
| :--- | :--- |
| `pir` | `1` = hubo movimiento en los últimos 5 s; `0` = sin movimiento |
| `dist` | Distancia en cm (mediana de 3 lecturas); `-1.0` = sin eco o fuera de rango |
| `ir` | `1` = obstáculo cercano; `0` = despejado |

**Frecuencia real:** el emisor espera 50 ms entre envíos, pero cada ciclo incluye además las 3 lecturas del ultrasónico (30 ms entre cada una), así que se envía una trama cada ~150–250 ms (4 a 7 por segundo). Con el límite de 2 s del receptor, tendrían que perderse unas 8 tramas seguidas para que aparezca `SIN SENAL`.

## Notas

- Ambas tarjetas deben estar en el mismo canal Wi-Fi; como ninguna se conecta a una red, las dos usan el canal por defecto y no hay que configurar nada.
- Si se cambia la tarjeta receptora, hay que leer su nueva MAC con `HAL/obtener_mac.py` y actualizar `MAC_RECEPTOR` en `emisor.py`.
- Los teléfonos celulares no pueden hablar ESP-NOW; por eso la alarma siempre viaja de ESP32 a ESP32 y el teléfono solo es un aviso complementario (ver `Interfaz/pantalla_oled.md`).
