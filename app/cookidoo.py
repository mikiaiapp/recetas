"""Envío de recetas a Cookidoo a través del servidor MCP no oficial «cookidoo-mcp» (https://github.com/vitaliemiron/cookidoo-mcp), que se lanza como subproceso (stdio).
Cada usuario guarda su cuenta en Ajustes (contraseña cifrada con una clave derivada de JWT_SECRET; nunca se devuelve al navegador). Solo crea una receta propia nueva (nunca modifica ni borra nada de la cuenta);
primero la valida con dry_run y después la sube."""
import base64, hashlib, hmac, json, os, re, shutil, subprocess, tempfile, threading, queue, time

CMD = shutil.which("cookidoo-mcp")
CERROJO = threading.Lock()

def disponible(): return bool(CMD)

# --- las contraseñas se guardan cifradas (HMAC-SHA256 como flujo + etiqueta de autenticidad; clave derivada de JWT_SECRET) y nunca se devuelven al navegador
def _k(): return hashlib.sha256(b"recetas-cookidoo|" + os.environ.get("JWT_SECRET", "").encode()).digest()
def _flujo(k, nonce, n):
    out, c = b"", 0
    while len(out) < n: out += hmac.new(k, nonce + c.to_bytes(4, "big"), hashlib.sha256).digest(); c += 1
    return out[:n]
def cifrar(txt):
    k, nonce, d = _k(), os.urandom(16), (txt or "").encode()
    ct = bytes(a ^ b for a, b in zip(d, _flujo(k, nonce, len(d))))
    return base64.urlsafe_b64encode(nonce + ct + hmac.new(k, nonce + ct, hashlib.sha256).digest()).decode()
def descifrar(tok):
    try:
        b = base64.urlsafe_b64decode(tok.encode()); nonce, ct, tag = b[:16], b[16:-32], b[-32:]; k = _k()
        if not hmac.compare_digest(tag, hmac.new(k, nonce + ct, hashlib.sha256).digest()): return ""
        return bytes(a ^ c for a, c in zip(ct, _flujo(k, nonce, len(ct)))).decode()
    except Exception: return ""

def _pais(c):
    p = re.sub(r"[^a-z]", "", (c.get("pais") or "").lower())[:2]
    return p if len(p) == 2 else "es"
def _idioma(c):
    """Cookidoo pide el idioma con su región (es-ES): «es» a secas se completa con el país; se limpian espacios y rayas «bonitas» del teclado del iPhone."""
    i = re.sub(r"[\u2010-\u2015\u2212_]", "-", str(c.get("idioma") or "")); i = re.sub(r"[^A-Za-z-]", "", i).strip("-")
    m = re.fullmatch(r"([A-Za-z]{2,3})(?:-([A-Za-z]{2}))?", i)
    if not m: return "es-ES" if _pais(c) == "es" else "en-%s" % _pais(c).upper()
    return "%s-%s" % (m.group(1).lower(), (m.group(2) or _pais(c)).upper())

class MCP:
    """Cliente mínimo del protocolo MCP sobre stdio (JSON-RPC, un mensaje por línea)."""
    def __init__(self, cuenta):
        entorno = {k: v for k, v in os.environ.items() if not k.startswith("COOKIDOO_") and k not in ("JWT_SECRET", "GEMINI_API_KEY")}
        casa = "/tmp/cookidoo-home"; os.makedirs(casa, exist_ok=True)         # HOME escribible (el proceso corre sin privilegios y HOME puede apuntar a /root)
        self.err = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
        self.p = subprocess.Popen([CMD], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, bufsize=1, cwd=casa,
                                  env={**entorno, "HOME": casa, "XDG_CACHE_HOME": casa + "/c", "XDG_CONFIG_HOME": casa + "/f", "XDG_DATA_HOME": casa + "/d", "PYTHONUNBUFFERED": "1", "FASTMCP_SHOW_CLI_BANNER": "false", "NO_COLOR": "1", "COOKIDOO_EMAIL": cuenta["email"], "COOKIDOO_PASSWORD": cuenta["clave"], "COOKIDOO_COUNTRY": _pais(cuenta), "COOKIDOO_LANGUAGE": _idioma(cuenta)})
        self.q = queue.Queue(); self.n = 0
        threading.Thread(target=self._leer, daemon=True).start()
        self.llamar("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "recetas", "version": "1"}}, 60)
        self._enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
    def _leer(self):
        for l in self.p.stdout:
            try: self.q.put(json.loads(l))
            except Exception: pass
        self.q.put(None)
    def _motivo(self):
        try:
            self.p.wait(timeout=3); self.err.seek(0); t = re.sub(r"\s+", " ", self.err.read()).strip()[-280:]
            return " (código %s%s)" % (self.p.returncode, ": " + t if t else "")
        except Exception: return ""
    def _enviar(self, m): self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()
    def llamar(self, metodo, params, espera=90):
        self.n += 1; i = self.n; self._enviar({"jsonrpc": "2.0", "id": i, "method": metodo, "params": params}); fin = time.time() + espera
        while True:
            try: m = self.q.get(timeout=max(1, fin - time.time()))
            except queue.Empty: raise RuntimeError("Cookidoo no responde")
            if m is None: raise RuntimeError("el conector de Cookidoo se ha cerrado" + self._motivo())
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

_RARO = re.compile("[\U00010000-\U0010FFFF\u2190-\u2BFF\u2600-\u27BF\uFE00-\uFE0F\u200B-\u200F\u2028-\u202F\u2060-\u206F\uFFF0-\uFFFF\x00-\x08\x0b-\x1f]")
def _limpio(t, n):
    """Texto apto para Cookidoo: sin emojis ni símbolos raros, una sola línea y con largo acotado."""
    t = re.sub(r"\s+", " ", _RARO.sub("", str(t))).strip()
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0] + "…"
def _entero(txt, defecto, minimo=1, maximo=999):
    m = re.search(r"\d+", str(txt or "")); v = int(m.group(0)) if m else defecto
    return max(minimo, min(maximo, v))
def _minutos(txt, defecto):
    t = str(txt or "").lower(); h = re.search(r"(\d+)\s*h", t); m = re.search(r"(\d+)\s*min", t)
    if h or m: return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0) or defecto
    return _entero(t, defecto) if re.search(r"\d", t) else defecto

def _exige(texto, marca, que):
    """Las herramientas del conector devuelven los fallos como texto normal (sin marcar error): se comprueba la frase de éxito y, si no está, se muestra lo que dijo el conector."""
    if marca.lower() not in (texto or "").lower(): raise RuntimeError("%s: %s" % (que, re.sub(r"\s+", " ", texto or "sin respuesta")[:700]))
    return texto

def probar(cuenta):
    """Comprueba el acceso a Cookidoo con esa cuenta (lanza RuntimeError si no entra)."""
    if not disponible(): raise RuntimeError("el conector de Cookidoo no está instalado en el servidor")
    with CERROJO:
        c = MCP(cuenta)
        try: _exige(c.herramienta("connect_to_cookidoo", espera=90), "successfully connected", "no he podido entrar en Cookidoo (país %s, idioma %s)" % (_pais(cuenta), _idioma(cuenta)))
        finally: c.cerrar()

def enviar(receta, cuenta):
    """Crea la receta en la cuenta de Cookidoo indicada. Devuelve un texto de resultado; lanza RuntimeError si algo falla."""
    if not disponible(): raise RuntimeError("el conector de Cookidoo no está instalado en el servidor")
    ing = [str(x) for x in receta.get("ingredientes") or []]; pasos = [str(x) for x in receta.get("pasos") or []]
    if not ing or not pasos: raise RuntimeError("la receta necesita ingredientes y pasos")
    total = _minutos(receta.get("tiempo"), 60)
    if not 10 <= total <= 1440: total = 60                      # tiempos raros del texto: se usan los valores habituales del conector
    with CERROJO:
        c = MCP(cuenta)
        try:
            _exige(c.herramienta("connect_to_cookidoo"), "successfully connected", "no he podido entrar en Cookidoo (país %s, idioma %s)" % (_pais(cuenta), _idioma(cuenta)))
            crudo = _exige(c.herramienta("generate_recipe_structure", {"name": _limpio(receta["titulo"], 100) or "Receta", "ingredients": "\n".join(filter(None, (_limpio(x, 150) for x in ing))),
                           "steps": "\n".join(filter(None, (_limpio(x, 500) for x in pasos))), "servings": _entero(receta.get("raciones"), 4, 1, 20) if re.search(r"\d", str(receta.get("raciones") or "")) else 4, "prep_time": min(total, max(5, total // 3)),
                           "total_time": total, "hints": "Receta importada de la app Recetas; sin ajustes de máquina."}), "validated successfully", "Cookidoo no acepta la receta")
            esq = crudo[crudo.index("{"):crudo.rindex("}") + 1]                       # el conector rodea el JSON con frases: se pasa solo el JSON
            previa = c.herramienta("upload_custom_recipe", {"recipe_json": esq, "dry_run": True})              # primero se valida
            _exige(previa, '"dry_run": true', "Cookidoo no acepta la receta")
            fin = _exige(c.herramienta("upload_custom_recipe", {"recipe_json": esq, "dry_run": False}, 180), "created successfully", "Cookidoo no ha creado la receta")
            return re.sub(r"\s+", " ", fin)[:300]
        finally: c.cerrar()
