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

VELOCIDADES = {"soft", "0.5", "1", "1.5", "2", "2.5", "3", "3.5", "4", "4.5", "5", "5.5", "6", "6.5", "7", "7.5", "8", "8.5", "9", "9.5", "10"}

def guiar(receta):
    """Pasos para Cookidoo. Con IA, se separan «pesar/añadir» y «acción de la máquina» y se anota tiempo/temperatura/velocidad SOLO si el texto de la receta los indica; sin IA, texto normal.
    Devuelve [{"texto": …, "ajuste": {marcador, segundos, temperatura, velocidad, inversa} | None}]."""
    pasos = [str(x) for x in receta.get("pasos") or []]
    simple = [{"texto": _limpio(p, 500)} for p in pasos if _limpio(p, 500)]
    try:
        import importar as I
        if not I.CLAVE_IA: return simple
        d = I._gemini("Eres un adaptador de recetas a la Thermomix (Cookidoo). Recibes una receta y devuelves sus pasos listos para Cookidoo.\n"
                      "Reglas: 1) Usa SOLO lo que dice la receta; no inventes ingredientes, pasos ni ajustes. 2) Mantén el sentido y casi las mismas palabras de cada paso; puedes dividir un paso en dos para que añadir/pesar ingredientes quede separado de la acción de la máquina. "
                      "3) Si el paso indica ajustes de la Thermomix (por ejemplo «5 min/100 °C/vel 2», «10 seg/vel 7», «giro inverso»), incluye esa frase en el texto y devuélvela en «ajuste»: marcador (la frase EXACTA dentro de texto), segundos (entero), temperatura (grados C entero o null), velocidad (texto: soft, 0.5, 1 … 10; si hay temperatura, como máximo 6), inversa (true/false). "
                      "Si no hay ajustes, ajuste es null. 4) Cada paso en una sola línea, máximo 500 caracteres, en castellano. "
                      'Responde solo JSON: {"pasos":[{"texto":"…","ajuste":null|{"marcador":"…","segundos":0,"temperatura":null,"velocidad":"1","inversa":false}}]}\n\n'
                      "Receta: %s\nIngredientes:\n%s\nPasos:\n%s" % (receta.get("titulo"), "\n".join(map(str, receta.get("ingredientes") or [])), "\n".join("%d. %s" % (k + 1, p) for k, p in enumerate(pasos))))
        lista = (d or {}).get("pasos") if isinstance(d, dict) else None
        if not isinstance(lista, list) or not lista: return simple
        out = []
        for p in lista[:60]:
            t = _limpio((p or {}).get("texto"), 500)
            if not t: continue
            a = p.get("ajuste") if isinstance(p.get("ajuste"), dict) else None; aj = None
            try:
                if a and str(a.get("marcador") or "") in t:
                    seg, vel = int(a["segundos"]), str(a["velocidad"]).strip()
                    temp = int(a["temperatura"]) if a.get("temperatura") else None
                    if 1 <= seg <= 5940 and vel in VELOCIDADES and not (temp and vel != "soft" and float(vel) > 6) and (temp is None or 30 <= temp <= 120):
                        aj = {"marcador": str(a["marcador"]), "segundos": seg, "temperatura": temp, "velocidad": vel, "inversa": bool(a.get("inversa"))}
            except Exception: aj = None
            out.append({"texto": t, "ajuste": aj})
        return out or simple
    except Exception:
        return simple

def _interprete():
    try: m = re.match(r"#!\s*(\S+)", open(CMD, encoding="utf-8", errors="replace").readline()); return m.group(1) if m else None
    except Exception: return None

def enviar(receta, cuenta, foto=None):
    """Crea la receta en la cuenta de Cookidoo indicada y la rellena (ingredientes, pasos con ajustes de máquina cuando los hay, raciones, tiempos). Devuelve un texto de resultado; lanza RuntimeError si no queda creada y rellena."""
    if not disponible(): raise RuntimeError("el conector de Cookidoo no está instalado en el servidor")
    ing = [x for x in (_limpio(i, 150) for i in receta.get("ingredientes") or []) if x]; pasos_orig = receta.get("pasos") or []
    if not ing or not pasos_orig: raise RuntimeError("la receta necesita ingredientes y pasos")
    total = _minutos(receta.get("tiempo"), 60)
    if not 10 <= total <= 1440: total = 60
    py = _interprete()
    if not py: raise RuntimeError("no encuentro el Python del conector de Cookidoo")
    pasos = guiar(receta)
    entrada = {"email": cuenta["email"], "clave": cuenta["clave"], "pais": _pais(cuenta), "idioma": _idioma(cuenta),
               "receta": {"nombre": _limpio(receta["titulo"], 100) or "Receta", "ingredientes": ing, "pasos": pasos,
                          "raciones": _entero(receta.get("raciones"), 4, 1, 20) if re.search(r"\d", str(receta.get("raciones") or "")) else 4,
                          "prep": min(total, max(5, total // 3)), "total": total, "notas": "", "foto": foto or ""}}
    casa = "/tmp/cookidoo-home"; os.makedirs(casa, exist_ok=True)
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("COOKIDOO_") and k not in ("JWT_SECRET", "GEMINI_API_KEY")}
    with CERROJO:
        try: r = subprocess.run([py, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "cookidoo_directo.py")], input=json.dumps(entrada), capture_output=True, text=True, timeout=240, cwd=casa, env={**entorno, "HOME": casa})
        except subprocess.TimeoutExpired: raise RuntimeError("Cookidoo tarda demasiado en responder")
    try: res = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    except Exception: raise RuntimeError("respuesta inesperada del conector" + (": " + re.sub(r"\s+", " ", r.stderr)[-200:] if r.stderr else ""))
    if not res.get("ok"):
        det = "; ".join("%s: %s" % (k, v) for k, v in (res.get("fallos") or {}).items())
        raise RuntimeError(res.get("error") or ("Cookidoo rechazó el contenido de la receta (%s)" % (det or "sin detalle")))
    falta = list((res.get("fallos") or {}).keys())
    return "Receta creada y rellenada en Cookidoo%s (%d pasos con ajustes de la Thermomix)%s%s" % (": " + res.get("url", "") if res.get("url") else "", res.get("pasos_guiados", 0), " con foto" if "foto" in (res.get("hechos") or []) else "", ". No se pudo guardar: " + ", ".join(falta) if falta else "")
