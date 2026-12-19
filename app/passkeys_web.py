#!/usr/bin/env python3
"""Claves de acceso (passkeys / WebAuthn) para las apps de «variante cerrada» (Panel de proyectos y Resumen diario): páginas en Python,
sesión por cookie y doble factor obligatorio. Face ID, huella o PIN del dispositivo sustituyen a usuario, contraseña y código del
autenticador (la verificación de usuario cuenta como los dos factores). Contrato del estándar: docs/usuarios/passkeys.md.

Se apoya en la librería «webauthn» (py_webauthn, que trae «cryptography»); si no está instalada, la función se desactiva sola y las páginas
no muestran nada (el acceso con contraseña + código sigue igual). Módulo idéntico en las dos apps; recibe el módulo de usuarios (U).
Rutas (JSON): GET /passkeys · POST /passkeys/register/options|verify · DELETE /passkeys/<id> · POST /passkeys/login/options|verify
Variables opcionales: WEBAUTHN_RP_ID · WEBAUTHN_ORIGIN (por defecto salen de la URL pública de la app; solo https o localhost)."""
import base64, hashlib, json, os, secrets, sys, threading, time, urllib.parse

try:   # en el NAS el panel instala la librería en una carpeta propia para no mezclarla con el resto
    _v = os.environ.get("PASSKEYS_VENDOR", "/datos/bots/vendor_passkeys")
    if os.path.isdir(_v) and _v not in sys.path: sys.path.insert(0, _v)
    import webauthn
    from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                          verify_authentication_response, verify_registration_response)
    from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
    from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                          ResidentKeyRequirement, UserVerificationRequirement)
    DISPONIBLE = True
except Exception:   # sin la librería, la función queda apagada
    DISPONIBLE = False

_retos = {}
_cerrojo = threading.Lock()


def _rp(U):
    u = urllib.parse.urlparse(U.URL)
    return (os.environ.get("WEBAUTHN_RP_ID") or u.hostname or "localhost",
            os.environ.get("WEBAUTHN_ORIGIN") or f"{u.scheme}://{u.netloc}")


def _guardar_reto(k, challenge):
    ahora = time.time()
    with _cerrojo:
        for x in [x for x, v in _retos.items() if v[1] < ahora]: _retos.pop(x, None)
        _retos[k] = (challenge, ahora + 300)


def _tomar_reto(k):
    with _cerrojo: r = _retos.pop(k, None)
    return r[0] if r and r[1] > time.time() else None


def _json_in(h, maximo=30000):
    n = int(h.headers.get("Content-Length", "0") or 0)
    if not 0 < n < maximo: return {}
    try: return json.loads(h.rfile.read(n).decode("utf-8", "replace"))
    except ValueError: return {}


def _out(h, cod, obj, extra=None): h._resp(cod, json.dumps(obj, ensure_ascii=False), "application/json", extra)


def _no_sesion(h): _out(h, 401, {"error": "No autorizado"})


def manejar(U, h, metodo, ruta):
    """True si la petición era de claves de acceso (ya respondida)."""
    ruta = ruta.split("?")[0]
    if not ruta.startswith("/passkeys") and ruta != "/cuenta/facial": return False
    if ruta == "/cuenta/facial" and metodo == "GET": return _pagina_oferta(U, h)
    if not ruta.startswith("/passkeys"): return False
    if not DISPONIBLE: _out(h, 404, {"error": "Las claves de acceso no están disponibles en este servidor"}); return True
    rp_id, origen = _rp(U)
    ip = U._ip(h)

    # ---- acceso (público): credenciales descubribles, sin escribir nada
    if metodo == "POST" and ruta == "/passkeys/login/options":
        opts = generate_authentication_options(rp_id=rp_id, user_verification=UserVerificationRequirement.REQUIRED)
        cid = secrets.token_hex(16); _guardar_reto("login:" + cid, opts.challenge)
        _out(h, 200, {"options": json.loads(options_to_json(opts)), "challengeId": cid}); return True
    if metodo == "POST" and ruta == "/passkeys/login/verify":
        d = _json_in(h); resp = d.get("response") or {}; cid = resp.get("id")
        if U.bloqueado("pk:" + ip, 20): _out(h, 429, {"error": "Demasiados intentos. Espera unos minutos."}); return True
        ch = _tomar_reto("login:" + str(d.get("challengeId") or ""))
        if not ch or not cid: U.fallo("pk:" + ip); _out(h, 401, {"error": "La operación ha caducado. Inténtalo de nuevo."}); return True
        with U.CERROJO:
            us = U.leer()
            email = next((e for e, u in us.items() if any(p.get("id") == cid for p in u.get("passkeys", []))), None)
            pk = next((p for p in us[email]["passkeys"] if p["id"] == cid), None) if email else None
            if not pk: U.fallo("pk:" + ip); _out(h, 401, {"error": "Clave de acceso no reconocida"}); return True
            try:
                v = verify_authentication_response(credential=resp, expected_challenge=ch, expected_rp_id=rp_id, expected_origin=origen,
                                                   credential_public_key=base64url_to_bytes(pk["publicKey"]),
                                                   credential_current_sign_count=pk.get("counter", 0), require_user_verification=True)
            except Exception: U.fallo("pk:" + ip); _out(h, 401, {"error": "No se pudo verificar la clave de acceso"}); return True
            u = us[email]
            if not u.get("verificado"): _out(h, 403, {"error": "Cuenta no verificada. Revisa tu email."}); return True
            pk["counter"] = v.new_sign_count; pk["lastUsed"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            U.guardar(us)
        # la verificación de usuario cuenta como los dos factores: sesión completa persistente
        _out(h, 200, {"ok": True}, {"Set-Cookie": U._sesion_cookie(h, email, u, True)}); return True

    # ---- gestión (con sesión completa)
    email = U.sesion(h)
    if not email: _no_sesion(h); return True
    uid_hash = hashlib.sha256(("passkeys:" + email).encode()).digest()
    if metodo == "GET" and ruta == "/passkeys":
        u = U.leer().get(email, {})
        _out(h, 200, {"passkeys": [{"id": p["id"], "name": p.get("name"), "createdAt": p.get("createdAt"), "lastUsed": p.get("lastUsed")} for p in u.get("passkeys", [])]}); return True
    if metodo == "POST" and ruta == "/passkeys/register/options":
        u = U.leer().get(email, {})
        opts = generate_registration_options(
            rp_id=rp_id, rp_name=U.APP, user_id=uid_hash, user_name=email, user_display_name=email,
            authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.REQUIRED),
            exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(p["id"])) for p in u.get("passkeys", [])])
        _guardar_reto("reg:" + email, opts.challenge)
        _out(h, 200, json.loads(options_to_json(opts))); return True
    if metodo == "POST" and ruta == "/passkeys/register/verify":
        d = _json_in(h); resp = d.get("response") or {}
        ch = _tomar_reto("reg:" + email)
        if not ch: _out(h, 400, {"error": "La operación ha caducado. Inténtalo de nuevo."}); return True
        try:
            v = verify_registration_response(credential=resp, expected_challenge=ch, expected_rp_id=rp_id, expected_origin=origen, require_user_verification=True)
        except Exception: _out(h, 400, {"error": "No se pudo registrar la clave de acceso"}); return True
        cid = bytes_to_base64url(v.credential_id)
        with U.CERROJO:
            us = U.leer()
            if any(p.get("id") == cid for x in us.values() for p in x.get("passkeys", [])): _out(h, 409, {"error": "Esa clave ya está registrada"}); return True
            nombre = str(d.get("name") or "").replace("<", "").replace(">", "").strip()[:40] or "Mi dispositivo"
            us[email].setdefault("passkeys", []).append({
                "id": cid, "publicKey": bytes_to_base64url(v.credential_public_key), "counter": v.sign_count,
                "transports": (resp.get("response") or {}).get("transports") or [], "deviceType": str(v.credential_device_type.value),
                "backedUp": bool(v.credential_backed_up), "name": nombre, "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S")})
            U.guardar(us)
        _out(h, 200, {"success": True}); return True
    if metodo == "DELETE" and ruta.startswith("/passkeys/"):
        cid = urllib.parse.unquote(ruta[len("/passkeys/"):])
        with U.CERROJO:
            us = U.leer(); ps = us.get(email, {}).get("passkeys", [])
            if not any(p.get("id") == cid for p in ps): _out(h, 404, {"error": "Clave no encontrada"}); return True
            us[email]["passkeys"] = [p for p in ps if p.get("id") != cid]; U.guardar(us)
        _out(h, 200, {"success": True}); return True
    _out(h, 404, {"error": "no encontrado"}); return True


# ------------------------------------------------------------------ interfaz (HTML + JS comunes a las dos apps)
CSS = '''.pk-btn{display:flex;align-items:center;justify-content:center;gap:.5rem;margin-bottom:.8rem}.pk-btn:disabled,.pk-btn.pk-off{opacity:.4;cursor:not-allowed;filter:grayscale(1)}
.pk-status{font-size:.82rem;color:#64748b;min-height:1.1em;margin:-.3rem 0 .8rem}.pk-hide{display:none!important}
.pk-row{display:flex;align-items:center;justify-content:space-between;gap:.8rem;text-align:left;padding:.7rem .8rem;margin:.6rem 0;background:#f6f1e7;border:1px solid #ddd5c4;border-radius:4px;font-size:.9rem}
.pk-row small{color:#64748b}.pk-row input[type=checkbox]{appearance:none;-webkit-appearance:none;flex:0 0 auto;width:46px!important;height:26px;padding:0;margin:0;border-radius:13px;background:#94a3b8;position:relative;cursor:pointer;transition:background .15s}
.pk-row input[type=checkbox]::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:transform .15s}.pk-row input[type=checkbox]:checked{background:#10b981}.pk-row input[type=checkbox]:checked::after{transform:translateX(20px)}
.pk-del{width:auto!important;background:none!important;color:#b91c1c!important;padding:.2rem .5rem!important;font-size:1.1rem}'''

# Ayudantes de navegador (objeto global PK). Sin await entre el toque y navigator.credentials.*: Safari exige un gesto del usuario.
JS = r'''<script>
window.PK=(function(){
 var KEY="passkey_device";
 function sup(){return !!(window.PublicKeyCredential&&navigator.credentials&&window.isSecureContext)}
 function flag(){try{return localStorage.getItem(KEY)}catch(e){return null}}
 function has(){return !!flag()}
 function devId(){var v=flag();return v&&v!=="1"?v:null}
 function mark(si,id){try{si?localStorage.setItem(KEY,id||"1"):localStorage.removeItem(KEY)}catch(e){}}
 function b2b(s){var b=atob(s.replace(/-/g,"+").replace(/_/g,"/").padEnd(Math.ceil(s.length/4)*4,"="));var u=new Uint8Array(b.length);for(var i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u.buffer}
 function bb(buf){var s="";new Uint8Array(buf).forEach(function(x){s+=String.fromCharCode(x)});return btoa(s).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"")}
 function devName(){var ua=navigator.userAgent||"",t=(navigator.maxTouchPoints||0)>1;
  var d=/iPhone/.test(ua)?"iPhone":/iPad/.test(ua)||(/Macintosh/.test(ua)&&t)?"iPad":/Android/.test(ua)?"Android":/Macintosh/.test(ua)?"Mac":/Windows/.test(ua)?"Windows":/Linux/.test(ua)?"Linux":"Dispositivo";
  var n=/Edg\//.test(ua)?"Edge":/OPR\//.test(ua)?"Opera":/Firefox|FxiOS/.test(ua)?"Firefox":/Chrome|CriOS/.test(ua)?"Chrome":/Safari/.test(ua)?"Safari":"";return n?d+" · "+n:d}
 function perr(e,msg){var r=new Error(e&&e.name==="NotAllowedError"?"Operación cancelada o sin tiempo.":e&&e.name==="InvalidStateError"?"Esta clave ya está registrada en este dispositivo.":msg||(e&&e.message)||"No se pudo usar la clave de acceso.");
  r.cancelado=!!e&&e.name==="NotAllowedError";r.yaRegistrada=!!e&&e.name==="InvalidStateError";r.noReconocida=/no reconocida/i.test((msg||(e&&e.message)||""));return r}
 function api(m,p,b){return fetch("/passkeys"+p,{method:m,headers:b?{"Content-Type":"application/json"}:{},body:b?JSON.stringify(b):undefined,credentials:"same-origin"}).then(function(r){return r.json().catch(function(){return {}}).then(function(d){if(!r.ok){var e=new Error(d.error||"Error");e.http=r.status;throw e}return d})})}
 function prepLogin(){return api("POST","/login/options")}
 function prepReg(){return api("POST","/register/options")}
 function login(prep){return Promise.resolve(prep||prepLogin()).then(function(p){
   return navigator.credentials.get({publicKey:{challenge:b2b(p.options.challenge),rpId:p.options.rpId,timeout:p.options.timeout,userVerification:"required"}}).then(function(c){
    if(!c)throw new Error("Operación cancelada.");
    var resp={id:c.id,rawId:bb(c.rawId),type:c.type,clientExtensionResults:c.getClientExtensionResults?c.getClientExtensionResults():{},response:{clientDataJSON:bb(c.response.clientDataJSON),authenticatorData:bb(c.response.authenticatorData),signature:bb(c.response.signature),userHandle:c.response.userHandle?bb(c.response.userHandle):undefined}};
    return api("POST","/login/verify",{challengeId:p.challengeId,response:resp}).then(function(r){mark(true,c.id);return r})})
  }).catch(function(e){var r=perr(e,e&&e.http?e.message:null);if(r.noReconocida)mark(false);throw r})}
 function register(name,prep){return Promise.resolve(prep||prepReg()).then(function(o){
   return navigator.credentials.create({publicKey:{challenge:b2b(o.challenge),rp:o.rp,user:{id:b2b(o.user.id),name:o.user.name,displayName:o.user.displayName||o.user.name},pubKeyCredParams:o.pubKeyCredParams,timeout:o.timeout,attestation:"none",
    excludeCredentials:(o.excludeCredentials||[]).map(function(c){return{id:b2b(c.id),type:"public-key",transports:c.transports}}),authenticatorSelection:o.authenticatorSelection}}).then(function(c){
    if(!c)throw new Error("Operación cancelada.");
    var resp={id:c.id,rawId:bb(c.rawId),type:c.type,clientExtensionResults:c.getClientExtensionResults?c.getClientExtensionResults():{},response:{clientDataJSON:bb(c.response.clientDataJSON),attestationObject:bb(c.response.attestationObject),transports:c.response.getTransports?c.response.getTransports():[]}};
    return api("POST","/register/verify",{name:name,response:resp}).then(function(){mark(true,c.id);return true})})
  }).catch(function(e){var r=perr(e,e&&e.http?e.message:null);if(r.yaRegistrada){mark(true);return true}throw r})}
 return{sup:sup,has:has,devId:devId,mark:mark,devName:devName,prepLogin:prepLogin,prepReg:prepReg,login:login,register:register,api:api,perr:perr}
})();
</script>'''

# Botón + estado en la pantalla de acceso (antes del formulario) y su guion
LOGIN_BLOQUE = '<div id="pk-box" class="pk-hide"><button type="button" class="pk-btn" id="pk-btn">Entrar con Face ID / huella</button><p class="pk-status" id="pk-status"></p></div>'
LOGIN_JS = r'''<script>(function(){var b=document.getElementById("pk-btn"),box=document.getElementById("pk-box"),st=document.getElementById("pk-status");
 if(!window.PK||!PK.sup()||!%(ON)s)return;box.classList.remove("pk-hide");var next=%(NEXT)s;function est(t){st.textContent=t||""}var prep=null;
 function preparar(){return PK.prepLogin().then(function(p){p.t=Date.now();prep=p}).catch(function(){prep=null})}
 function entrar(){if(!prep||Date.now()-prep.t>240000){est("Preparando Face ID… vuelve a pulsar.");preparar().then(function(){est("")});return}
  var p=prep;prep=null;b.disabled=true;est("");PK.login(p).then(function(){location.href=next}).catch(function(e){b.disabled=false;
   if(e.noReconocida){b.classList.add("pk-off");b.disabled=true;est("La clave de Face ID de este dispositivo ya no es válida. Entra con contraseña y vuelve a activarla.")}
   else if(e.cancelado)est("Face ID no se completó. Pulsa el botón para repetirlo.");else est("No se pudo usar Face ID: "+e.message);preparar()})}
 if(!PK.has()){b.classList.add("pk-off");b.disabled=true;est("Face ID no está activado en este dispositivo: entra con contraseña y código y actívalo.");return}
 b.onclick=entrar;preparar().then(function(){if(prep)entrar()})})();</script>'''

# Interruptor en las pantallas del código del autenticador (2FA y alta del 2FA)
INTERRUPTOR_2FA = '<label class="pk-row pk-hide" id="pk-next-row"><span>Entrar con Face ID / huella la próxima vez</span><input type="checkbox" name="pk" value="1" id="pk-next" checked></label>'
INTERRUPTOR_2FA_JS = '<script>(function(){if(window.PK&&PK.sup()&&!PK.has()){var r=document.getElementById("pk-next-row");if(r)r.classList.remove("pk-hide")}else{var c=document.getElementById("pk-next");if(c)c.disabled=true}})();</script>'


def login_html(U, nxt): return JS + LOGIN_BLOQUE


def login_js(nxt, activo=True): return LOGIN_JS % {"ON": "true" if (activo and DISPONIBLE) else "false", "NEXT": json.dumps(nxt)}


def _pagina_oferta(U, h):
    """Tras verificar el código con «la próxima vez» marcado: se intenta crear la clave y, si el navegador exige un toque, aparece el botón."""
    if not U.sesion(h): U._ir(h, "/login"); return True
    nxt = U._nxt(urllib.parse.parse_qs(h.path.partition("?")[2]).get("next", ["/"])[0])
    cuerpo = (JS + '<p>Pulsa el botón y confirma con Face ID: la próxima vez entrarás directamente, sin usuario, contraseña ni código.</p>'
              '<button type="button" id="pk-on" disabled>Activar Face ID / huella</button><p class="e" id="pk-err"></p>'
              '<div class="v"><a href="' + __import__("html").escape(nxt) + '">Ahora no</a></div>'
              '<script>(function(){var next=' + json.dumps(nxt) + ',b=document.getElementById("pk-on"),e=document.getElementById("pk-err");'
              'if(!window.PK||!PK.sup()||PK.has()){location.replace(next);return}var prep=null;'
              'function preparar(){return PK.prepReg().then(function(o){prep=o;b.disabled=false}).catch(function(x){e.textContent=x.message})}'
              'function activar(){var p=prep;if(!p)return;prep=null;b.disabled=true;e.textContent="";PK.register(PK.devName(),p).then(function(){location.replace(next)}).catch(function(x){if(!x.cancelado)e.textContent=x.message;preparar()})}'
              'b.onclick=activar;preparar()})();</script>')
    U._html(h, U.pagina("Activar Face ID / huella", cuerpo)); return True


def cuenta_html():
    """Sección de «Mi cuenta»: interruptor de ESTE dispositivo + otros dispositivos."""
    if not DISPONIBLE: return ""
    return JS + r'''<div id="pk-cuenta" class="pk-hide"><p style="margin-top:1.2rem"><b>Face ID / huella (claves de acceso)</b></p>
<p>Al iniciar sesión, Face ID, la huella o el PIN del dispositivo sustituyen a la contraseña y al código del autenticador.</p>
<label class="pk-row"><span><b>Face ID / huella en este dispositivo</b><br><small id="pk-est">…</small></span><input type="checkbox" id="pk-this"></label>
<div id="pk-otros"></div><p class="e" id="pk-cerr"></p><p class="o" id="pk-cok"></p></div>
<script>(function(){if(!window.PK||!PK.sup())return;var box=document.getElementById("pk-cuenta");box.classList.remove("pk-hide");
 var sw=document.getElementById("pk-this"),est=document.getElementById("pk-est"),otros=document.getElementById("pk-otros"),er=document.getElementById("pk-cerr"),ok=document.getElementById("pk-cok");
 function esc(s){return String(s).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]})}
 function f(d){return d?new Date(d).toLocaleDateString("es-ES"):""}
 function cargar(){PK.api("GET","").then(function(r){var l=r.passkeys||[],base=PK.devName(),id=PK.devId();
   var mia=id?l.filter(function(p){return p.id===id})[0]:PK.has()?l.filter(function(p){return p.name===base||(p.name||"").indexOf(base+" (")===0})[0]:null;
   sw.checked=!!mia;est.textContent=mia?"Activado":"Desactivado";sw.onchange=function(){alternar(l,mia,base)};
   var o=l.filter(function(p){return !mia||p.id!==mia.id});
   otros.innerHTML=o.length?'<p><b>Otros dispositivos</b></p>'+o.map(function(p){return'<div class="pk-row"><span>'+esc(p.name)+'<br><small>Creada el '+f(p.createdAt)+(p.lastUsed?' · usada el '+f(p.lastUsed):'')+'</small></span><button type="button" class="pk-del" data-id="'+esc(p.id)+'" aria-label="Eliminar clave">Eliminar</button></div>'}).join(""):"";
   Array.prototype.forEach.call(otros.querySelectorAll(".pk-del"),function(b){b.onclick=function(){if(confirm("¿Eliminar la clave de acceso? Con ella ya no podrás entrar con Face ID o huella.")){PK.api("DELETE","/"+encodeURIComponent(b.dataset.id)).then(cargar).catch(function(e){er.textContent=e.message})}}})
  }).catch(function(e){er.textContent=e.message})}
 function alternar(l,mia,base){sw.disabled=true;er.textContent="";ok.textContent="";var p;
  if(mia){p=PK.api("DELETE","/"+encodeURIComponent(mia.id)).then(function(){PK.mark(false);ok.textContent="Face ID / huella desactivado en este dispositivo."})}
  else{var n=l.filter(function(x){return x.name===base||(x.name||"").indexOf(base+" (")===0}).length;p=PK.register(n?base+" ("+(n+1)+")":base).then(function(){ok.textContent="Listo: este dispositivo ya entra con Face ID o huella."})}
  p.catch(function(e){er.textContent=e.message}).then(function(){sw.disabled=false;cargar()})}
 cargar()})();</script>'''
