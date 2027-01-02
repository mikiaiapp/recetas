<p align="center">
  <img src="docs/logo.png" width="128" alt="Logo de Recetas: un plato con cubiertos y un marcador con una flecha de guardar">
</p>

<h1 align="center">RECETAS</h1>

<p align="center">
  <b>Ese reel de cocina que viste ayer… ¿dónde estaba?</b><br>
  Compártelo desde Instagram, TikTok o YouTube y se guarda solo, con sus ingredientes y pasos, en tu recetario.
</p>

<p align="center">
  <img alt="Autoalojada" src="https://img.shields.io/badge/autoalojada-Docker-3f7a1c?logo=docker&logoColor=white&labelColor=1a1a1a">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3f7a1c?logo=python&logoColor=white&labelColor=1a1a1a">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-sin_servidor_de_BD-3f7a1c?logo=sqlite&logoColor=white&labelColor=1a1a1a">
  <img alt="PWA" src="https://img.shields.io/badge/PWA-iPhone_·_Android_·_PC-8dc63f?labelColor=1a1a1a">
  <img alt="2FA" src="https://img.shields.io/badge/seguridad-2FA_+_Face_ID-8dc63f?labelColor=1a1a1a">
</p>

---

## Documentación
- [Manual de usuario](Manual_Usuario_Recetas.md) · [versión imprimible](Manual_Usuario.html)
- [Funcionamiento completo (referencia)](docs/FUNCIONAMIENTO.md) · [Guía de desarrollo](docs/DESARROLLO.md)
- [Estructura](STRUCTURE.md) · [Historial de cambios](CHANGELOG.md) · [AGENTS.md](AGENTS.md) (para asistentes de IA)

---

## Qué hace

### Guardar sin esfuerzo
| | |
|---|---|
| **Compartir → Guardar receta** | Desde Instagram, TikTok, YouTube, Facebook o cualquier web: un **atajo de iPhone** (lo genera la propia app) manda el enlace a tu servidor. El atajo te **pregunta en qué recetario(s)** la quieres y, si tienen subrecetarios, **también en cuál**. |
| **Guardar desde el PC (Chrome)** | Una **extensión de Chrome** «Guardar en Recetas» (se descarga en *Ajustes*) con el logo de la app: un clic guarda la página actual, o el texto seleccionado, con tu sesión; sin claves. También hay un marcador equivalente. |
| **Pegar un enlace o escribirla a mano** | Desde la pestaña *Guardar*. También se puede cargar en bloque desde otra app (`POST /api/migrar`). |
| **IA que no se inventa nada** | Con una clave gratuita de Gemini convierte el pie del vídeo o la página en ingredientes y pasos. Si no hay receta clara, la guarda como **borrador** con su enlace. |
| **Siempre en castellano y en medidas españolas** | Si llega en otro idioma o con tazas, onzas, libras o °F, la IA la **traduce** y pasa las medidas a g, ml y °C sin cambiar cantidades ni el número de pasos. La receta lo dice (**«🌍 adaptada»**) y tiene un botón **Ver original**. |
| **Nunca se borra nada en lote** | Una receta solo se borra de **una en una**, con confirmación. Eliminar un recetario, descartar propuestas o detectar duplicados jamás borran recetas. |
| **No duplica** | Reconoce una receta por su enlace y también por su **origen**: misma cuenta o canal + mismo plato = misma receta («Ya la tenías»). Una variante («Tiramisú de fresa») sí es otra. |

### ✦ Analizar con IA: la receta tal como se cuenta en el vídeo
Muchas recetas de Instagram, TikTok o YouTube no traen los pasos escritos, o solo un resumen: lo importante (cantidades, tiempos, temperaturas, el truco del cocinero) **se dice en el vídeo**. Un solo botón, **«Analizar con IA»**, en la ficha de cada receta lo resuelve:

1. Se abre un **selector** donde marcas una, dos o las tres opciones: **Ingredientes**, **Preparación** y **Valores nutricionales**.
2. **La IA ve y escucha el vídeo** (Gemini; YouTube directamente, TikTok e Instagram descargándolo antes con `yt-dlp`, hasta ~60 MB) y redacta solo lo que se dice o se ve: **no inventa** ingredientes, cantidades ni pasos, y si una cantidad no se dice, no la pone.
3. **Tú decides:** ingredientes y preparación aparecen como **propuesta** en su propio apartado, con **Guardar** o **Descartar**. La receta no cambia hasta que la aceptas; después puedes **volver a la versión anterior** de cada apartado y repetir el análisis cuando quieras. Los valores nutricionales se estiman por ración y se guardan directamente.

Cada apartado es **independiente**: puedes detallar los pasos y dejar los ingredientes como estaban. Hace falta la clave de Gemini (`GEMINI_API_KEY`); en Instagram puede fallar si la publicación exige iniciar sesión, y la app lo dice con claridad.

### Organizar
| | |
|---|---|
| **Recetarios dentro de recetarios** | Cada uno crea los que quiera (hasta 3 niveles: «Cenas» › «Rápidas»…), los **renombra y elimina** (las recetas nunca se borran) y una receta puede estar en **varios** a la vez. |
| **Bandeja «Pendiente de clasificar»** | Lo nuevo cae aquí. **Desliza →** para pasarla a un recetario y **← desliza** para eliminarla: clasificar 20 recetas lleva un minuto. |
| **Navegación simple** | Por defecto ves todas tus recetas (en páginas de 50, con el total real). Tres tarjetas llevan a lo pendiente, a los recetarios y a todo. |
| **Buscar y filtrar** | Buscador por título, autor o ingrediente y un **embudo** con dos columnas: *plato* (entrantes, primeros, segundos, postres) y *tipo* (salado, dulce, carne, pescado, marisco, verdura, pasta y arroz, legumbres, huevos, sin horno). Las recetas se **etiquetan solas** (con IA o por palabras clave). |
| **Receta anterior y siguiente** | En la cabecera de la ficha, junto a «Volver», dos botones del mismo diseño recorren las recetas en el orden de la lista desde la que la abriste, con un contador `12/48` (posición / total del recetario o de la búsqueda). |
| **🎲 Sorpréndeme** | Una receta al azar respetando los filtros. |
| **Valores nutricionales** | Al guardar una receta se completan solos, en segundo plano, los valores **por ración** (energía, grasas y saturadas, carbohidratos y azúcares, fibra, proteínas y sal): si la receta ya los trae (datos estructurados de la web o texto de la app de origen) se guardan tal cual y se indica; si no, los **estima Gemini** a partir de los ingredientes (siempre marcados como estimación orientativa). También se completan las recetas antiguas, poco a poco. La ficha permite recalcularlos con IA. |
| **Ficha completa** | Foto (guardada en tu servidor: los enlaces de las redes caducan), ingredientes, pasos, notas, el **vídeo original incrustado al final** (Instagram, TikTok, YouTube, Vimeo, Facebook) y botón «Abrir en…» si una plataforma no deja incrustarlo. |

### Descubrir, sin configurar nada
Pulsa **Buscar recetas populares** y la app busca por sí misma en **YouTube, Instagram y TikTok** las publicaciones de recetas con más visualizaciones (en Instagram, más «me gusta»):
- **Hasta 30 propuestas** por búsqueda, repartidas entre las plataformas, con su popularidad («👁 1,5 M», «❤️ 1,1 mil»).
- Condiciónala con **palabras** («navidad, tarta, -pescado»; con «-» se excluyen) y con el desplegable de **tipo de plato** (selección múltiple). Sin nada, usa la **época del año**.
- La ⭐ te deja elegir **en qué recetario** guardarla; **desliza →** para reubicarla o **←** para descartarla. **Solo propone publicaciones con la receta escrita** (ingredientes y pasos): la lee la IA o, sin IA, un lector que busca «Ingredientes» y «Preparación» en la descripción; las que no la traen se descartan. Las tres plataformas se buscan **a la vez** y mientras busca una animación dice lo que hace de verdad (por plataforma: buscando, probando otro buscador, leyendo publicación 7 de 16…) y cuántas recetas ha leído y cuántas llevas. Al abrir una propuesta, botones **Guardar** (te deja elegir recetario, o repetir el último) y **Descartar**, arriba y abajo, que pasan solos a la siguiente para clasificar muchas rápido. El **título** de cada propuesta es el del **plato** (la IA lo extrae; no el de la publicación) y la **foto** se afina al abrirla: en YouTube se elige, entre la portada en máxima calidad y tres fotogramas del vídeo, la que mejor enseña el plato. Cada propuesta lleva su **foto** (las de Instagram y TikTok se guardan en tu servidor porque caducan). Para encontrar publicaciones de Instagram y TikTok prueba DuckDuckGo, luego Bing y, si hay IA, la búsqueda de Google a través de Gemini; si ninguna responde, la app dice qué plataforma ha fallado y por qué.
- **La lista solo cambia cuando pulsas Buscar**, y nunca repite una fuente ya vista o guardada.
- Opcional: añade tus propios **canales de YouTube o blogs (RSS)** en *Ajustes*; se leen en cada búsqueda.

### Para toda la familia, con seguridad
- **Espacios:** quien se registra por su cuenta empieza con un espacio vacío; quien entra por **invitación** se une al espacio de quien le invita (ve sus recetas y recetarios) y tiene su propia bandeja. Cualquiera puede invitar desde *Ajustes*.
- **Seguridad:** verificación por correo, **doble factor obligatorio**, claves de acceso (**Face ID / huella**), recuperación de contraseña, sesiones revocables y claves del atajo revocables que solo sirven para guardar recetas.
- **Instalable** como app en iPhone y Android, con zoom, deslizar para actualizar y modo oscuro.

## Cómo funciona

El recorrido de una receta, de la red social a tu recetario:

| Paso | Qué ocurre |
|---|---|
| **1. Ves una receta** | En Instagram, TikTok, YouTube o una web. |
| **2. Compartir → Guardar receta** | Desde el iPhone (atajo), Android (Compartir) o el PC (marcador de Chrome). |
| **3. La app la lee** | Toma el pie del vídeo o los datos de la página y, con IA, saca ingredientes y pasos. |
| **4a. Receta clara** | Ficha completa, traducida al castellano y en medidas españolas. |
| **4b. Sin receta clara** | Queda como borrador con su enlace. |
| **5. Pendiente de clasificar** | Bandeja donde entra todo lo guardado. |
| **6. La ordenas** | Deslizas **→** para llevarla a tu recetario (Cenas › Rápidas, Postres, Navidad…) o **←** para eliminarla. |

## Pruébala en 2 minutos

Necesitas Docker. Crea una carpeta con el `docker-compose.yml` de este repositorio y un fichero `.env` con tres líneas:

```env
JWT_SECRET=pon-aqui-una-cadena-aleatoria-larga
APP_URL=http://localhost:8093
GEMINI_API_KEY=            # opcional: sin ella solo se leen webs con datos de receta
```

> 💾 Los datos se guardan en una carpeta del servidor: por defecto `/volume1/docker/recetas/data` (la del autor, en un NAS Synology). En tu instalación pon en el `.env` **`RECETAS_DATOS=./data`** (o la carpeta que prefieras); se crea sola.

```bash
docker compose up -d --build
```

Abre **http://localhost:8093**, pulsa *Crear cuenta* y configura tu doble factor. Sin correo configurado, el enlace de verificación aparece en el registro del contenedor (`docker compose logs recetas`). Con **`REGISTRO_ABIERTO=false`** y `ALLOWED_EMAILS` solo se registran tus correos y los invitados.

> 💡 Para usar **Face ID / huella** y el atajo del iPhone fuera de casa, publícala detrás de HTTPS (por ejemplo con un proxy inverso) y pon esa dirección en `APP_URL`. En *Ajustes* hay un indicador de si la IA está activa y un botón **🧪 Probar IA** que hace una llamada real y explica cualquier error.

## Guardar desde el PC (Chrome)

En **Ajustes → Guardar desde el PC** descarga la extensión «Guardar en Recetas» (`/recetas-chrome.zip`, ya lleva la dirección de tu servidor), descomprímela, abre `chrome://extensions`, activa el *Modo de desarrollador* y elige *Cargar descomprimida*. Fija su icono (el logo de la app con flechas de sincronización) y, al pulsarlo en una página, se abre la app en otra pestaña y guarda el enlace y el texto seleccionado, si lo hay. Hay que haber iniciado sesión antes en ese navegador. El código está en `app/extension/`. Sin instalar nada sirve también un marcador (Chrome no permite ponerle icono). Usa el mismo destino que *Compartir* de Android (`/?u=enlace&guardar=texto`).

## El atajo del iPhone

1. En **Ajustes → Atajo del iPhone** pulsa **Copiar prompt del atajo**: crea solo tu clave (personal y revocable; solo sirve para guardar recetas y listar tus recetarios) y la incluye, con tu dirección, en el prompt. Las claves que nunca se usaron se sustituyen.
2. En la app **Atajos** crea un atajo nuevo con el generador de IA, o dile a Siri «crear un atajo», y pega el prompt.

Si el generador no lo consigue, la app trae también los pasos para montarlo a mano. Al guardar se abre la receta; solo si algo falla sale una notificación que dice qué faltaba.

<details><summary>Prompt para el generador de atajos (con «TU_DOMINIO» y «TU_CLAVE»)</summary>

```
Crea un atajo de iPhone llamado «Guardar receta» con estas acciones, en este orden:

Configuración del atajo: que aparezca en la hoja de Compartir («Mostrar en la hoja para compartir») y que acepte como entrada solo URL y Texto. Si se ejecuta sin entrada, que use el contenido del portapapeles.

1. «Obtener texto de» la Entrada del atajo. Guárdalo en una variable «Texto».
2. «Obtener contenido de URL» (método GET): https://TU_DOMINIO/api/recetarios/nombres con la cabecera «Authorization» = Bearer TU_CLAVE.
3. «Obtener diccionario de» ese contenido, «Obtener valor del diccionario» con la clave «principales» y «Elegir de la lista» preguntando «¿En qué recetario lo guardo?» y con la opción «Seleccionar varios» activada. Guarda la elección en una variable «Elegidos».
4. Crea una variable de texto vacía «Destinos». Después «Repetir con cada elemento» de «Elegidos» y dentro de la repetición:
   a. «Obtener contenido de URL»: https://TU_DOMINIO/api/recetarios/nombres, método POST, cabeceras «Authorization» = Bearer TU_CLAVE y «Content-Type» = application/json, cuerpo JSON con un campo de tipo texto «en» = el elemento de la repetición.
   b. «Obtener diccionario de» el resultado y «Obtener valor del diccionario» con la clave «hay_hijos».
   c. «Si» «hay_hijos» es igual a «si»: «Obtener valor del diccionario» con la clave «lista», «Elegir de la lista» preguntando «¿Y en qué subrecetario?» con «Seleccionar varios» activado y «Añadir a la variable» «Destinos» lo elegido. «Si no»: «Añadir a la variable» «Destinos» el elemento de la repetición. Termina el «Si» y la repetición.
5. Primero «Obtener portapapeles» y guárdalo en una variable «Portapapeles». Después «Obtener contenido de URL»:
   - URL: https://TU_DOMINIO/api/importar
   - Método: POST
   - Cabeceras: «Authorization» = Bearer TU_CLAVE y «Content-Type» = application/json
   - Cuerpo de la solicitud: JSON con cuatro campos de tipo texto: «texto» = la variable «Texto» (contiene el enlace; la app lo localiza sola) y «recetario» = la variable «Destinos» (varios nombres, uno por línea) «portapapeles» = la variable «Portapapeles» (sirve para Facebook: copia antes la descripción de la publicación) y «v» = 5 (la versión del atajo; no la cambies).
6. «Obtener diccionario de» el contenido de la URL.
7. «Obtener valor del diccionario» con la clave «mensaje» y guárdalo en una variable «Mensaje». Si no existe «mensaje», usa el valor de la clave «error».
8. «Obtener valor del diccionario» (del paso 6) con la clave «abrir» y guárdalo en una variable «Abrir».
9. «Si» «Abrir» tiene algún valor: «Abrir URL» con «Abrir» para ver la receta guardada. «Si no» (algo ha fallado): «Mostrar notificación» con el título «Recetas» y el cuerpo «Mensaje». Termina el «Si».

No pidas más confirmaciones y no añadas más acciones.
```

</details>

## Configuración

| Variable | Obligatoria | Qué es |
|---|---|---|
| `JWT_SECRET` | sí | Cadena aleatoria larga (firma de sesiones). Sin ella la app no arranca. |
| `APP_URL` | sí | Dirección por la que se accede, sin barra final. Con `https` para Face ID/huella. |
| `REGISTRO_ABIERTO` | no | `true` (por defecto): cualquiera puede crear su cuenta y recibe un espacio vacío. `false`: solo `ALLOWED_EMAILS` e invitados. |
| `ALLOWED_EMAILS` | con registro cerrado | Correos que pueden crear cuenta sin invitación (separados por comas). |
| `GEMINI_API_KEY` | no | Clave de [Google AI Studio](https://aistudio.google.com/). Activa: lectura de recetas desde el texto de los vídeos, traducción y medidas, etiquetado y propuestas de Descubrir con ingredientes y pasos. |
| `RECETAS_IA_MODELO` | no | Modelo de Gemini (por defecto `gemini-2.5-flash`). |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURE`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | no | Correo por SMTP (verificación, invitaciones, recuperación). |
| `CENTRAL_EMAIL_URL`, `CENTRAL_EMAIL_KEY` | no | Alternativa: servicio de correo central (`POST <URL>/send`); tiene prioridad sobre SMTP. |
| `RECETAS_DATOS` | no | Carpeta del servidor para los datos (por defecto `/volume1/docker/recetas/data`; en una instalación nueva, `./data`). |
| `PORT_EXTERNO`, `TZ` | no | Puerto publicado (8093) y zona horaria. |

**Datos y copias:** todo (base SQLite, usuarios y fotos) vive en la carpeta indicada en `RECETAS_DATOS`. Haz copia de esa carpeta y lo tienes todo. *Ajustes* muestra de dónde está leyendo la app (carpeta o volumen de Docker), el tamaño de la base y el número de fotos.

## Diseño

Estilo **editorial**: fondo crema, títulos en mayúsculas muy gruesas, etiquetas en verde lima, tarjetas rectas con la foto grande y fichas en **bloques plegables** (ingredientes en cuadrícula, preparación, valores nutricionales). Todos los botones tienen relieve y las acciones llevan el icono en un círculo, en verde, lima o crema según su importancia (PDF y redes sociales, con su logotipo). Iconos de línea en lugar de emojis (los emojis de los textos de las publicaciones no se muestran) y modo oscuro automático.

## Para curiosos

- **Python 3.12** con la biblioteca estándar (más `webauthn` para las claves de acceso), **SQLite** y una sola página HTML sin dependencias ni *build*.
- **Importar:** datos estructurados `Recipe` (JSON-LD) → texto compartido y descripción de la publicación → IA (Gemini), que solo usa lo que hay en el texto. Se rechazan los enlaces a direcciones internas. Foto, visor, autor, etiquetas y traducción se resuelven en segundo plano para que el atajo responda rápido.
- **API del atajo** (con la clave personal): `GET /api/recetarios/nombres` (recetarios de primer nivel), `POST /api/recetarios/nombres` con `{"en": …}` (subrecetarios) y `POST /api/importar` con `{"texto": …, "recetario": …}` (acepta también `url`, listas y formularios; saca el enlace del texto).
- **Migrar de otra app:** `POST /api/migrar` carga recetas en bloque (hasta 100 por llamada), conserva el original y convierte las colecciones en recetarios, sin duplicar.
- **Administración** dentro del contenedor: `python usuarios.py listar | verificar <correo> | reset2fa <correo> | borrar <correo> | clave <correo>`.

### Limitaciones, sin letra pequeña
- **Descubrir lee páginas públicas, sin API oficial.** YouTube es fiable; Instagram y TikTok se encuentran con un buscador que da unas 10 publicaciones por consulta y puede dejar de responder si se le insiste, así que una búsqueda puede traer menos de 30 o no incluir alguna plataforma (la app avisa). Si una plataforma cambia su web, esa parte dejará de funcionar. Úsalo con moderación (una búsqueda por minuto): las condiciones de esas plataformas no aprueban la lectura automática.
- **Instagram no permite reproducir sus vídeos fuera de su app:** el visor muestra la imagen y un botón que la abre; YouTube, TikTok y Vimeo se reproducen dentro, y Facebook depende de cada vídeo.
- **Sin clave de Gemini** la app funciona, pero no traduce, no extrae recetas del texto de los vídeos y etiqueta solo por palabras clave.

---

<p align="center">Hecho con 🧡 para no volver a perder una receta.</p>


- **Cabecera centrada y tarjetas superiores con volumen e icono (por clasificar · recetarios · recetas).**
- **Foto o captura**: en Guardar, «Foto o captura» (libro, tele, historia…) envía hasta 4 imágenes a Gemini con visión, que lee la receta sin inventar; se guarda con la foto original y se traduce si hace falta.
- **Raciones escalables**: en la ficha, − / + multiplica o divide las cantidades de los ingredientes (fracciones, rangos y cantidades entre paréntesis respetados; no toca temperaturas ni tiempos).
- **Perfil del autor**: en la ficha, el nombre del autor (`@usuario`, siempre con una sola arroba) enlaza con su perfil en Instagram, TikTok o YouTube.
- **Receta anterior / siguiente**: en la cabecera de la ficha, junto a «Volver», dos botones del mismo diseño recorren las recetas en el orden de la lista desde la que se abrió, con un contador `posición/total` (p. ej. `12/48`) del recetario o la búsqueda; «siguiente» carga más recetas si hace falta.
- **Analizar con IA (un solo botón)**: ver la sección «Analizar con IA» más arriba. Detalle técnico: `POST /api/receta/<id>/analizar-video` (con `{"seccion": "ingredientes"|"pasos"}`), `…/guardar-propuesta`, `…/descartar-propuesta` y `…/restaurar-previa`; descarga con `yt-dlp` (incluido en la imagen de Docker) y subida del vídeo a la API de ficheros de Gemini.
- **Mover recetarios**: «Mover» en un recetario lo cambia de padre con sus subrecetarios (máx. 3 niveles; no dentro de sí mismo).
- **Recetas repetidas**: Ajustes → «Revisar duplicados» (mismo enlace, o mismo autor y plato); se fusionan de una en una con confirmación: los recetarios pasan a la que conservas y la otra se elimina.
- **YouTube con API oficial (opcional)**: en Ajustes cada usuario pega su clave de la API de YouTube Data v3 o sube un fichero que la contenga (se guarda cifrada); también vale `YOUTUBE_API_KEY` en el stack. Si la API falla (cuota…) se lee su web como antes.
- **Compartir desde Android**: la app instalada aparece como destino de «Compartir» (PWA share target).
- **Instagram y TikTok**: las búsquedas se guardan en caché 6 horas para no saturar al buscador.
- **Visor con miniatura y ▶** en los vídeos de Facebook (se carga al pulsar).
- **Valoración y «la he hecho»**: nota propia de 1 a 5 estrellas (cada persona la suya), historial de veces que la cocinaste con fecha, comentario y foto del resultado; las listas muestran ★ y ✓ N×.
- **Transcribir un vídeo de YouTube**: si la receta no trae los pasos escritos, «Transcribir el vídeo con IA» hace que Gemini vea y escuche el vídeo (función en vista previa) y rellene ingredientes y pasos solo con lo que se dice o se ve; queda anotada como transcrita para revisarla.
- **Compartir una receta**: el botón «Compartir» de la ficha ofrece un **PDF** (foto, ingredientes, valores nutricionales, paso a paso y botón al vídeo original; diseño de libro de recetas) o un **enlace público** único (código largo, solo lectura, con foto, ingredientes, pasos y enlace al vídeo original; se imprime o se guarda como PDF desde el navegador). Sin sesión solo se ve esa receta. Todas las páginas de los PDF (receta y libro) llevan al pie la firma del autor de la app con sus enlaces.
- **Libro de recetas**: en el Recetario, «Crear libro» permite elegir recetas (o «Todas» las del filtro actual) y genera un PDF con portada, índice con enlaces y números de página, separadores por sección (entrantes, primeros, segundos, postres) y una página por receta. Se hace en el servidor con ReportLab.
- **Descubrir es individual**: propuestas, descartadas, vistas y fuentes son de cada usuario y no se comparten nunca; solo lo que se mueve a un recetario pasa a ser del espacio. Los invitados no pueden invitar a otros usuarios (solo quien creó el espacio).
- **Descubrir en rondas**: cada búsqueda hace hasta 4 rondas con variantes de las palabras (fácil, tradicional…) hasta reunir 30 recetas nuevas con receta escrita (o 8 minutos).
- **Deslizar en todas partes**: en las listas y dentro de cada receta, **→** reubica/guarda en un recetario y **←** elimina/descarta (con confirmación). La cabecera fija de cada pantalla lo recuerda; dentro de una receta solo queda el botón «← Volver».
- Las propuestas de Descubrir usan el mismo formato de tarjeta que las recetas guardadas (con la miniatura del vídeo) y solo se aceptan si traen una receta escrita válida (se descartan listas de palabras clave).

> **Versión del atajo:** el atajo envía su versión (`v`) al guardar. Si cambia el prompt del atajo hay que subir `ATAJO_VERSION` (`almacen.py`) y el valor de `v` del prompt; la app avisa al entrar a quien tenga una clave cuyo atajo no use la versión actual.

## Enviar una receta a Cookidoo (opcional, experimental)
Con la cuenta conectada, Ajustes muestra un recuadro verde «Conectada a Cookidoo» (cuenta, país e idioma y cuántos recetarios Thermomix hay) y el formulario queda plegado en «Cambiar cuenta o contraseña».

En **Ajustes → Cookidoo · Thermomix** cada usuario guarda su cuenta de Cookidoo (la contraseña se cifra en la base con una clave derivada de `JWT_SECRET` y nunca se devuelve al navegador; se prueba la conexión al guardar) y marca **qué recetarios son de Thermomix**. En las recetas de esos recetarios aparece **Enviar a Cookidoo**, que crea una **receta propia nueva** en tu cuenta (nunca modifica ni borra nada) para cocinarla en la TM6/TM7 con Guided Cooking. Usa el servidor MCP no oficial [`cookidoo-mcp`](https://github.com/vitaliemiron/cookidoo-mcp), instalado en la imagen y lanzado como subproceso; primero valida (`dry_run`) y después sube. No necesita variables de entorno.
Es una integración no oficial: puede dejar de funcionar si Cookidoo cambia, y por ahora la receta llega como texto, sin ajustes de máquina (temperatura, velocidad y tiempo).

## Compartir el atajo con otra persona (importante)
El atajo lleva **tu clave** dentro (cabecera `Authorization: Bearer …`). Si se lo envías tal cual a otra persona, sus recetas se guardan **en tu cuenta** y ve **tus** recetarios. Para compartirlo:
1. En tu atajo, sustituye la clave por una variable: acción «Texto» con la clave al principio del atajo y úsala en las tres cabeceras `Authorization`; activa en esa acción *Preguntar al importar* (ajustes del atajo → Preguntas al importar) para que cada persona escriba la suya al instalarlo.
2. La otra persona abre la app **con su cuenta**, Ajustes → Atajo del iPhone → **Copiar solo mi clave**, y la pega cuando el atajo se la pida.
3. Si ya compartiste el atajo con la clave puesta, **revoca esa clave** en Ajustes (lista de claves → Revocar) y crea otra para ti.

## Atajo sencillo, sin clave ni IA (desde 25/12/2026)
Alternativa que **no lleva ninguna clave** y se crea a mano en un minuto (o se comparte tal cual): «Guardar receta» en la hoja de compartir (URLs y Texto) → *Obtener texto de* la entrada → *Codificar URL* → *Abrir URL* `https://<app>/?guardar=` + el texto codificado. Se abre la app en Safari (si no hay sesión, pide entrar y vuelve sola), pregunta **en qué recetario** guardar y guarda con el mismo lector de siempre. Limitaciones: abre Safari (no la app instalada) y la sesión de Safari es distinta de la de la app de la pantalla de inicio. El atajo con clave sigue existiendo para guardar sin salir de la app de origen.
