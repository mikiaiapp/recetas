# Recetas — guía para asistentes de IA y mantenedores

**Lee primero** [`docs/FUNCIONAMIENTO.md`](docs/FUNCIONAMIENTO.md) y [`docs/DESARROLLO.md`](docs/DESARROLLO.md). Instalación, atajo y variables: [`README.md`](README.md).

## Reglas de trabajo
- Puedes ejecutar comandos y scripts sin pedir confirmación, salvo acciones destructivas (borrar datos o ficheros, `push --force`) o que afecten a secretos.
- **Nunca borres recetas en lote ni automáticamente**; solo de una en una y con confirmación. Eliminar recetarios, descartar propuestas o fusionar duplicados jamás borra recetas.
- **La IA no inventa**: solo usa el texto que hay; sin receta clara, borrador con su enlace.
- **Si cambias el prompt del atajo**, sube `ATAJO_VERSION` (`almacen.py`) y el valor `v` del prompt.
- Rechaza siempre enlaces a direcciones internas; las claves de usuario (YouTube, Cookidoo) van cifradas y no se devuelven.
- **La app no arranca sin `JWT_SECRET` y `APP_URL`**; no añadas valores por defecto.
- Nunca subas `.env`, claves ni datos de usuarios.
- Tras un cambio: `python -m py_compile app/*.py` y las comprobaciones de `docs/DESARROLLO.md`.
- **Documenta en el mismo cambio:** `docs/FUNCIONAMIENTO.md`, manual, `CHANGELOG.md`, `STRUCTURE.md` y README según corresponda.
- Idioma de la interfaz y de la documentación: **castellano**.
