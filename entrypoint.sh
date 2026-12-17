#!/bin/sh
# Arranque: prepara la carpeta de datos y baja de privilegios.
#  · Si la carpeta de datos está vacía y existe el volumen antiguo montado en /viejo (instalaciones anteriores), copia sus datos (sin borrarlos del volumen).
#  · Deja la carpeta de datos a nombre del usuario sin privilegios (una carpeta nueva creada por Docker pertenece a root).
set -e
D="${DATA_DIR:-/data}"; V=/viejo
mkdir -p "$D"
if [ -d "$V" ] && [ -n "$(ls -A "$V" 2>/dev/null)" ] && [ -z "$(ls -A "$D" 2>/dev/null)" ]; then
  echo "[recetas] Copiando los datos del volumen anterior a la carpeta de datos…"
  cp -a "$V"/. "$D"/ && echo "[recetas] Copia hecha (el volumen anterior no se ha borrado)."
fi
chown -R 10001:10001 "$D" 2>/dev/null || true
if command -v setpriv >/dev/null 2>&1; then exec setpriv --reuid=10001 --regid=10001 --init-groups python -I /app/servidor.py; fi
exec python -I /app/servidor.py
