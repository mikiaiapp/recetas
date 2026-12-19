"""Envío de recetas a Cookidoo a través del servidor MCP no oficial «cookidoo-mcp» (https://github.com/vitaliemiron/cookidoo-mcp), que se lanza como subproceso (stdio).
Las credenciales NO se guardan en la base: llegan solo por las variables COOKIDOO_EMAIL y COOKIDOO_PASSWORD del stack. Solo crea una receta propia nueva (nunca modifica ni borra nada de la cuenta);
primero la valida con dry_run y después la sube. Quien puede usarlo: COOKIDOO_USUARIOS (correos separados por comas) o, si no se define, el dueño del espacio."""
import json, os, re, shutil, subprocess, threading, queue, time

EMAIL, CLAVE = os.environ.get("COOKIDOO_EMAIL", ""), os.environ.get("COOKIDOO_PASSWORD", "")
USUARIOS = {x.strip().lower() for x in os.environ.get("COOKIDOO_USUARIOS", "").split(",") if x.strip()}
CMD = shutil.which("cookidoo-mcp")
CERROJO = threading.Lock()

def configurado(): return bool(EMAIL and CLAVE and CMD)
def permitido(email, es_dueno):
    return configurado() and ((email or "").lower() in USUARIOS if USUARIOS else bool(es_dueno))

class MCP:
    """Cliente mínimo del protocolo MCP sobre stdio (JSON-RPC, un mensaje por línea)."""
    def __init__(self):
        self.p = subprocess.Popen([CMD], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                  env={**os.environ, "COOKIDOO_EMAIL": EMAIL, "COOKIDOO_PASSWORD": CLAVE})
        self.q = queue.Queue(); self.n = 0
        threading.Thread(target=self._leer, daemon=True).start()
        self.llamar("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "recetas", "version": "1"}}, 60)
        self._enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
    def _leer(self):
        for l in self.p.stdout:
            try: self.q.put(json.loads(l))
            except Exception: pass
        self.q.put(None)
    def _enviar(self, m): self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()
    def llamar(self, metodo, params, espera=90):
        self.n += 1; i = self.n; self._enviar({"jsonrpc": "2.0", "id": i, "method": metodo, "params": params}); fin = time.time() + espera
        while True:
            try: m = self.q.get(timeout=max(1, fin - time.time()))
            except queue.Empty: raise RuntimeError("Cookidoo no responde")
            if m is None: raise RuntimeError("el conector de Cookidoo se ha cerrado")
            if m.get("id") == i:
                if "error" in m: raise RuntimeError(str(m["error"].get("message") or m["error"])[:200])
                return m.get("result") or {}
    def herramienta(self, nombre, args=None, espera=120):
        r = self.llamar("tools/call", {"name": nombre, "arguments": args or {}}, espera)
        texto = "\n".join(c.get("text", "") for c in (r.get("content") or []) if c.get("type") == "text")
        if r.get("isError"): raise RuntimeError(texto[:300] or "error de Cookidoo")
        return texto
    def cerrar(self):
        try: self.p.stdin.close(); self.p.terminate()
        except Exception: pass

def _entero(txt, defecto, minimo=1, maximo=999):
    m = re.search(r"\d+", str(txt or "")); v = int(m.group(0)) if m else defecto
    return max(minimo, min(maximo, v))
def _minutos(txt, defecto):
    t = str(txt or "").lower(); h = re.search(r"(\d+)\s*h", t); m = re.search(r"(\d+)\s*min", t)
    if h or m: return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0) or defecto
    return _entero(t, defecto) if re.search(r"\d", t) else defecto

def enviar(receta):
    """Crea la receta en Cookidoo (cuenta de las variables del stack). Devuelve un texto de resultado; lanza RuntimeError si algo falla."""
    if not configurado(): raise RuntimeError("Cookidoo no está configurado en el servidor")
    ing = [str(x) for x in receta.get("ingredientes") or []]; pasos = [str(x) for x in receta.get("pasos") or []]
    if not ing or not pasos: raise RuntimeError("la receta necesita ingredientes y pasos")
    total = _minutos(receta.get("tiempo"), 45)
    with CERROJO:
        c = MCP()
        try:
            c.herramienta("connect_to_cookidoo")
            esq = c.herramienta("generate_recipe_structure", {"name": str(receta["titulo"])[:120], "ingredients": ing, "steps": pasos, "servings": _entero(receta.get("raciones"), 4, 1, 99),
                                                                "prep_time": max(5, total // 3), "total_time": total, "hints": "Receta importada de la app Recetas; sin ajustes de máquina."})
            c.herramienta("upload_custom_recipe", {"recipe_json": esq, "dry_run": True})              # primero se valida
            return c.herramienta("upload_custom_recipe", {"recipe_json": esq, "dry_run": False}, 180)[:500]
        finally: c.cerrar()
