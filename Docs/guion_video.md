# Guion del video demostrativo

- **Proyecto:** BlindSpot AI (BS-AI)
- **Objetivo:** Texto narrado del video (máximo 6 minutos), con el minuto de cada parte.
- **Integrantes:** Diego Martínez Caudillo y Axel Salazar

```text
GUION PARA GRABAR (sigue el video 'video_con_guia.mp4')
Duración total: 5:45

[0:00] ¿Cuántos de ustedes han rayado una defensa al estacionarse?

[0:06] Los sensores de reversa comunes solo hacen bip. No saben si atrás hay una pared, otro carro o un niño. Nosotros hicimos un auxiliar de estacionamiento que no solo mide: también entiende lo que tiene enfrente.

[0:22] Es un sistema con dos ESP32: uno con sensores y otro con cámara. Los dos mandan sus datos a una computadora que funciona como cerebro; ahí corre una inteligencia artificial que reconoce vehículos y personas.

[0:38] Todo se ve en un dashboard en tiempo real, se puede consultar desde internet y manda alertas con foto al celular.

[0:49] Elegimos el ESP32 porque es barato, trae WiFi integrado y se programa en MicroPython, así que pudimos desarrollar rápido.

[0:58] Ningún sensor es perfecto por sí solo, así que cada uno cubre lo que al otro le falta. El ultrasónico mide la distancia exacta, de 2 centímetros a más de 4 metros. El infrarrojo detecta obstáculos muy cercanos, justo donde el ultrasónico puede fallar con superficies blandas o inclinadas. Y el PIR detecta movimiento de seres vivos por su calor.

[1:25] La alarma solo se activa cuando al menos dos sensores coinciden. Es un sistema de votación, y así eliminamos la mayoría de las falsas alarmas.

[1:37] Además pusimos histéresis de 5 centímetros entre zonas, para que el indicador no parpadee cuando el auto está justo en el límite, y un hold de un segundo y medio por si se pierde un eco.

[1:53] La cámara está en una ESP32-CAM separada, porque procesar imágenes consume mucha memoria; si estuviera en el mismo ESP, los sensores se volverían lentos. La cámara avisa por UDP, que es muy ligero: si se pierde un paquete, el siguiente llega doscientos milisegundos después.

[2:14] Un ESP32 tiene unos 520 kilobytes de RAM, y un modelo de visión necesita millones de parámetros. Por eso aplicamos edge computing: la computadora procesa la inteligencia artificial de forma local.

[2:28] Usamos YOLOv8 nano, que viene entrenado con 80 tipos de objetos, entre ellos autos, motos y personas. Pesa apenas 6 megas y corre en CPU a unas 7 imágenes por segundo.

[2:42] ¿Por qué no una IA en la nube? Por tres razones. Latencia: cuando un carro se acerca, no puedes esperar a internet. Privacidad: las imágenes se procesan aquí y no se suben a ningún lado. Y costo: cero pesos por consulta.

[3:01] La IA no reemplaza a los sensores, los complementa. Si los sensores se activan pero la cámara no ve ningún vehículo, el sistema lo marca como posible falsa alarma. Y si detecta una persona cerca, eso tiene prioridad sobre todo, porque la seguridad va primero.

[3:22] Teníamos una restricción real: no había internet estable ni podíamos crear cuentas en plataformas. Así que diseñamos una arquitectura híbrida.

[3:32] Un túnel SSH cifrado publica el dashboard en internet con HTTPS, sin abrir puertos ni instalar nada. ntfy, un servicio abierto de notificaciones, nos manda alertas con foto. Y todo se guarda en un registro local: si se cae internet, no se pierde ningún dato.

[3:52] Cada parte puede fallar sin tumbar a las demás; eso se llama degradación elegante. Incluso si un ESP cambia de IP, el servidor lo vuelve a encontrar solo en la red.

[4:07] Ahora, vamos a verlo funcionando.

[4:11] Cuando algo se acerca, la distancia baja y la zona cambia de verde a amarillo, a naranja y a rojo. La flecha indica que se está acercando, y la inteligencia artificial analiza lo que ve la cámara.

[4:28] Al llegar a menos de 40 centímetros entra en zona de alto, y se activa la alarma con sonido.

[4:37] Al mismo tiempo llega la notificación al celular, con la foto de la cámara y la distancia exacta.

[4:46] Y aquí el ultrasónico marca 31 centímetros, pero es el único sensor activo, así que no hay alarma. Esa es la votación funcionando.

[4:57] Y todo esto se puede ver desde el celular, en cualquier lugar, gracias al dashboard público.

[5:05] Todo el hardware es de bajo costo, mucho más barato que un sistema comercial con cámara y sensores. Además es escalable: un estacionamiento completo solo necesita un emisor por cajón, y todos se conectan al mismo servidor.

[5:22] En resumen: sensores para medir, inteligencia artificial para entender y nube para avisar. Cada decisión técnica resuelve un problema real: falsas alarmas, poca memoria, falta de internet y privacidad.

[5:35] No es solo un sensor que pita: es un sistema que piensa. Gracias.

```
