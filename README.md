# Recetas

Recetario personal y compartido, autoalojado. Guardas las recetas que ves en redes sociales o en la web (Instagram, TikTok, YouTube, blogs…) y las consultas cuando quieras, desde el móvil como una app instalada.

## Qué hace
- **Espacios.** Quien se registra por su cuenta recibe un **espacio vacío**. Quien se registra porque alguien le **invitó** entra en el **espacio de quien le invitó**: ve sus recetas y recetarios y, además, se le crea un **recetario con su nombre**, que es el recetario por defecto. Dentro de un espacio todos ven todas las recetas; entre espacios no se ve nada.
- Cada usuario tiene su **bandeja «Pendiente de clasificar»** (donde caen las recetas nuevas) y puede haber **recetarios genéricos** compartidos. Una receta solo permanece en una bandeja mientras no esté en ningún recetario genérico: al clasificarla sale de la bandeja, y si se la quita de todos los recetarios vuelve a ella. Una receta existe una sola vez en su espacio (se identifica por su enlace) y se **asocia a uno o varios recetarios**, nunca se duplica. Borrarla del todo solo puede quien la creó o el dueño del espacio.
- **Guardar desde redes:** pega un enlace (y, si quieres, el texto del vídeo) o usa el **atajo de iPhone** de la hoja de compartir. La app lee la página (datos estructurados `Recipe`) y, si hay clave de Gemini, estructura el texto con IA. Si no puede sacar ingredientes y pasos, guarda un **borrador** con el enlace; nunca inventa la receta.
- **Clasificación rápida:** en la lista, deslizar una receta a la derecha la elimina (con confirmación) y a la izquierda la reubica (pregunta el recetario de destino).
- **Ficha:** foto de la receta (se guarda en el servidor, porque los enlaces de las redes caducan), el **post original incrustado** (Instagram, YouTube y TikTok; en otras webs, enlace), ingredientes, pasos, notas y recetarios.
- **Descubrir:** recetas de impacto en redes; con la ⭐ pasan a tu recetario.
- **Sorpréndeme:** receta aleatoria con filtros (dulce/salado, plato, sin horno).
- **Usuarios:** cualquiera puede registrarse (o solo por invitación, con `REGISTRO_ABIERTO=false`); cualquier usuario puede invitar desde Ajustes. Verificación por correo, **doble factor obligatorio** (app autenticadora), recuperación de contraseña y claves de acceso (Face ID / huella).
- **iPhone:** instalable (Safari → Compartir → Añadir a pantalla de inicio), zoom, deslizar para actualizar.

## Instalación (Docker)
```
docker compose up -d --build
```
Variables de entorno (en el stack o en un `.env`, nunca en el repositorio):

| Variable | Obligatoria | Qué es |
|---|---|---|
| `JWT_SECRET` | sí | Cadena aleatoria larga (firma de sesiones). Sin ella la app no arranca. |
| `REGISTRO_ABIERTO` | no | `true` (por defecto): cualquiera puede crear su cuenta. `false`: solo los de `ALLOWED_EMAILS` y los invitados. |
| `APP_URL` | sí | Dirección por la que se accede (sin barra final). Para Face ID/huella y el atajo fuera de casa debe ser `https`. |
| `ALLOWED_EMAILS` | con registro cerrado | Correos que pueden crear cuenta sin invitación (separados por comas); obligatoria si `REGISTRO_ABIERTO=false`. |
| `GEMINI_API_KEY` | no | Clave de Google AI Studio para estructurar recetas con IA. Sin ella solo se leen los enlaces con datos estructurados. |
| `RECETAS_IA_MODELO` | no | Modelo de Gemini (por defecto `gemini-2.5-flash`). |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURE`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | no | Correo por SMTP. |
| `CENTRAL_EMAIL_URL`, `CENTRAL_EMAIL_KEY` | no | Alternativa: servicio de correo central (`POST <URL>/send`). Tiene prioridad sobre SMTP. |
| `PORT_EXTERNO`, `TZ` | no | Puerto publicado (8093) y zona horaria. |

Sin correo configurado, los enlaces de verificación e invitación se escriben en el registro del contenedor. Los datos están en el volumen `/data` (SQLite).

## Atajo de iPhone
En **Ajustes → Atajo del iPhone** se crea una clave personal (revocable) y se explican los pasos: un atajo que aparece en la hoja de compartir y hace `POST /api/importar` con `Authorization: Bearer <clave>` y un JSON `{"url": …, "texto": …}`. La clave solo sirve para importar.

## Administración
Dentro del contenedor: `python usuarios.py listar | verificar <correo> | reset2fa <correo> | borrar <correo> | clave <correo>`.

## Tecnología
Python 3.12 (biblioteca estándar + `webauthn`), SQLite, una sola página HTML sin dependencias.
