#!/bin/sh
# Arranque de «Recetas»: prepara la carpeta de datos y baja de privilegios, dejando rastro en el registro del contenedor.
#  · Si la carpeta de datos está vacía y existe el volumen antiguo montado en /viejo (instalaciones anteriores), copia sus datos (sin borrarlos del volumen).
#  · Deja la carpeta de datos a nombre del usuario sin privilegios (una carpeta nueva creada por Docker pertenece a root).
#  · Si ese usuario no puede escribir (permisos del NAS), arranca como root en lugar de caerse.
D="${DATA_DIR:-/data}"; V=/viejo
echo "[recetas] arranque como $(id -u):$(id -g); carpeta de datos: $(ls -ld "$D" 2>&1)"
mkdir -p "$D" || echo "[recetas] AVISO: no se pudo crear $D"
if [ -d "$V" ] && [ -n "$(ls -A "$V" 2>/dev/null)" ] && [ -z "$(ls -A "$D" 2>/dev/null)" ]; then
  echo "[recetas] Copiando los datos del volumen anterior a la carpeta de datos…"
  if cp -a "$V"/. "$D"/; then echo "[recetas] Copia hecha (el volumen anterior no se ha borrado)."; else echo "[recetas] ERROR copiando los datos; no se continúa para no arrancar vacía"; exit 1; fi
fi
chown -R 10001:10001 "$D" 2>/dev/null || echo "[recetas] AVISO: no se pudo cambiar el propietario de $D"
if command -v setpriv >/dev/null 2>&1 && setpriv --reuid=10001 --regid=10001 --init-groups sh -c "touch '$D/.prueba' && rm -f '$D/.prueba'" 2>/dev/null; then
  echo "[recetas] carpeta escribible: arranco sin privilegios"
  exec setpriv --reuid=10001 --regid=10001 --init-groups python -I /app/servidor.py
fi
echo "[recetas] AVISO: el usuario sin privilegios no puede escribir en $D (o falta setpriv); arranco como root"
exec python -I /app/servidor.py
