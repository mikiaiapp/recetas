# 📋 CHANGELOG

> Sin etiquetas de versión. Historial agrupado por fechas, reconstruido desde el repositorio el 1/1/2027 (112 cambios, del 17/12/2026 al 1/1/2027). Detalle en [`docs/FUNCIONAMIENTO.md`](docs/FUNCIONAMIENTO.md).

## 2027-01 (2–2)
- **Analizar con IA (un solo botón):** en la ficha, selector con *Ingredientes*, *Preparación* y *Valores nutricionales* (una, dos o las tres). La IA **ve y escucha el vídeo** (YouTube por enlace; TikTok e Instagram descargándolo con `yt-dlp`, hasta 60 MB, subido a la API de ficheros de Gemini) y propone una versión más detallada **sin inventar**. Ingredientes y preparación son **independientes** y quedan como *propuesta* con Guardar / Descartar; cada apartado conserva su versión anterior («Volver a la versión anterior»). Columnas nuevas `propuesta` y `previa`.
- **Receta anterior / siguiente** en la cabecera de la ficha (mismo diseño que «Volver») con contador `posición/total`; «siguiente» carga más recetas si hace falta.
- **Autor** guardado sin «@» (migración al arrancar) y enlace a su perfil de Instagram, TikTok o YouTube.
- **Extensión de Chrome** «Guardar en Recetas» con icono (logo y flechas de sincronización) descargable desde Ajustes (`/recetas-chrome.zip`).
- Dockerfile: añade `yt-dlp`.

## 2027-01 (1–1)
- **Extensión de Chrome «Guardar en Recetas»** con icono, descargable desde Ajustes; el marcador queda como alternativa.
- **Cookidoo:** recuadro «Conectada» con la cuenta y los recetarios Thermomix.
- **Autor** con una sola «@» (migración al arrancar) y enlace a su perfil en Instagram, TikTok o YouTube.
- README: «Cómo funciona» como tabla, estado de Cookidoo, icono y paleta actuales.

## 2026-12 (fin de mes)
- **Valoración** (1–5 estrellas por persona), **«la he hecho»** (historial con fecha, comentario y foto) y **transcripción de vídeos de YouTube con IA**.
- **YouTube con API oficial** (opcional, clave por usuario) con guía paso a paso en Ajustes y tarjeta «Conectada».
- **Traducción** que detecta cualquier idioma (francés, catalán, portugués…) y no marca como traducido lo que ya estaba en castellano; botón «Traducir al castellano».
- **Atajo sencillo sin clave** (`/?guardar=…`), atajo v5 que abre la receta sin notificación, aviso de que el atajo lleva la clave de quien lo comparte.
- Valores nutricionales con cifras a la derecha y en rojo lo que supera lo aconsejable por ración (app, PDF y página pública).

## 2026-12 (del 19 al 23)
- **Compartir** una receta con **enlace público** único y revocable, y **PDF** de receta y **libros de recetas** (portada, índice con enlaces, secciones, una página por receta); firma del autor en el pie.
- **Cookidoo (experimental):** cuenta por usuario (contraseña cifrada), recetarios de Thermomix, creación y relleno con `PATCH` parciales (ingredientes, pasos, raciones, tiempos).
- **Descubrir individual por usuario** (nunca compartido) y los invitados no pueden invitar; fotos en las propuestas y tres métodos para encontrar Instagram y TikTok.
- **Valores nutricionales** por ración estimados con Gemini; rediseño editorial (crema, lima y verde), cabecera centrada y tarjetas superiores con icono; editar con Cancelar y Eliminar (con confirmación).
- TikTok (pie del vídeo por página y oEmbed), enlaces cortos resueltos, Facebook sin visor incrustado, atajo v4 con el portapapeles.

## 2026-12 (del 17 al 18)
- Primera versión: **guardar** recetas desde enlaces (atajo del iPhone, extensión o pegando), lectura por capas (JSON-LD → texto → IA) y **borradores** sin inventar nada; traducción al castellano y medidas españolas; **recetarios dentro de recetarios** (3 niveles); bandeja **«Pendiente de clasificar»** y deslizar para ubicar o eliminar; fotos guardadas en el servidor; visor de YouTube, Vimeo y Facebook.
- **Descubrir** recetas populares en YouTube, Instagram y TikTok, sin repetir fuentes.
- **Migración en bloque** (`POST /api/migrar`); usuarios con espacios familiares, 2FA, claves de acceso y datos en una carpeta del servidor; `docker-compose.yml`.
