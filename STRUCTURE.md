# 📁 Estructura del proyecto

> Al día con el 1/1/2027. Cómo funciona: [`docs/FUNCIONAMIENTO.md`](docs/FUNCIONAMIENTO.md).

```
recetas/
├── app/
│   ├── servidor.py           # servidor HTTP y rutas (biblioteca estándar)
│   ├── almacen.py            # SQLite: espacios, recetas, recetarios, valoraciones, hechas, descubrir, claves
│   ├── importar.py           # lectura de enlaces, IA (Gemini), análisis de vídeo (yt-dlp + API de ficheros), Descubrir, nutrición, traducción
│   ├── usuarios.py           # cuentas: registro, verificación, 2FA, recuperación, invitaciones
│   ├── passkeys_web.py       # claves de acceso (Face ID / huella, WebAuthn)
│   ├── libro.py              # PDF de receta y libros de recetas (ReportLab)
│   ├── publica.py            # página pública de una receta compartida
│   ├── cookidoo.py · cookidoo_directo.py   # envío opcional a Cookidoo (conector cookidoo-mcp)
│   ├── index.html            # toda la interfaz (PWA de una página)
│   ├── pull_to_refresh.js · descubrir_semilla.json
│   ├── extension/            # extensión de Chrome «Guardar en Recetas» (manifest, background.js e iconos con flechas)
│   ├── vendor/qrcode.js      # QR del alta del 2FA
│   └── iconos (icon*.png, favicon*, apple-touch-icon.png, cookidoo.png)
├── Dockerfile                # python:3.12-slim + webauthn, reportlab, pillow, yt-dlp, chromium, cookidoo-mcp
├── entrypoint.sh             # prepara la carpeta de datos y baja privilegios
├── docker-compose.yml        # un servicio; datos en RECETAS_DATOS → /data
├── README.md                 # qué hace, instalación, atajo del iPhone y variables
├── Manual_Usuario_Recetas.md · Manual_Usuario.html
├── CHANGELOG.md · AGENTS.md
└── docs/
    ├── FUNCIONAMIENTO.md     # referencia completa
    ├── DESARROLLO.md         # cómo probar y mantener
    └── logo.png
```
