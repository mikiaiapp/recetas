# Recetas

Recetario personal y compartido, autoalojado. Guardas las recetas que ves en redes sociales o en la web (Instagram, TikTok, YouTube, blogs…) y las consultas cuando quieras, desde el móvil como una app instalada.

## Qué hace
- **Una instalación = una base de datos.** Todos los usuarios ven todas las recetas. Cada usuario tiene su **recetario propio** y puede haber **recetarios genéricos** compartidos. Una receta existe una sola vez (se identifica por su enlace) y se **asocia a uno o varios recetarios**, nunca se duplica.
- **Guardar desde redes:** pega un enlace (y, si quieres, el texto del vídeo) o usa el **atajo de iPhone** de la hoja de compartir. La app lee la página (datos estructurados `Recipe`) y, si hay clave de Gemini, estructura el texto con IA. Si no puede sacar ingredientes y pasos, guarda un **borrador** con el enlace; nunca inventa la receta.
- **Descubrir:** recetas de impacto en redes; con la ⭐ pasan a tu recetario.
- **Sorpréndeme:** receta aleatoria con filtros (dulce/salado, plato, sin horno).
- **Usuarios:** registro **solo por invitación** (el administrador invita desde Ajustes), verificación por correo, **doble factor obligatorio** (app autenticadora), recuperación de contraseña y claves de acceso (Face ID / huella).
- **iPhone:** instalable (Safari → Compartir → Añadir a pantalla de inicio), zoom, deslizar para actualizar.

## Instalación (Docker)
```
docker compose up -d --build
```
Variables de entorno (en el stack o en un `.env`, nunca en el repositorio):

| Variable | Obligatoria | Qué es |
|---|---|---|
| `JWT_SECRET` | sí | Cadena aleatoria larga (firma de sesiones). Sin ella la app no arranca. |
| `ADMIN_EMAIL` | sí | Correo del administrador (el primero en crear cuenta; invita al resto). |
| `APP_URL` | sí | Dirección por la que se accede (sin barra final). Para Face ID/huella y el atajo fuera de casa debe ser `https`. |
| `ALLOWED_EMAILS` | no | Otros correos que pueden crear cuenta sin invitación (separados por comas). |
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
