# Recetas — Guía de desarrollo y mantenimiento

> Qué hace: [`FUNCIONAMIENTO.md`](FUNCIONAMIENTO.md). Uso: [`../Manual_Usuario_Recetas.md`](../Manual_Usuario_Recetas.md).

## Ejecutar en local
    cd app
    DATA_DIR=/tmp/recetas JWT_SECRET=prueba APP_URL=http://127.0.0.1:8080 REGISTRO_ABIERTO=true python servidor.py

Necesita Python 3.12 y, para todo el conjunto, `pip install webauthn reportlab pillow` (sin ellas se desactivan las claves de acceso o los PDF). Con Docker: `docker compose up -d --build` con un `.env` mínimo (`JWT_SECRET`, `APP_URL`, `RECETAS_DATOS=./data`). Sin correo, los enlaces de verificación salen en el registro.

## Comprobar un cambio
1. `python -m py_compile app/*.py`.
2. Arrancar y comprobar: `/healthz` → 200; una ruta `/api/…` sin sesión → 401; que **no arranca** sin `JWT_SECRET`.
3. Alta → verificación → 2FA → guardar una receta desde un enlace con JSON-LD (sin IA) y otra sin datos estructurados (debe quedar como **borrador**, sin inventar nada).
4. Comprobar que una receta repetida dice «Ya la tenías» y que borrar un recetario **no** borra sus recetas.
5. Si tocas el prompt del atajo: subir `ATAJO_VERSION` (`almacen.py`) y el valor `v` del prompt; la app avisa a quien tenga un atajo desactualizado.
6. No hay pruebas automáticas.

## Reglas del código
- **Nunca se borran recetas en lote ni automáticamente:** solo una a una y con confirmación. Ninguna función de recetarios, descubrir o duplicados puede borrar recetas.
- **La IA no inventa:** solo usa el texto que hay; si no hay receta clara, borrador con su enlace.
- Rechazar siempre enlaces a direcciones internas en cualquier lectura de páginas.
- Las claves de usuario (YouTube, Cookidoo) se guardan **cifradas** y nunca se devuelven al navegador; las claves del atajo se guardan con *hash*.
- Solo biblioteca estándar salvo `webauthn`, `reportlab` y `pillow`. Sin *build* de frontend.
- Los datos están en la carpeta de `RECETAS_DATOS`; cualquier cambio de esquema debe migrar al arrancar sin perder datos.

## Despliegue
Stack de Portainer desde el repositorio (`pull_policy: build`). Los datos sobreviven al redespliegue. Tras desplegar, abrir `/healthz` y entrar.

## Documentación: qué tocar con cada cambio
| Si cambia… | Actualizar |
|---|---|
| Cómo funciona, rutas o datos | `docs/FUNCIONAMIENTO.md` |
| Lo que ve o hace el usuario | `Manual_Usuario_Recetas.md` y `Manual_Usuario.html` |
| Instalación, atajo o variables | `README.md` |
| Cualquier versión | `CHANGELOG.md` |
| Archivos o carpetas | `STRUCTURE.md` |
