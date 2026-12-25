#!/usr/bin/env python3
"""Usuarios de «Recetas», según el estándar de usuarios de ContaMiki (verificación del correo con enlace, acceso con sesión, doble factor con
app autenticadora, recuperación y cambio de contraseña, correo por servicio central o SMTP), con tres diferencias pensadas para una
app con datos privados expuesta a internet:
  · REGISTRO: con REGISTRO_ABIERTO=true (por defecto) cualquiera puede crear su cuenta y recibe un espacio vacío; con REGISTRO_ABIERTO=false solo pueden los correos de ALLOWED_EMAILS y los invitados por un usuario (que se unen al espacio de quien invita). No se revela si un correo está autorizado;
  · DOBLE FACTOR OBLIGATORIO: sin el código de la app autenticadora no hay sesión;
  · contraseña de al menos 10 caracteres, bloqueo tras 5 intentos fallidos (15 min), cookie HttpOnly + SameSite=Strict (+ Secure con HTTPS).
Solo biblioteca estándar de Python: contraseñas con scrypt, TOTP (RFC 6238) propio, QR en el navegador.

Variables de entorno: REGISTRO_ABIERTO (true por defecto) · ALLOWED_EMAILS (con registro cerrado) · APP_URL (para los enlaces de los correos) · JWT_SECRET (firma de sesiones; obligatoria) · APP_NAME ·
  correo: CENTRAL_EMAIL_URL + CENTRAL_EMAIL_KEY (servicio central) o SMTP_HOST/SMTP_PORT/SMTP_SECURE/SMTP_USER/SMTP_PASS/SMTP_FROM;
  sin ninguno, los correos se escriben en el registro del contenedor. Datos en DATA_DIR (por defecto /data).
Administración (dentro del contenedor): python usuarios.py listar | verificar <correo> | reset2fa <correo> | borrar <correo> | clave <correo>"""
import base64, hashlib, hmac, html, ipaddress, json, os, re, secrets, smtplib, ssl, struct, sys, threading, time, urllib.parse, urllib.request
from email.message import EmailMessage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import passkeys_web as PK   # claves de acceso (Face ID / huella); se desactiva solo si falta la librería «webauthn»

DB = os.environ.get("DATA_DIR", "/data")
F_USERS = DB + "/usuarios.json"
APP = os.environ.get("APP_NAME", "Recetas")
DIAS, MIN_CLAVE = 30, 10
CERROJO = threading.Lock()
FALLOS = {}

ABIERTO = os.environ.get("REGISTRO_ABIERTO", "true").strip().lower() not in ("false", "0", "no")
EMAILS = {e.strip().lower() for e in os.environ.get("ALLOWED_EMAILS", "").split(",") if e.strip()}
F_INV = DB + "/invitaciones.json"
def invitados():
    try: return json.load(open(F_INV, encoding="utf-8"))
    except FileNotFoundError: return {}
def autorizado(e): return ABIERTO or e in EMAILS or e in invitados()
def invitador(e): return (invitados().get(e) or {}).get("por")
def invitar(e, por):
    inv = invitados(); inv[e] = {"por": por, "fecha": time.strftime("%Y-%m-%d %H:%M")}
    os.makedirs(DB, exist_ok=True); tmp = F_INV + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(inv, f, indent=1, ensure_ascii=False)
    os.replace(tmp, F_INV)
    link = URL + "/registro"
    correo(e, f"Te han invitado a {APP}", f"{por} te ha invitado a {APP}. Crea tu cuenta aquí (usa este mismo correo): {link}",
           f'<p>{html.escape(por)} te ha invitado a {APP}.</p><p>Crea tu cuenta con este mismo correo:</p><a href="{link}">{link}</a>')
URL = os.environ.get("APP_URL", "").rstrip("/")
CENTRAL_URL = os.environ.get("CENTRAL_EMAIL_URL", "")
CENTRAL_KEY = os.environ.get("CENTRAL_EMAIL_KEY", "")
def activo(): return bool(URL and os.environ.get("JWT_SECRET") and (ABIERTO or EMAILS))
CLAVE = os.environ.get("JWT_SECRET", "").encode()

# ------------------------------------------------------------------ almacén de usuarios
def leer():
    try: return json.load(open(F_USERS, encoding="utf-8"))
    except FileNotFoundError: return {}
def guardar(u):
    os.makedirs(DB, exist_ok=True)
    tmp = F_USERS + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(u, f, indent=1, ensure_ascii=False)
    os.replace(tmp, F_USERS)

def hash_clave(p, salt=None):
    salt = salt or os.urandom(16)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(hashlib.scrypt(p.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)).decode()
def clave_ok(p, h):
    try:
        _, s, d = h.split("$"); return hmac.compare_digest(base64.b64decode(d), hashlib.scrypt(p.encode(), salt=base64.b64decode(s), n=2**14, r=8, p=1, dklen=32))
    except Exception: return False
_FALSO = hash_clave("no-existe")      # para gastar el mismo tiempo cuando el usuario no existe

def correo_valido(e): return bool(re.fullmatch(r"[^<>()\[\]\\.,;:\s@\"]+(\.[^<>()\[\]\\.,;:\s@\"]+)*@([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}", e))

# ------------------------------------------------------------------ TOTP (RFC 6238, SHA-1, 6 dígitos, 30 s)
def _totp(secreto, paso):
    k = base64.b32decode(secreto + "=" * (-len(secreto) % 8))
    h = hmac.new(k, struct.pack(">Q", paso), "sha1").digest(); o = h[-1] & 15
    return "%06d" % ((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)
def totp_ok(u, secreto, codigo):
    """Acepta ±1 paso de reloj y no deja reutilizar un código ya usado."""
    codigo = re.sub(r"\s", "", codigo or ""); ahora = int(time.time() // 30)
    for p in (ahora, ahora - 1, ahora + 1):
        if p > u.get("ultimo_paso", 0) and hmac.compare_digest(_totp(secreto, p), codigo):
            u["ultimo_paso"] = p; return True
    return False

# ------------------------------------------------------------------ tokens firmados (sesión y pasos intermedios)
def _b64(b): return base64.urlsafe_b64encode(b).decode().rstrip("=")
def firmar(d):
    c = _b64(json.dumps(d, separators=(",", ":")).encode()); return c + "." + _b64(hmac.new(CLAVE, c.encode(), "sha256").digest())
def abrir(tok):
    try:
        c, s = tok.split(".")
        if not hmac.compare_digest(s, _b64(hmac.new(CLAVE, c.encode(), "sha256").digest())): return None
        d = json.loads(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)))
        return d if d.get("exp", 0) > time.time() else None
    except Exception: return None

# ------------------------------------------------------------------ límite de intentos
def bloqueado(k, maximo=5, ventana=900):
    ahora = time.time(); FALLOS[k] = [x for x in FALLOS.get(k, []) if ahora - x < ventana]; return len(FALLOS[k]) >= maximo
def fallo(k): FALLOS.setdefault(k, []).append(time.time())

# ------------------------------------------------------------------ correo (central → SMTP → registro)
def _enviar(to, asunto, texto, html_):
    cu, ck = CENTRAL_URL, CENTRAL_KEY
    try:
        if cu and ck:
            base = cu if cu.startswith("http") else "https://" + cu
            r = urllib.request.Request(base + "/send", data=json.dumps({"to": to, "subject": asunto, "text": texto, "html": html_, "key": ck, "fromName": APP}).encode(), headers={"Content-Type": "application/json"})
            ok = json.load(urllib.request.urlopen(r, timeout=20)).get("success")
            print(f"[recetas] correo central a {to}: {'ok' if ok else 'ERROR'}", flush=True); return
        host, user, pw = os.environ.get("SMTP_HOST"), os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
        port, de = int(os.environ.get("SMTP_PORT") or 587), os.environ.get("SMTP_FROM")
        if host:
            m = EmailMessage(); m["Subject"], m["To"], m["From"] = asunto, to, f'"{APP}" <{de or user}>'
            m.set_content(texto); m.add_alternative(html_, subtype="html")
            seguro = (os.environ.get("SMTP_SECURE", "").lower() == "true") or port == 465
            with (smtplib.SMTP_SSL(host, port, timeout=20) if seguro else smtplib.SMTP(host, port, timeout=20)) as s:
                if not seguro: s.starttls(context=ssl.create_default_context())
                if user: s.login(user, pw)
                s.send_message(m)
            print(f"[recetas] correo SMTP a {to}: ok", flush=True); return
        print(f"[recetas] Correo sin configurar (modo prueba) a {to} | {asunto} | {texto}", flush=True)
    except Exception as e: print(f"[recetas] ERROR enviando correo a {to}: {type(e).__name__} {str(e)[:120]}", flush=True)
def correo(to, asunto, texto, html_): threading.Thread(target=_enviar, args=(to, asunto, texto, html_), daemon=True).start()

# ------------------------------------------------------------------ páginas
SW_PK = (PK.JS + PK.INTERRUPTOR_2FA + PK.INTERRUPTOR_2FA_JS) if PK.DISPONIBLE else ""   # «Entrar con Face ID / huella la próxima vez»
CSS = '''*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f1e7;font-family:-apple-system,'Helvetica Neue',Arial,sans-serif;color:#1a1a1a}
.t{background:#fff;border:1px solid #ddd5c4;border-radius:6px;padding:2rem 1.5rem;width:min(92vw,380px);text-align:center}
img.l{width:64px;height:64px;border-radius:12px}h1{font-family:'Arial Black','Helvetica Neue',Arial,sans-serif;text-transform:uppercase;font-size:1.15rem;letter-spacing:-.01em;margin:.8rem 0 1rem}p{color:#5d5a52;font-size:.92rem;line-height:1.4}
input[type=text],input[type=password],input[type=email]{width:100%;font:inherit;font-size:1rem;padding:.75rem .9rem;border:1px solid #ddd5c4;border-radius:4px;margin-bottom:.7rem;background:#fff}
label.c{display:flex;gap:.55rem;align-items:center;text-align:left;font-size:.92rem;color:#3a3832;margin:.3rem 0 1rem}label.c input{width:20px;height:20px}
button{width:100%;font:inherit;font-weight:700;font-size:1rem;padding:.8rem;border:1px solid #2c5512;border-radius:8px;background:#3f7a1c;color:#fff;box-shadow:0 4px 0 #8dc63f,0 8px 14px rgba(0,0,0,.14);margin-bottom:6px}button:active{transform:translateY(3px);box-shadow:0 1px 0 #8dc63f}
.e{color:#b3261e;font-size:.9rem;margin-bottom:.8rem}.o{color:#2e7d32;font-size:.9rem;margin-bottom:.8rem}a{color:#1a1a1a;font-weight:600}.v{display:flex;justify-content:space-between;margin-top:1rem;font-size:.88rem}
code{background:#eee8da;padding:.15rem .4rem;border-radius:3px;font-size:.85rem;word-break:break-all}'''
def pagina(titulo, cuerpo, extra_head=""):
    return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f6f1e7"><meta name="robots" content="noindex,nofollow">'
            f'<link rel="icon" type="image/png" href="/favicon.png?v=2"><link rel="apple-touch-icon" href="/apple-touch-icon.png?v=2"><title>{html.escape(titulo)}</title><link rel="manifest" href="/manifest.webmanifest"><style>{CSS}{PK.CSS}</style>{extra_head}</head><body><div class="t"><img class="l" src="/icon.png?v=2" alt="">'
            f'<h1>{html.escape(titulo)}</h1>{cuerpo}</div></body></html>')
def _msg(tipo, t): return f'<div class="{tipo}">{html.escape(t)}</div>' if t else ""
def _nxt(n): return n if isinstance(n, str) and n.startswith("/") and not n.startswith("//") else "/"

# ------------------------------------------------------------------ utilidades del manejador
def _ip(h):
    a = h.client_address[0]; xff = [x.strip() for x in h.headers.get("X-Forwarded-For", "").split(",") if x.strip()]
    try:
        if xff and (ipaddress.ip_address(a).is_private or ipaddress.ip_address(a).is_loopback): return xff[-1]   # la añade el proxy de confianza
    except ValueError: pass
    return a
def _seguro(h):
    """Cookie «Secure» cuando se entra por HTTPS (cabecera del proxy o dominio público); por la IP de casa (http) no, o el navegador no la guardaría."""
    return h.headers.get("X-Forwarded-Proto", "").lower() == "https" or (URL.startswith("https") and h.headers.get("Host", "").lower() == urllib.parse.urlparse(URL).netloc.lower())
def _cookie(h, nombre, valor, seg=None):
    c = f"{nombre}={valor}; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if _seguro(h) else "")
    return c + (f"; Max-Age={seg}" if seg is not None else "")
def _leer_cookie(h, nombre):
    for p in h.headers.get("Cookie", "").split(";"):
        k, _, v = p.strip().partition("=")
        if k == nombre: return v
    return ""
def _form(h):
    n = int(h.headers.get("Content-Length", "0") or 0)
    if not 0 < n < 4000: return {}
    return {k: v[0] for k, v in urllib.parse.parse_qs(h.rfile.read(n).decode("utf-8", "replace")).items()}
def _html(h, cuerpo, cod=200, extra=None): h._resp(cod, cuerpo, "text/html; charset=utf-8", extra)
def _ir(h, destino, cookies=()):
    h.send_response(303); h.send_header("Location", destino); h.send_header("Cache-Control", "no-store")
    for c in cookies: h.send_header("Set-Cookie", c)
    h.send_header("Content-Length", "0"); h.end_headers()
BORRAR = lambda h, n: _cookie(h, n, "", 0)

def _sesion_cookie(h, email, u, pers):
    seg = DIAS * 86400 if pers else 12 * 3600
    return _cookie(h, "recetas_sesion", firmar({"t": "full", "u": email, "sv": u.get("sv", 0), "p": 1 if pers else 0, "exp": int(time.time()) + seg}), seg if pers else None)

def sesion(h):
    """Devuelve el correo si hay una sesión completa válida (con 2FA); renueva la cookie persistente cuando le queda poco."""
    d = abrir(_leer_cookie(h, "recetas_sesion"))
    if not d or d.get("t") != "full": return None
    u = leer().get(d.get("u"))
    if not u or not u.get("verificado") or not u.get("totp_on") or u.get("sv", 0) != d.get("sv"): return None
    if d.get("p") and d["exp"] - time.time() < (DIAS - 1) * 86400: h._renovar = _sesion_cookie(h, d["u"], u, True)
    return d["u"]

def _paso(h, tipo):
    d = abrir(_leer_cookie(h, "recetas_pre")); return d if d and d.get("t") == tipo else None

# ------------------------------------------------------------------ GET
def get(h, ruta, query):
    if PK.manejar(sys.modules[__name__], h, "GET", ruta): return True
    q = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
    if ruta == "/qr.js":
        return h._resp(200, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "qrcode.js"), "rb").read(), "application/javascript; charset=utf-8", {"Cache-Control": "public, max-age=86400"}) or True
    if ruta == "/" and q.get("action") == "verify": return _verificar(h, q.get("token", "")) or True
    if ruta == "/" and q.get("action") == "reset":
        return _html(h, pagina("Nueva contraseña", f'<form method="post" action="/restablecer"><input type="hidden" name="token" value="{html.escape(q.get("token", ""))}">'
                               f'<input type="password" name="clave" placeholder="Contraseña nueva (mín. {MIN_CLAVE})" autocomplete="new-password" required><button>Cambiar contraseña</button></form>')) or True
    if ruta == "/logout":
        return _ir(h, "/login", [BORRAR(h, "recetas_sesion"), BORRAR(h, "recetas_pre")]) or True
    if ruta == "/login":
        if sesion(h): return _ir(h, "/") or True
        err = _msg("e", "Credenciales inválidas") if q.get("e") else _msg("e", "Demasiados intentos. Espera unos minutos.") if q.get("b") else ""
        ok = _msg("o", {"v": "Cuenta verificada. Ya puedes entrar.", "r": "Contraseña cambiada. Ya puedes entrar."}.get(q.get("m"), ""))
        return _html(h, pagina(APP, f'{ok}{err}{PK.login_html(None, None) if PK.DISPONIBLE else ""}<form method="post" action="/login"><input type="hidden" name="next" value="{html.escape(_nxt(q.get("next", "/")))}">'
            '<input type="email" name="email" placeholder="Correo electrónico" autocomplete="username" autocapitalize="none" required>'
            '<input type="password" name="clave" placeholder="Contraseña" autocomplete="current-password" required>'
            '<label class="c"><input type="checkbox" name="mantener" value="1" checked> Mantener la sesión activa en este dispositivo (30 días)</label><button>Entrar</button></form>'
            '<div class="v"><a href="/olvide">¿Olvidaste la contraseña?</a><a href="/registro">Crear cuenta</a></div>' + PK.login_js(_nxt(q.get("next", "/"))))) or True
    if ruta == "/registro":
        return _html(h, pagina("Crear cuenta", _msg("o", (("Te hemos enviado un correo para activar tu cuenta. Si no lo ves, mira en la carpeta de spam." if ABIERTO else "Si el correo está autorizado, recibirás un mensaje para activar la cuenta.") if q.get("m") else "")) +
            f'<p>Si te han invitado, usa el correo al que te invitaron; si no, crea tu propio recetario.</p><form method="post" action="/registro"><input type="email" name="email" placeholder="Correo electrónico" autocomplete="username" required>'
            f'<input type="password" name="clave" placeholder="Contraseña (mín. {MIN_CLAVE})" autocomplete="new-password" required><button>Registrarme</button></form><div class="v"><a href="/login">Ya tengo cuenta</a></div>')) or True
    if ruta == "/olvide":
        return _html(h, pagina("Recuperar contraseña", _msg("o", "Si la cuenta existe, recibirás un correo con el enlace." if q.get("m") else "") +
            '<form method="post" action="/olvide"><input type="email" name="email" placeholder="Correo electrónico" autocomplete="username" required><button>Enviar enlace</button></form><div class="v"><a href="/login">Volver</a></div>')) or True
    if ruta == "/2fa":
        p = _paso(h, "pre")
        if not p: return _ir(h, "/login") or True
        return _html(h, pagina("Verificación en dos pasos", _msg("e", "Código incorrecto" if q.get("e") else "Demasiados intentos. Espera unos minutos." if q.get("b") else "") +
            '<p>Introduce el código de 6 dígitos de tu app autenticadora.</p><form method="post" action="/2fa"><input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" maxlength="7" placeholder="000000" required>' + SW_PK + '<button>Verificar</button></form><div class="v"><a href="/logout">Cancelar</a></div>')) or True
    if ruta == "/2fa/alta":
        p = _paso(h, "setup")
        if not p: return _ir(h, "/login") or True
        with CERROJO:
            us = leer(); u = us[p["u"]]
            if not u.get("tmp_totp"): u["tmp_totp"] = base64.b32encode(os.urandom(20)).decode().rstrip("="); guardar(us)
            sec = u["tmp_totp"]
        uri = f"otpauth://totp/{urllib.parse.quote(APP)}:{urllib.parse.quote(p['u'])}?secret={sec}&issuer={urllib.parse.quote(APP)}"
        return _html(h, pagina("Activa el doble factor", _msg("e", "Código incorrecto" if q.get("e") else "") +
            '<p>Es obligatorio. Escanea el QR con tu app autenticadora (Google Authenticator, Authy, 1Password…) y escribe el código que muestra.</p><div id="qr"></div>'
            f'<p>Si no puedes escanear, introduce esta clave a mano:<br><code>{sec}</code></p>'
            '<form method="post" action="/2fa/alta"><input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" maxlength="7" placeholder="000000" required>' + SW_PK + '<button>Activar y entrar</button></form>'
            f'<script src="/qr.js"></script><script>var q=qrcode(0,"M");q.addData({json.dumps(uri)});q.make();document.getElementById("qr").innerHTML=q.createSvgTag(5,0);</script>')) or True
    if ruta == "/cuenta":
        e = sesion(h)
        if not e: return _ir(h, "/login") or True
        return _html(h, pagina("Mi cuenta", f'<p>{html.escape(e)}</p>' + _msg("o", "Contraseña cambiada." if q.get("m") else "") + _msg("e", "La contraseña actual no es correcta" if q.get("e") == "1" else f"La nueva contraseña debe tener al menos {MIN_CLAVE} caracteres" if q.get("e") == "2" else "") +
            f'<form method="post" action="/cuenta/clave"><input type="password" name="actual" placeholder="Contraseña actual" autocomplete="current-password" required><input type="password" name="nueva" placeholder="Contraseña nueva (mín. {MIN_CLAVE})" autocomplete="new-password" required><button>Cambiar contraseña</button></form>'
            '<p>Doble factor (app autenticadora): <b>activado</b> (es obligatorio en esta aplicación).</p>'
            + PK.cuenta_html() +
            '<form method="post" action="/cuenta/cerrar-todo"><button style="background:#475569">Cerrar sesión en todos los dispositivos</button></form>'
            '<div class="v"><a href="/">Volver a las recetas</a><a href="/logout">Cerrar sesión</a></div>')) or True
    return False

def _verificar(h, token):
    with CERROJO:
        us = leer(); e = next((k for k, u in us.items() if token and u.get("vtoken") and hmac.compare_digest(u["vtoken"], token)), None)
        if e: us[e]["verificado"] = True; us[e]["vtoken"] = None; guardar(us)
    if e: return _ir(h, "/login?m=v")
    _html(h, pagina("Enlace no válido", '<p>El enlace de verificación no es válido o ya se usó.</p><div class="v"><a href="/login">Ir al acceso</a></div>'), 400)

# ------------------------------------------------------------------ POST
def post(h, ruta):
    f = ruta.split("?")[0]
    if PK.manejar(sys.modules[__name__], h, "POST", f): return True
    if f not in ("/login", "/registro", "/olvide", "/restablecer", "/2fa", "/2fa/alta", "/cuenta/clave", "/cuenta/cerrar-todo", "/reenviar"): return False
    d, ip = _form(h), _ip(h)
    if f == "/login":
        e = (d.get("email") or "").strip().lower()
        if bloqueado("ip:" + ip, 10) or bloqueado("u:" + e): return _ir(h, "/login?b=1") or True
        u = leer().get(e)
        ok = clave_ok(d.get("clave", ""), u["clave"] if u else _FALSO) and u
        if not ok: fallo("ip:" + ip); fallo("u:" + e); time.sleep(1); return _ir(h, "/login?e=1&next=" + urllib.parse.quote(_nxt(d.get("next")))) or True
        if not u.get("verificado"):
            return _html(h, pagina("Cuenta no verificada", f'<p>Revisa tu correo y pulsa el enlace para activar la cuenta.</p><form method="post" action="/reenviar"><input type="hidden" name="email" value="{html.escape(e)}"><button>Reenviar el correo</button></form><div class="v"><a href="/login">Volver</a></div>'), 403) or True
        tipo = "pre" if u.get("totp_on") else "setup"
        tok = firmar({"t": tipo, "u": e, "p": 1 if d.get("mantener") == "1" else 0, "next": _nxt(d.get("next")), "exp": int(time.time()) + 300})
        return _ir(h, "/2fa" if tipo == "pre" else "/2fa/alta", [_cookie(h, "recetas_pre", tok, 300)]) or True
    if f == "/reenviar":
        e = (d.get("email") or "").strip().lower()
        if not bloqueado("m:" + ip, 5):
            fallo("m:" + ip)
            with CERROJO:
                us = leer(); u = us.get(e)
                if u and not u.get("verificado"): u["vtoken"] = secrets.token_hex(32); guardar(us); _correo_verificar(e, u["vtoken"], True)
        return _ir(h, "/login") or True
    if f in ("/2fa", "/2fa/alta"):
        alta = f == "/2fa/alta"; p = _paso(h, "setup" if alta else "pre")
        if not p: return _ir(h, "/login") or True
        e = p["u"]
        if bloqueado("u:" + e): return _ir(h, f + "?b=1") or True
        with CERROJO:
            us = leer(); u = us.get(e)
            if not u: return _ir(h, "/login") or True
            sec = u.get("tmp_totp") if alta else u.get("totp_secret")
            if not sec or not totp_ok(u, sec, d.get("codigo", "")):
                fallo("u:" + e); fallo("ip:" + ip); time.sleep(1); return _ir(h, f + "?e=1") or True
            if alta: u["totp_secret"], u["totp_on"], u["tmp_totp"] = sec, True, None
            guardar(us)
        FALLOS.pop("u:" + e, None)
        destino = ("/cuenta/facial?next=" + urllib.parse.quote(p.get("next", "/"))) if (d.get("pk") == "1" and PK.DISPONIBLE) else p.get("next", "/")
        return _ir(h, destino, [_sesion_cookie(h, e, u, bool(p.get("p"))), BORRAR(h, "recetas_pre")]) or True
    if f in ("/registro", "/olvide"):
        if bloqueado("m:" + ip, 5): return _ir(h, f + "?m=1") or True
        fallo("m:" + ip); e = (d.get("email") or "").strip().lower()
        if f == "/registro" and correo_valido(e) and autorizado(e) and len(d.get("clave", "")) >= MIN_CLAVE:
            with CERROJO:
                us = leer(); u = us.get(e)
                if not u: us[e] = u = {"clave": hash_clave(d["clave"]), "verificado": False, "totp_on": False, "sv": 0, "alta": time.strftime("%Y-%m-%d %H:%M")}
                if not u.get("verificado"): u["vtoken"] = secrets.token_hex(32); guardar(us); _correo_verificar(e, u["vtoken"], False)
        if f == "/olvide" and e:
            with CERROJO:
                us = leer(); u = us.get(e)
                if u:
                    u["rtoken"], u["rexp"] = secrets.token_hex(32), time.time() + 3600; guardar(us)
                    link = f"{URL}?action=reset&token={u['rtoken']}"
                    correo(e, f"Recuperación de Contraseña - {APP}", f"Usa este enlace para cambiar tu contraseña: {link}",
                           f'<p>Has solicitado recuperar tu contraseña.</p><p><a href="{link}">Haz clic aquí para resetearla</a></p><p>Este enlace expira en 1 hora.</p>')
        time.sleep(0.5); return _ir(h, f + "?m=1") or True
    if f == "/restablecer":
        tok = d.get("token", "")
        with CERROJO:
            us = leer(); e = next((k for k, u in us.items() if tok and u.get("rtoken") and hmac.compare_digest(u["rtoken"], tok) and u.get("rexp", 0) > time.time()), None)
            if not e: return _html(h, pagina("Enlace no válido", '<p>El enlace no es válido o ha caducado.</p><div class="v"><a href="/olvide">Pedir otro</a></div>'), 400) or True
            if len(d.get("clave", "")) < MIN_CLAVE: return _html(h, pagina("Contraseña demasiado corta", f'<p>Debe tener al menos {MIN_CLAVE} caracteres. Vuelve a abrir el enlace del correo.</p>'), 400) or True
            u = us[e]; u["clave"] = hash_clave(d["clave"]); u["rtoken"] = u["rexp"] = None; u["sv"] = u.get("sv", 0) + 1; guardar(us)
        FALLOS.pop("u:" + e, None)
        return _ir(h, "/login?m=r") or True
    if f == "/cuenta/cerrar-todo":
        e = sesion(h)
        if not e: return _ir(h, "/login") or True
        with CERROJO:
            us = leer(); us[e]["sv"] = us[e].get("sv", 0) + 1; guardar(us)
        return _ir(h, "/login", [BORRAR(h, "recetas_sesion"), BORRAR(h, "recetas_pre")]) or True
    if f == "/cuenta/clave":
        e = sesion(h)
        if not e: return _ir(h, "/login") or True
        if bloqueado("u:" + e): return _ir(h, "/cuenta?e=1") or True
        with CERROJO:
            us = leer(); u = us[e]
            if not clave_ok(d.get("actual", ""), u["clave"]): fallo("u:" + e); return _ir(h, "/cuenta?e=1") or True
            if len(d.get("nueva", "")) < MIN_CLAVE: return _ir(h, "/cuenta?e=2") or True
            u["clave"] = hash_clave(d["nueva"]); u["sv"] = u.get("sv", 0) + 1; guardar(us)
        return _ir(h, "/cuenta?m=1", [_sesion_cookie(h, e, u, True)]) or True
    return False

def delete(h, ruta):
    """DELETE /passkeys/<id> (eliminar una clave de acceso)."""
    return PK.manejar(sys.modules[__name__], h, "DELETE", ruta.split("?")[0])

def _correo_verificar(e, token, reenvio):
    link = f"{URL}?action=verify&token={token}"
    if reenvio: correo(e, f"Verifica tu cuenta en {APP} (Reenvío)", f"Haz click en este enlace para activar tu cuenta: {link}", f'<p>Has solicitado reenviar el correo de validación.</p><p><a href="{link}">Activar cuenta ahora</a></p>')
    else: correo(e, f"Verifica tu cuenta en {APP}", f"Haz click en este enlace para activar tu cuenta: {link}", f'<p>Bienvenido a {APP}.</p><p>Para activar tu cuenta, haz clic aquí:</p><a href="{link}">{link}</a>')

# ------------------------------------------------------------------ administración desde la terminal
if __name__ == "__main__":
    a = sys.argv[1:]; us = leer()
    if a[:1] == ["listar"]:
        for e, u in us.items(): print(e, "| verificado" if u.get("verificado") else "| SIN verificar", "| 2FA" if u.get("totp_on") else "| sin 2FA", "|", u.get("alta", ""))
    elif a[:1] == ["verificar"] and len(a) == 2 and a[1] in us:
        us[a[1]].update(verificado=True, vtoken=None); guardar(us); print("cuenta verificada a mano")
    elif a[:1] == ["reset2fa"] and len(a) == 2 and a[1] in us:
        us[a[1]].update(totp_on=False, totp_secret=None, tmp_totp=None, sv=us[a[1]].get("sv", 0) + 1); guardar(us); print("2FA reiniciado: en el próximo acceso tendrá que configurarlo de nuevo")
    elif a[:1] == ["borrar"] and len(a) == 2 and a[1] in us: del us[a[1]]; guardar(us); print("usuario borrado")
    elif a[:1] == ["clave"] and len(a) == 2 and a[1] in us:
        import getpass; p = getpass.getpass("Contraseña nueva: ")
        if len(p) >= MIN_CLAVE: us[a[1]]["clave"] = hash_clave(p); us[a[1]]["sv"] = us[a[1]].get("sv", 0) + 1; guardar(us); print("contraseña cambiada")
        else: print("demasiado corta")
    else: print(__doc__.split("Administración (dentro del contenedor):")[1].strip())
