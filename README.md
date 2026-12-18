<p align="center">
  <img src="docs/logo.png" width="140" alt="Logo de Recetas: un plato con cubiertos y un marcador naranja con una flecha de guardar">
</p>

<h1 align="center">🍳 Recetas</h1>

<p align="center">
  <b>Ese reel de cocina que viste ayer… ¿dónde estaba?</b><br>
  Compártelo desde Instagram, TikTok o YouTube y se guarda solo, con sus ingredientes y pasos, en tu recetario.
</p>

<p align="center">
  <img alt="Autoalojada" src="https://img.shields.io/badge/autoalojada-Docker-2563eb?logo=docker&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-12345a?logo=python&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-sin_servidor_de_BD-0b1a2b?logo=sqlite&logoColor=white">
  <img alt="Instalable en iPhone y Android" src="https://img.shields.io/badge/PWA-iPhone_·_Android-ff6b2c">
  <img alt="2FA" src="https://img.shields.io/badge/seguridad-2FA_+_Face_ID-15803d">
</p>

---

## ✨ Por qué te va a gustar

| | |
|---|---|
| 📲 **Comparte y olvídate** | Pulsa *Compartir* en cualquier red social o web y elige **Guardar receta**. La app lee el vídeo o la página y monta la ficha. |
| 🤖 **IA que no se inventa nada** | Con una clave gratuita de Gemini convierte el pie del vídeo en ingredientes y pasos. Si no hay receta clara, la guarda como **borrador** con su enlace: nunca inventa. |
| 🗂️ **Navegación simple** | Por defecto ves todas tus recetas. Toca **Recetarios** para verlos como lista y entra en uno para ver sus recetas. Las recetas se etiquetan solas (dulce/salado, plato) con IA y entonces aparecen los filtros. |
| 🗂️ **Recetarios dentro de recetarios** | Cada uno crea los recetarios que quiera y puede meter otros dentro (hasta 3 niveles), por ejemplo «Cenas» con «Rápidas» y «De fiesta». Al entrar ves sus subrecetarios y sus recetas, y puedes renombrarlos o eliminarlos (las recetas no se borran). En el atajo y en los selectores aparecen como rutas («Cenas › Rápidas»). |
| 📥 **Bandeja «Pendiente de clasificar»** | Lo nuevo cae aquí. **Desliza →** para pasarla a un recetario, **← desliza** para eliminarla (igual en *Descubrir*: guardar en un recetario o descartar). Clasificar 20 recetas lleva un minuto. |
| 🌍 **Siempre en castellano y en medidas españolas** | Si una receta llega en otro idioma o con tazas, onzas, libras o °F, la IA la **traduce** y la pasa a gramos, mililitros y °C (sin cambiar cantidades ni número de pasos). Funciona al guardar, en Descubrir y, en segundo plano, con las que ya tenías. **Siempre te lo dice**: la receta lleva la etiqueta «🌍 adaptada», un aviso con lo que se cambió y un botón **Ver original** con el texto tal como venía. Necesita la clave de Gemini. |
| 🖼️ **Ficha con foto y post incrustado** | La foto se guarda en tu servidor (los enlaces de las redes caducan) y el vídeo original (Instagram, TikTok, YouTube, Vimeo, Facebook) se ve **al final de la receta, sin salir de la app**. |
| 👨‍👩‍👧 **Para toda la familia** | Invita a quien quieras: entra en tu espacio y ve tus recetarios, y tiene su propia bandeja. Quien se registra por su cuenta empieza con un espacio vacío. |
| 🎲 **«Sorpréndeme»** | ¿No sabes qué cenar? Una receta al azar con filtros: dulce o salado, entrante, primero, segundo, postre, **sin horno**. |
| 🔥 **Descubrir: lo más visto, sin configurar nada** | Pulsa **Buscar** y la app busca por sí misma en **YouTube, Instagram y TikTok** las publicaciones de recetas con más visualizaciones (en Instagram, más «me gusta») usando tus **palabras** («navidad, tarta, -pescado»; sin ellas, la época del año). Hasta **30 propuestas por búsqueda**; un desplegable de **tipo de plato con selección múltiple** (entrantes, primeros, segundos, postres, carne, pescado, vegetariano…) condiciona la búsqueda junto con tus palabras. Muestra la popularidad de cada una, el vídeo incrustado y, si hay IA, la receta extraída (ingredientes y pasos, traducida y en medidas españolas); sin receta escrita se guarda como borrador con su enlace. **No se repite una fuente** (misma cuenta y mismo plato) y la lista solo cambia cuando pulsas Buscar. Opcionalmente puedes añadir tus propios canales o blogs (RSS). *Nota: lee páginas públicas sin claves ni API oficial. YouTube es fiable; Instagram y TikTok se encuentran con un buscador que limita las consultas (unas 10 publicaciones por plataforma y búsqueda, y puede dejar de responder si se le insiste), así que pueden salir menos de 30 o fallar temporalmente. En *Ajustes* hay un botón **Probar IA** para comprobar la clave de Gemini.* |
| 🔐 **En serio con tus datos** | Verificación por correo, **doble factor obligatorio**, claves de acceso (**Face ID / huella**), recuperación de contraseña. Todo vive en tu servidor. |

## 🧭 Cómo funciona

```mermaid
flowchart LR
    A[📱 Ves una receta en Instagram, TikTok, YouTube o una web] --> B[Compartir → Guardar receta]
    B --> C{La app lee el pie del vídeo<br/>o los datos de la página}
    C -->|ingredientes y pasos claros| D[🍽️ Ficha completa]
    C -->|no hay receta clara| E[📝 Borrador con su enlace]
    D --> F[📥 Pendiente de clasificar]
    E --> F
    F -->|desliza ←| G[📚 Tu recetario: Cenas, Postres, Navidad…]
    F -->|desliza →| H[🗑️ Eliminar]
```

Una receta existe **una sola vez** (se reconoce por su enlace) y puede estar en **varios recetarios** a la vez, sin duplicarse.

## 🚀 Pruébala en 2 minutos

Necesitas Docker. Crea una carpeta con el `docker-compose.yml` de este repositorio y un fichero `.env` con tres líneas:

```env
JWT_SECRET=pon-aqui-una-cadena-aleatoria-larga
APP_URL=http://localhost:8093
GEMINI_API_KEY=            # opcional: sin ella solo se leen webs con datos de receta
```

```bash
docker compose up -d --build
```

Abre **http://localhost:8093**, pulsa *Crear cuenta* y configura tu doble factor. Sin correo configurado, el enlace de verificación aparece en el registro del contenedor (`docker compose logs recetas`).

> 💡 Para usar **Face ID / huella** y el atajo del iPhone fuera de casa, publícala detrás de HTTPS (por ejemplo con un proxy inverso) y pon esa dirección en `APP_URL`.

## 📲 El atajo del iPhone

La forma más cómoda de usar la app: **Compartir → Guardar receta** desde Instagram, TikTok, YouTube o cualquier web, sin abrirla. El atajo te **pregunta en qué recetario(s)** guardarla (puedes elegir varios) y, si el elegido tiene subrecetarios, **te pregunta también en cuál** (la lista se pide a la app en cada uso, así que los recetarios nuevos aparecen solos).

1. En **Ajustes → Atajo del iPhone** pulsa **Crear clave** (personal, revocable y solo sirve para guardar recetas).
2. Pulsa **Copiar prompt del atajo** (ya incluye tu dirección y tu clave).
3. En la app **Atajos** crea un atajo nuevo con el generador de IA, o dile a Siri «crear un atajo», y pega el prompt.

Si prefieres hacerlo a mano o tu generador no lo consigue, son seis acciones: *Obtener texto de la entrada* → *Obtener URL del texto* → *Obtener contenido de URL* (`POST https://TU_DOMINIO/api/importar`, cabecera `Authorization: Bearer TU_CLAVE`, cuerpo JSON `{"url": <enlace>, "texto": <texto>}`) → *Obtener diccionario* → *Obtener valor* `mensaje` → *Mostrar notificación*. Actívalo en *Mostrar en la hoja para compartir* (URL y Texto).

<details><summary>Prompt para el generador de atajos</summary>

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
5. «Obtener contenido de URL»:
   - URL: https://TU_DOMINIO/api/importar
   - Método: POST
   - Cabeceras: «Authorization» = Bearer TU_CLAVE y «Content-Type» = application/json
   - Cuerpo de la solicitud: JSON con dos campos de tipo texto: «texto» = la variable «Texto» (contiene el enlace; la app lo localiza sola) y «recetario» = la variable «Destinos» (varios nombres, uno por línea).
6. «Obtener diccionario de» el contenido de la URL.
7. «Obtener valor del diccionario» con la clave «mensaje» y guárdalo en una variable «Mensaje». Si no existe «mensaje», usa el valor de la clave «error».
8. «Mostrar notificación» con el título «Recetas» y el cuerpo «Mensaje».

No pidas más confirmaciones, no abras otras apps y no añadas más acciones.
```

</details>

## ⚙️ Configuración

| Variable | Obligatoria | Qué es |
|---|---|---|
| `JWT_SECRET` | sí | Cadena aleatoria larga (firma de sesiones). Sin ella la app no arranca. |
| `APP_URL` | sí | Dirección por la que se accede, sin barra final. Con `https` para Face ID/huella. |
| `REGISTRO_ABIERTO` | no | `true` (por defecto): cualquiera puede crear su cuenta y recibe un espacio vacío. `false`: solo `ALLOWED_EMAILS` e invitados. |
| `ALLOWED_EMAILS` | con registro cerrado | Correos que pueden crear cuenta sin invitación (separados por comas). |
| `GEMINI_API_KEY` | no | Clave de [Google AI Studio](https://aistudio.google.com/) para estructurar recetas con IA. |
| `RECETAS_IA_MODELO` | no | Modelo de Gemini (por defecto `gemini-2.5-flash`). |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURE`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | no | Correo por SMTP (verificación, invitaciones, recuperación). |
| `CENTRAL_EMAIL_URL`, `CENTRAL_EMAIL_KEY` | no | Alternativa: servicio de correo central (`POST <URL>/send`); tiene prioridad sobre SMTP. |
| `PORT_EXTERNO`, `TZ` | no | Puerto publicado (8093) y zona horaria. |

Los datos (SQLite y fotos) están en el volumen `/data`: haz copia de ese volumen y tienes todo.

## 🛠️ Para curiosos

- **Python 3.12** con la biblioteca estándar (más `webauthn` para las claves de acceso), **SQLite** y una sola página HTML sin dependencias ni *build*.
- **Importar:** datos estructurados `Recipe` (JSON-LD) → texto compartido + `og:description` → IA (Gemini) que solo usa lo que hay en el texto. Se rechazan los enlaces a direcciones internas.
- **Migrar de otra app:** `POST /api/migrar` carga recetas en bloque (hasta 100 por llamada) y convierte sus colecciones en recetarios, sin duplicar.
- **Administración** dentro del contenedor: `python usuarios.py listar | verificar <correo> | reset2fa <correo> | borrar <correo> | clave <correo>`.

---

<p align="center">Hecho con 🧡 para no volver a perder una receta.</p>
