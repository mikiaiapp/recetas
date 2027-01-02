# Recetas — Funcionamiento completo (referencia)

> Revisado contra el código el 1/1/2027. Uso: [`../Manual_Usuario_Recetas.md`](../Manual_Usuario_Recetas.md). Mantenimiento: [`DESARROLLO.md`](DESARROLLO.md). Instalación, atajo y variables: [`../README.md`](../README.md).

## 1. Qué es
Un **recetario personal y familiar** que se llena casi solo: compartes un vídeo o una web de cocina (Instagram, TikTok, YouTube, Facebook o cualquier página) y la app lo guarda con sus ingredientes y pasos, traducido al castellano y en medidas españolas. Se organiza en recetarios, se puede descubrir contenido nuevo, compartir recetas y generar PDF o libros.

## 2. Arquitectura
| Pieza | Detalle |
|---|---|
| Servidor | **Python 3.12 con la biblioteca estándar** (`http.server`, un hilo por petición) más `webauthn` (claves de acceso), `reportlab` y `pillow` (PDF e imágenes) |
| Interfaz | Una sola página HTML (`app/index.html`), PWA instalable (manifiesto, *share target* en Android, deslizar para actualizar) |
| Módulos | `servidor.py` (rutas), `almacen.py` (SQLite), `importar.py` (lectura de enlaces, IA, descubrir, nutrición, traducción), `usuarios.py` y `passkeys_web.py` (cuentas), `libro.py` (PDF), `publica.py` (página pública de una receta), `cookidoo.py` y `cookidoo_directo.py` (envío a Cookidoo) |
| Extensión | `app/extension/`: extensión de Chrome «Guardar en Recetas» (se descarga desde Ajustes ya apuntando al servidor) |
| Contenedor | `recetas`, puerto interno 8080 (`PORT_EXTERNO`, 8093 por defecto), usuario sin privilegios (10001); incluye Chromium (lectura de páginas que exigen navegador, p. ej. Facebook), `yt-dlp` (descarga de vídeos de TikTok e Instagram para «Analizar con IA») y, si se puede instalar, `cookidoo-mcp` |
| Datos | Carpeta del servidor montada en `/data` (`RECETAS_DATOS`): base SQLite, imágenes y cuentas |
| Salud | `GET /healthz` |

### Datos (SQLite)
`espacios` y `miembros` (los datos se agrupan en **espacios**: quien se registra por su cuenta recibe uno vacío; quien entra por invitación se une al de quien lo invita), `recetas` (una sola vez por espacio; se identifica por su enlace de origen; incluye `propuesta` y `previa` del análisis con IA, y el autor sin «@»), `recetarios` (genéricos o propios; hasta 3 niveles) y `recetario_receta` (una receta puede estar en varios), `valoraciones` (nota de 1 a 5 por persona), `hechas` (historial «la he hecho», con fecha, comentario y foto), `descubrir`, `fuentes`, `descartadas`, `vistas` y `estrellas` (Descubrir es **individual**), `tokens` (claves personales del atajo, revocables), `cookidoo_cuentas` y `youtube_claves` (cifradas con una clave derivada de `JWT_SECRET`).

## 3. Cómo se guarda una receta
1. **Entrada:** atajo del iPhone (genera su propio prompt en Ajustes), compartir desde Android, extensión o marcador de Chrome, pegar un enlace, escribirla a mano, **foto o captura** (hasta 4 imágenes leídas con visión) o carga en bloque (`POST /api/migrar`, hasta 100 por llamada).
2. **Lectura** (`importar.py`), por capas: texto compartido → datos estructurados de la página (JSON-LD `Recipe`, `og:*`) → **IA (Gemini)** que solo usa lo que hay en el texto. Si no sale una receta fiable se guarda un **borrador** (título y enlace); **nunca se inventa nada**. Se rechazan enlaces a direcciones internas.
3. **Normalización:** traducción al castellano (cualquier idioma, a petición o al guardar) y medidas a g, ml y °C sin cambiar cantidades.
4. **Sin duplicados:** se reconoce por el enlace y por el origen (misma cuenta o canal y mismo plato); una variante sí es otra receta. Ajustes → «Revisar duplicados» fusiona de una en una.
5. **Foto** guardada en el servidor (los enlaces de las redes caducan) y **valores nutricionales** por ración calculados en segundo plano.
6. **Pendiente de clasificar:** todo lo nuevo cae en esa bandeja; se reparte con deslizar → (a un recetario) o ← (eliminar).
7. **Analizar con IA (a petición, desde la ficha):** selector con *Ingredientes*, *Preparación* y *Valores nutricionales*. Para los dos primeros, Gemini **ve y escucha el vídeo** y devuelve solo ese apartado (`importar.analizar_video(rid, email, seccion)`): YouTube se pasa por enlace; TikTok e Instagram se descargan antes con `yt-dlp` (calidad baja con audio, ≤ 60 MB, carpeta temporal que se borra) y se suben a la **API de ficheros de Gemini** (subida reanudable, espera a `ACTIVE`, consulta y borrado). La respuesta **no modifica la receta**: queda como *propuesta* (columna `propuesta`, un JSON con una entrada por apartado) y se aplica con `guardar_propuesta` (la versión anterior de ese apartado pasa a `previa`), se tira con `descartar_propuesta` o se deshace con `restaurar_previa`. Cada apartado es independiente. Los valores nutricionales usan la ruta de siempre (`…/nutricion`) y se guardan directamente. Prompt: solo lo que se dice o se ve; si una cantidad no se dice, no se pone.

## 4. Rutas (agrupadas)
Acceso por sesión (cookie) o, solo en las rutas del atajo, por **clave personal** (`Authorization: Bearer …`). Las páginas de cuenta (`/login`, `/registro`, `/olvide`, `/2fa`, `/cuenta`, `/passkeys…`) las sirve `usuarios.py`/`passkeys_web.py`.

| Grupo | Rutas | Qué hacen |
|---|---|---|
| Públicas | `GET /healthz`, `/manifest.webmanifest`, `/ptr.js`, iconos, `/recetas-chrome.zip` | Salud, PWA y extensión |
| Receta compartida | `GET /r/<token>`, `/r/<token>/pdf`, `/r/<token>/foto` | Página pública de solo lectura (sin sesión, `noindex`) |
| Recetas | `GET /api/recetas`, `/api/aleatoria`, `/api/receta/<id>[/pdf]`; `POST /api/receta`, `/api/importar`, `/api/importar-foto`, `/api/migrar`; `PUT /api/receta/<id>`; `DELETE /api/receta/<id>` | Listar, buscar, sorpresa, ver, crear, importar, editar y borrar (de una en una; solo quien la creó o el dueño del espacio) |
| Acciones de una receta | `POST /api/receta/<id>/{nutricion,traducir,transcribir,analizar-video,guardar-propuesta,descartar-propuesta,restaurar-previa,valorar,hecha,compartir,recetarios,imagen,cookidoo}`; `DELETE …/compartir` y `DELETE /api/hecha/<id>` | Nutrición, traducción, transcripción de YouTube con IA, análisis del vídeo por apartado (`{"seccion": "ingredientes"|"pasos"}`) con propuesta que se guarda, se descarta o se deshace, nota, «la he hecho», enlace público, recetarios, foto, envío a Cookidoo |
| Recetarios | `GET/POST /api/recetarios`, `/api/recetarios/nombres` (atajo), `POST /api/recetarios/<id>/mover`, `PUT` (renombrar) y `DELETE /api/recetarios/<id>` | Organizar (borrar un recetario nunca borra recetas) |
| Libros y PDF | `POST /api/libro`, `GET /api/libro/<id>` | Libro de recetas en PDF (portada, índice con enlaces, secciones) |
| Descubrir | `GET /api/descubrir`, `/api/descubrir/estado`; `POST /api/descubrir/actualizar`, `/api/descubrir/<id>/{foto,descartar,guardar,estrella}`; `GET/POST/DELETE /api/fuentes` | Propuestas de YouTube, Instagram y TikTok con receta escrita; fuentes propias (canales o RSS) |
| Duplicados | `GET /api/duplicados`, `POST /api/duplicados/fusionar` | Revisar y fusionar |
| Ajustes | `GET /api/estado`, `/api/usuarios`; `GET/POST /api/atajo` y `DELETE /api/atajo/<clave>`, `GET/POST/DELETE /api/youtube` y `/api/cookidoo` (+ `/opciones`, `/recetarios`); `POST /api/ia/probar`, `/api/invitar`, `/api/ping` | Estado, claves del atajo, API de YouTube, Cookidoo, prueba de IA e invitaciones |
| Imágenes | `GET /img/…`, `/himg/…`, `/dimg/…` | Fotos de recetas, de «hechas» y de propuestas |

## 5. Descubrir
Botón **Buscar recetas populares**: busca por sí misma en YouTube, Instagram y TikTok (hasta 30 propuestas repartidas, con su popularidad), condicionadas por palabras (con «-» se excluyen) y tipo de plato, o por la época del año. **Solo propone publicaciones con la receta escrita**. Hasta 4 rondas con variantes; la lista solo cambia al pulsar Buscar y no repite fuentes vistas o guardadas. Las búsquedas de Instagram y TikTok se guardan en caché 6 horas. Opcionalmente, YouTube con la API oficial (clave propia de cada usuario).

## 6. Usuarios y seguridad
- **Espacios familiares:** los invitados comparten las recetas y recetarios del espacio de quien los invita; no pueden invitar a otros. Descubrir, descartadas, vistas, fuentes y estrellas son individuales.
- **Registro:** abierto (`REGISTRO_ABIERTO=true`, cada quien recibe su espacio) o solo para los correos de `ALLOWED_EMAILS`; verificación del correo por enlace; **doble factor obligatorio** (TOTP) y **claves de acceso** (Face ID/huella); recuperación de contraseña; sesiones revocables.
- **Claves del atajo:** personales y revocables; solo sirven para guardar recetas y listar recetarios. Compartir el atajo comparte la clave de quien lo comparte.
- **No arranca** sin `JWT_SECRET` y `APP_URL` (ni, con registro cerrado, sin `ALLOWED_EMAILS`).
- **Borrado:** una receta solo se borra de una en una y con confirmación; eliminar un recetario, descartar propuestas o detectar duplicados nunca borran recetas.
- **Administración** (dentro del contenedor): `python /app/usuarios.py listar | verificar <correo> | reset2fa <correo> | borrar <correo> | clave <correo>`.

## 7. Compartir y exportar
- **Enlace público** único y revocable por receta (`/r/<token>`), y **PDF** de una receta o **libro de recetas** (portada, índice con enlaces y números de página, una página por receta con foto, ingredientes, valores nutricionales y botón al vídeo).
- **Cookidoo (opcional, experimental):** envía una receta a Cookidoo a través del conector no oficial `cookidoo-mcp`; solo **crea** una receta nueva (nunca modifica ni borra nada de la cuenta) y la contraseña se guarda cifrada.

## 8. Variables de entorno
Obligatorias: `JWT_SECRET`, `APP_URL`. Otras: `REGISTRO_ABIERTO`, `ALLOWED_EMAILS`, correo (`CENTRAL_EMAIL_*` o `SMTP_*`), IA (`GEMINI_API_KEY`, `RECETAS_IA_MODELO`, por defecto `gemini-2.5-flash`), `YOUTUBE_API_KEY`, `RECETAS_DATOS`, `PORT_EXTERNO`, `TZ`, passkeys (`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`). Detalle en el [`README`](../README.md).

## 9. Integración con el agente del NAS
Ninguna directa: el agente no lee ni escribe las recetas.

## 10. Limitaciones conocidas
- **Descubrir lee páginas públicas sin API oficial:** YouTube es fiable; Instagram y TikTok dependen de un buscador que puede dejar de responder si se le insiste.
- **Instagram no permite reproducir sus vídeos fuera de su app** (el visor muestra la imagen y un botón); Facebook depende de cada vídeo.
- **Sin clave de Gemini** la app funciona pero no traduce, no extrae recetas del texto de los vídeos y etiqueta solo por palabras clave.
- Cookidoo usa un conector no oficial que puede dejar de funcionar.
- La transcripción de vídeos de YouTube con IA usa una función en vista previa de Gemini.
- **Analizar con IA:** Instagram suele exigir iniciar sesión para descargar sus vídeos (`yt-dlp` puede fallar o romperse cuando la red cambia; TikTok y YouTube van mejor); tope de 60 MB por vídeo; cada análisis descarga y sube el vídeo (tarda y consume cuota de Gemini); no se usan cookies de ninguna cuenta.
- Una sola página HTML grande y sin pruebas automáticas.

## 11. Mantenimiento de la documentación
Todo cambio se refleja en este documento, en el manual, en `CHANGELOG.md` y, si cambia la instalación o el atajo, en el `README`.
