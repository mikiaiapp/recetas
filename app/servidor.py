#!/usr/bin/env python3
"""Servidor de «Recetas»: recetario compartido con usuarios (2FA obligatorio, claves de acceso, registro solo por invitación; ver usuarios.py).
Solo biblioteca estándar de Python (más «webauthn» para las claves de acceso). Si faltan APP_URL o JWT_SECRET (o, con registro cerrado, ALLOWED_EMAILS) no arranca."""
import json, os, re, sys, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usuarios as U, almacen as A, importar as I, cookidoo as CK, publica as PUB
try: import libro as LIB
except Exception: LIB = None            # sin reportlab/pillow no hay PDF

AQUI = os.path.dirname(os.path.abspath(__file__))
LIBROS = {}                                                                              # trabajos de libro en curso o terminados: id -> estado
DIR_LIBROS = os.path.join(os.environ.get("DATA_DIR", "/data"), "libros")
def _imagen_bytes(rid):
    b, _ = A.leer_imagen(rid); return b
def _libro_hilo(job, email, titulo, ids):
    try:
        rs = [r for r in (A.obtener(int(i), email) for i in ids) if r]
        if not rs: raise ValueError("no hay recetas")
        ims = {r["id"]: _imagen_bytes(r["id"]) for r in rs}
        os.makedirs(DIR_LIBROS, exist_ok=True)
        datos = LIB.libro(titulo, rs, ims, "%d receta%s" % (len(rs), "" if len(rs) == 1 else "s"))
        ruta = os.path.join(DIR_LIBROS, job + ".pdf"); open(ruta, "wb").write(datos)
        LIBROS[job].update(estado="listo", archivo=ruta, n=len(rs))
    except Exception as x:
        print("[recetas] libro:", type(x).__name__, str(x)[:120], flush=True); LIBROS[job].update(estado="error", error=str(x)[:160] or type(x).__name__)

def leer(n): return open(os.path.join(AQUI, n), "rb").read()
MANIFIESTO = {"name": "Recetas", "short_name": "Recetas", "description": "Recetario personal con las recetas que guardas de redes sociales y de la web", "lang": "es", "start_url": "/", "scope": "/",
              "share_target": {"action": "/", "method": "GET", "params": {"title": "t", "text": "guardar", "url": "u"}},
              "display": "standalone", "background_color": "#f6f1e7", "theme_color": "#f6f1e7",
              "icons": [{"src": "/icon-192.png?v=2", "sizes": "192x192", "type": "image/png"}, {"src": "/icon.png?v=2", "sizes": "512x512", "type": "image/png"}, {"src": "/icon.png?v=2", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}

def _campo(d, *claves):
    """Valor de texto de la primera clave (sin distinguir mayúsculas) que lo tenga; las listas se unen por líneas; los diccionarios cuentan como vacíos."""
    for k in claves:
        for kk in d:
            if str(kk).lower() == k:
                v = d[kk]
                v = "\n".join(str(x) for x in v if x) if isinstance(v, list) else ("" if isinstance(v, dict) else v)
                v = str(v or "").strip()
                if v: return v
    return ""

class H(BaseHTTPRequestHandler):
    server_version = "Recetas"
    def log_message(self, fmt, *a): pass

    def _resp(self, cod, cuerpo, tipo="application/json", extra=None):
        b = cuerpo if isinstance(cuerpo, bytes) else cuerpo.encode("utf-8")
        self.send_response(cod); self.send_header("Content-Type", tipo); self.send_header("Content-Length", str(len(b)))
        if not any(k.lower() == "cache-control" for k in (extra or {})): self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("X-Frame-Options", "DENY"); self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        if getattr(self, "_renovar", None): self.send_header("Set-Cookie", self._renovar)
        self.end_headers(); self.wfile.write(b)
    def _json(self, obj, cod=200): return self._resp(cod, json.dumps(obj, ensure_ascii=False))
    def _err(self, msg, cod=400): return self._json({"ok": False, "error": msg}, cod)

    def _usuario(self, permitir_token=False):
        e = None
        if permitir_token:
            a = self.headers.get("Authorization", "")
            if a.startswith("Bearer "): e = A.token_usuario(a[7:].strip())
        e = e or U.sesion(self)
        if e: A.espacio(e, U.invitador(e))      # primer acceso: espacio propio vacío, o el de quien le invitó; en ambos casos con su recetario
        return e
    def _auth(self, permitir_token=False):
        self._renovar = None; e = self._usuario(permitir_token)
        if e: return e
        if self.command == "GET" and not self.path.startswith("/api"): self._resp(302, "", "text/plain", {"Location": "/login?next=" + urllib.parse.quote(self.path, safe="") if self.path.startswith("/?") else "/login"})
        else: self._err("sesión no iniciada", 401)
        return None
    def _cuerpo(self, maximo=200_000):
        n = int(self.headers.get("Content-Length", "0") or 0)
        if not 0 < n < maximo: raise ValueError("cuerpo no válido (vacío o demasiado grande)")
        crudo = self.rfile.read(n)
        try: d = json.loads(crudo)
        except Exception:
            d = {k: v[0] for k, v in urllib.parse.parse_qs(crudo.decode("utf-8", "replace")).items()}      # el atajo puede enviar un formulario en vez de JSON
            if not d: raise ValueError("cuerpo no válido (ni JSON ni formulario)")
        if not isinstance(d, dict): raise ValueError("cuerpo no válido")
        return d

    def do_GET(self):
        self._renovar = None; ruta = self.path.split("?")[0]; q = {k: v[0] for k, v in urllib.parse.parse_qs(self.path.partition("?")[2]).items()}
        if ruta == "/healthz": return self._resp(200, '{"ok":true}')
        if ruta in ("/icon.png", "/icon-192.png", "/favicon.png", "/apple-touch-icon.png"): return self._resp(200, leer(ruta[1:]), "image/png", {"Cache-Control": "public, max-age=86400"})
        if ruta == "/recetas-chrome.zip":       # extensión de Chrome «Guardar en Recetas» (se carga descomprimida); lleva la dirección de esta app
            import io, zipfile
            b = io.BytesIO(); base = (U.URL or ("https://" + (self.headers.get("Host") or "localhost"))).rstrip("/")
            with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
                for n in ("manifest.json", "background.js", "icon16.png", "icon32.png", "icon48.png", "icon128.png"):
                    d = leer(os.path.join("extension", n))
                    z.writestr("recetas-chrome/" + n, d.replace(b"__RECETAS_URL__", base.encode()) if n == "background.js" else d)
            return self._resp(200, b.getvalue(), "application/zip", {"Content-Disposition": 'attachment; filename="recetas-chrome.zip"'})
        if ruta == "/cookidoo.png": return self._resp(200, leer("cookidoo.png"), "image/png", {"Cache-Control": "public, max-age=86400"})
        if ruta == "/favicon.ico": return self._resp(200, leer("favicon.ico"), "image/x-icon", {"Cache-Control": "public, max-age=86400"})
        if ruta == "/manifest.webmanifest": return self._resp(200, json.dumps(MANIFIESTO), "application/manifest+json")
        if ruta == "/ptr.js": return self._resp(200, leer("pull_to_refresh.js"), "application/javascript; charset=utf-8", {"Cache-Control": "public, max-age=3600"})
        if ruta.startswith("/r/"):                       # receta compartida: pública, solo lectura y sin sesión
            p = ruta.split("/")[2:]; r = A.receta_publica(p[0] if p else "")
            if not r: return self._resp(404, "Esta receta ya no se comparte.", "text/plain; charset=utf-8", {"X-Robots-Tag": "noindex"})
            if len(p) > 1 and p[1] == "pdf":
                if not LIB: return self._resp(503, "PDF no disponible", "text/plain")
                return self._resp(200, LIB.pdf_receta(r, _imagen_bytes(r["id"])), "application/pdf", {"X-Robots-Tag": "noindex", "Content-Disposition": 'inline; filename="receta.pdf"'})
            if len(p) > 1 and p[1] == "foto":
                b, ct = A.leer_imagen(r["id"]); return self._resp(200, b, ct, {"Cache-Control": "public, max-age=3600", "X-Robots-Tag": "noindex"}) if b else self._resp(404, "sin foto", "text/plain")
            return self._resp(200, PUB.pagina(r, p[0]), "text/html; charset=utf-8", {"X-Robots-Tag": "noindex", "Cache-Control": "no-store"})
        if U.get(self, ruta, self.path.partition("?")[2]): return
        e = self._auth(permitir_token=(ruta == "/api/recetarios/nombres"))
        if not e: return
        try:
            if ruta == "/api/recetarios/nombres":
                if q.get("en"): h, l = A.subrutas(e, q["en"]); return self._json({"ok": True, "hay_hijos": "si" if h else "no", "lista": l})
                return self._json({"ok": True, "lista": A.nombres_recetarios(e), "principales": A.nombres_principales(e)})
            if ruta in ("/", "/index.html"):
                return self._resp(200, leer("index.html").replace(b"<!--USUARIO-->", ("<script>window.APP_USER=" + json.dumps({"email": e, "invitar": True}).replace("</", "<\\/") + "</script>").encode(), 1), "text/html; charset=utf-8")
            if ruta == "/api/recetarios": return self._json({"ok": True, "recetarios": A.recetarios(e), "propio": A.recetario_propio(e), "total_recetas": A.total_recetas(e)})
            filtros = dict(tipo=q.get("tipo", ""), plato=q.get("plato", ""), sin_horno=q.get("sin_horno") == "1", categoria=q.get("categoria", ""))
            if ruta == "/api/recetas":
                lim = max(1, min(int(q.get("limite") or 300), 300))
                lista = A.listar(e, q.get("q", ""), q.get("recetario") or None, estado=q.get("estado", ""), limite=lim, desde=int(q.get("desde") or 0), **filtros)
                res = A.resumen_cocina([x["id"] for x in lista], e)
                for x in lista: x["estrellas"], x["veces"] = res.get(x["id"], [0, 0])
                return self._json({"ok": True, "total": A.contar(e, q.get("q", ""), q.get("recetario") or None, estado=q.get("estado", ""), **filtros), "recetas": lista})
            if ruta == "/api/aleatoria":
                r = A.aleatoria(e, recetario=q.get("recetario") or None, **filtros); return self._json({"ok": True, "receta": A.obtener(r["id"], e) if r else None})
            if ruta.startswith("/api/receta/") and not ruta.endswith("/pdf"):
                rid = int(ruta.rsplit("/", 1)[1]); r = A.obtener(rid, e)
                if r and not r.get("embed") and r.get("url"): I.resolver_embed(rid); r = A.obtener(rid, e)
                if r and r.get("embed") == "-": r["embed"] = ""
                return self._json({"ok": True, "receta": r, "ia": bool(I.CLAVE_IA), "valoracion": A.valoracion(rid, e), "hechas": A.hechas(rid, e), "traducible": bool(not r.get("adaptada") and I.necesita_adaptar(r.get("titulo"), r.get("ingredientes"), r.get("pasos"))[0]), "cookidoo": bool(A.cuenta_cookidoo(e) and A.en_thermomix(rid)), "cookidoo_foto": bool((A.cuenta_cookidoo(e) or {}).get("foto_auto"))}) if r else self._err("no existe", 404)
            if ruta.startswith("/himg/"):
                b, ct = A.leer_foto_hecha(ruta.rsplit("/", 1)[1], e); return self._resp(200, b, ct, {"Cache-Control": "private, max-age=3600"}) if b else self._resp(404, "no encontrado", "text/plain")
            if ruta.startswith("/dimg/"):
                b, ct = A.leer_foto_descubrir(ruta.rsplit("/", 1)[1]); return self._resp(200, b, ct, {"Cache-Control": "private, max-age=86400"}) if b else self._resp(404, "no encontrado", "text/plain")
            if ruta.startswith("/img/"):
                rid = int(ruta.rsplit("/", 1)[1])
                if not A.obtener(rid, e): return self._resp(404, "no encontrado", "text/plain")
                b, ct = A.leer_imagen(rid)
                return self._resp(200, b, ct, {"Cache-Control": "private, max-age=86400"}) if b else self._resp(404, "no encontrado", "text/plain")
            if ruta == "/api/estado": return self._json({"ok": True, "atajo_desactualizado": A.atajo_desactualizado(e), "ia": bool(I.CLAVE_IA), "modelo": I.MODELO if I.CLAVE_IA else "", "datos": _datos_info(), "propuestas_sin_portada": len(A.propuestas_sin_foto(1000))})
            if ruta == "/api/fuentes": return self._json({"ok": True, "fuentes": A.fuentes(e)})
            if ruta == "/api/descubrir/estado": return self._json({"ok": True, **I.estado_actualizacion(e)})
            if ruta == "/api/descubrir": return self._json({"ok": True, "recetas": A.descubrir(e, q=q.get("q", ""), **filtros)})
            if ruta == "/api/atajo": return self._json({"ok": True, "tokens": A.tokens(e), "url": U.URL})
            if ruta.startswith("/api/receta/") and ruta.endswith("/pdf"):
                r = A.obtener(int(ruta.split("/")[3]), e)
                if not r: return self._err("no existe", 404)
                if not LIB: return self._err("el PDF no está disponible en el servidor", 503)
                return self._resp(200, LIB.pdf_receta(r, _imagen_bytes(r["id"])), "application/pdf", {"Content-Disposition": 'inline; filename="receta.pdf"'})
            if ruta.startswith("/api/libro/"):
                p = ruta.split("/")[3:]; j = LIBROS.get(p[0] if p else "")
                if not j or j["usuario"] != e: return self._err("no existe", 404)
                if len(p) > 1 and p[1] == "pdf":
                    if j.get("estado") != "listo": return self._err("el libro aún no está listo", 409)
                    return self._resp(200, open(j["archivo"], "rb").read(), "application/pdf", {"Content-Disposition": 'inline; filename="libro.pdf"'})
                return self._json({"ok": True, "estado": j["estado"], "error": j.get("error", ""), "n": j.get("n", 0)})
            if ruta == "/api/duplicados": return self._json({"ok": True, "grupos": A.duplicados(e)})
            if ruta == "/api/youtube":
                k = CK.descifrar(A.youtube_clave(e)) if A.youtube_clave(e) else ""
                return self._json({"ok": True, "usuario": bool(k), "fin": ("AIza…" + k[-4:]) if k else "", "servidor": bool(os.environ.get("YOUTUBE_API_KEY"))})
            if ruta == "/api/cookidoo":
                cu = A.cuenta_cookidoo(e)
                return self._json({"ok": True, "disponible": CK.disponible(), "cuenta": ({"email": cu["email"], "pais": CK._pais(cu), "idioma": CK._idioma(cu), "foto": bool(cu["foto_auto"])} if cu else None),
                                   "recetarios": [{"id": x["id"], "nombre": x["nombre"], "ruta": x["ruta"], "nivel": x["nivel"], "thermomix": bool(x.get("thermomix"))} for x in A.recetarios(e) if x["generico"]]})
            if ruta == "/api/usuarios":
                m = A.miembros(e); us = U.leer(); inv = U.invitados()
                return self._json({"ok": True, "puede_invitar": A.es_dueno(e), "usuarios": m, "invitados": sorted(k for k, v in inv.items() if v.get("por") in m and k not in us)})
        except (ValueError, IndexError) as x: return self._err(str(x)[:200])
        self._resp(404, "no encontrado", "text/plain; charset=utf-8")

    def do_DELETE(self):
        self._renovar = None
        if U.delete(self, self.path): return
        e = self._auth()
        if not e: return
        ruta = self.path.split("?")[0]
        try:
            if ruta.startswith("/api/recetarios/"): n = A.borrar_recetario(int(ruta.rsplit("/", 1)[1]), e); return self._json({"ok": True, "recetas": n})
            if ruta.startswith("/api/fuentes/"): A.fuente_baja(e, int(ruta.rsplit("/", 1)[1])); return self._json({"ok": True})
            if ruta == "/api/youtube": A.youtube_clave_borrar(e); return self._json({"ok": True})
            if ruta == "/api/cookidoo": A.cuenta_cookidoo_borrar(e); return self._json({"ok": True})
            if ruta.startswith("/api/receta/") and ruta.endswith("/compartir"): A.dejar_compartir(int(ruta.split("/")[3]), e); return self._json({"ok": True})
            if ruta.startswith("/api/hecha/"): A.hecha_borrar(int(ruta.rsplit("/", 1)[1]), e); return self._json({"ok": True})
            if ruta.startswith("/api/atajo/"): A.token_borrar(e, ruta.rsplit("/", 1)[1]); return self._json({"ok": True})
            if ruta.startswith("/api/receta/"):
                rid = int(ruta.rsplit("/", 1)[1]); r = A.obtener(rid, e)
                if not r: return self._err("no existe", 404)
                if not (A.es_dueno(e) or r["creada_por"] == e): return self._err("solo quien la creó o el dueño del espacio puede borrarla del todo; puedes quitarla de tus recetarios", 403)
                A.borrar(rid, e); return self._json({"ok": True})
        except (ValueError, IndexError) as x: return self._err(str(x)[:200])
        self._err("no encontrado", 404)

    def do_PUT(self):
        e = self._auth()
        if not e: return
        try:
            if self.path.startswith("/api/recetarios/"):
                A.renombrar_recetario(int(self.path.split("?")[0].rsplit("/", 1)[1]), self._cuerpo().get("nombre"), e); return self._json({"ok": True})
            if self.path.startswith("/api/receta/"):
                r = A.editar(int(self.path.split("?")[0].rsplit("/", 1)[1]), self._cuerpo(), e); return self._json({"ok": True, "receta": r}) if r else self._err("no existe", 404)
        except (ValueError, IndexError) as x: return self._err(str(x)[:200])
        self._err("no encontrado", 404)

    def do_POST(self):
        self._renovar = None
        if U.post(self, self.path): return
        ruta = self.path.split("?")[0]
        e = self._auth(permitir_token=(ruta in ("/api/importar", "/api/ping", "/api/recetarios/nombres")))
        if not e: return
        try:
            if ruta.startswith("/api/receta/") and ruta.endswith("/nutricion"):
                rid = int(ruta.split("/")[3]); n = I.calcular_nutricion(rid, e)
                return self._json({"ok": True, "nutricion": n}) if n else self._err("No he podido estimar los valores (hace falta la IA y una lista de ingredientes).")
            if ruta == "/api/ia/probar":
                ok, det = I.probar_ia(); return self._json({"ok": True, "funciona": ok, "detalle": det})
            if ruta == "/api/ping": return self._json({"ok": True, "usuario": e})
            if ruta == "/api/recetarios/nombres":
                h, l = A.subrutas(e, str(self._cuerpo().get("en") or "")); return self._json({"ok": True, "hay_hijos": "si" if h else "no", "lista": l})
            if ruta == "/api/importar":
                d = self._cuerpo(); url, texto = _campo(d, "url", "enlace", "link", "entrada", "input"), _campo(d, "texto", "text", "contenido")
                if not url:
                    m = re.search(r"https?://\S+", texto); url = m.group(0) if m else ""
                url = url.split()[0] if url else ""
                if not url and not texto: raise ValueError("el atajo no ha enviado ni enlace ni texto (campos recibidos: %s). Revisa en el atajo el cuerpo de la solicitud: «texto» debe ser la variable «Texto» (la entrada compartida)." % (", ".join(sorted(map(str, d)))[:80] or "ninguno"))
                A.token_version(self.headers.get("Authorization", "")[7:].strip(), d.get("v"))
                clip = str(d.get("portapapeles") or "").strip()[:12000]
                if clip and re.search(r"facebook\.com|fb\.watch", url or "", re.I) and clip not in texto: texto = (texto + "\n" + clip).strip()        # Facebook no se deja leer desde el servidor: el texto que copió el usuario hace de descripción
                r, nueva, msg = I.importar(url, texto, e, d.get("recetario") or "")
                return self._json({"ok": True, "nueva": nueva, "mensaje": msg, "estado": r["estado"], "titulo": r["titulo"], "id": r["id"], "abrir": (U.URL or "") + "/?receta=%s" % r["id"]})
            if ruta == "/api/migrar":
                it = self._cuerpo(maximo=3_000_000).get("recetas")
                if not isinstance(it, list) or not 0 < len(it) <= 100: return self._err("envía entre 1 y 100 recetas por llamada")
                return self._json({"ok": True, **A.migrar(it, e)})
            if ruta == "/api/receta": r, nueva = A.crear(self._cuerpo(), e); return self._json({"ok": True, "receta": r, "nueva": nueva})
            if ruta.startswith("/api/receta/") and ruta.endswith("/recetarios"):
                rid = int(ruta.split("/")[3]); A.fijar_recetarios(rid, self._cuerpo().get("recetarios", []), e); return self._json({"ok": True, "receta": A.obtener(rid, e)})
            if ruta == "/api/importar-foto":
                import base64
                b = self._cuerpo(maximo=16_000_000); imgs = []
                for x in (b.get("imagenes") or [])[:4]:
                    try: d = base64.b64decode(str(x).split(",", 1)[-1], validate=False)
                    except Exception: continue
                    if 1000 < len(d) <= 4_500_000: imgs.append(d)
                r, msg = I.importar_fotos(imgs, e); return self._json({"ok": True, "id": r["id"], "titulo": r["titulo"], "estado": r["estado"], "mensaje": msg})
            if ruta == "/api/duplicados/fusionar":
                b = self._cuerpo(maximo=2000); A.fusionar_duplicada(b.get("conservar"), b.get("eliminar"), e); return self._json({"ok": True})
            if ruta.startswith("/api/recetarios/") and ruta.endswith("/mover"):
                A.mover_recetario(int(ruta.split("/")[3]), self._cuerpo(maximo=2000).get("padre"), e); return self._json({"ok": True})
            if ruta == "/api/libro":
                if not LIB: return self._err("el PDF no está disponible en el servidor", 503)
                b = self._cuerpo(maximo=400_000); ids = [int(i) for i in (b.get("ids") or [])][:300]
                if not ids: return self._err("elige alguna receta")
                for k in [k for k, v in LIBROS.items() if time.time() - v.get("t", 0) > 6 * 3600]:           # se borran los libros de hace más de 6 horas
                    try: os.remove(LIBROS[k].get("archivo") or "")
                    except OSError: pass
                    LIBROS.pop(k, None)
                import secrets
                job = secrets.token_urlsafe(10); LIBROS[job] = {"usuario": e, "estado": "generando", "t": time.time()}
                import threading; threading.Thread(target=_libro_hilo, args=(job, e, str(b.get("titulo") or "Mis recetas")[:80], ids), daemon=True).start()
                return self._json({"ok": True, "id": job})
            if ruta.startswith("/api/receta/") and ruta.endswith("/analizar-video"):
                return self._json({"ok": True, "receta": I.analizar_video(int(ruta.split("/")[3]), e)})
            if ruta.startswith("/api/receta/") and ruta.endswith("/guardar-propuesta"):
                return self._json({"ok": True, "receta": I.guardar_propuesta(int(ruta.split("/")[3]), e)})
            if ruta.startswith("/api/receta/") and ruta.endswith("/descartar-propuesta"):
                return self._json({"ok": True, "receta": I.descartar_propuesta(int(ruta.split("/")[3]), e)})
            if ruta.startswith("/api/receta/") and ruta.endswith("/restaurar-previa"):
                return self._json({"ok": True, "receta": I.restaurar_previa(int(ruta.split("/")[3]), e)})
            if ruta.startswith("/api/receta/") and ruta.endswith("/transcribir"):
                I.transcribir_video(int(ruta.split("/")[3]), e); return self._json({"ok": True})
            if ruta.startswith("/api/receta/") and ruta.endswith("/valorar"):
                return self._json({"ok": True, "estrellas": A.valorar(int(ruta.split("/")[3]), e, self._cuerpo(maximo=2000).get("estrellas"))})
            if ruta.startswith("/api/receta/") and ruta.endswith("/hecha"):
                import base64
                b = self._cuerpo(maximo=8_000_000); foto = None
                if b.get("foto"):
                    try: foto = base64.b64decode(str(b["foto"]).split(",", 1)[-1])
                    except Exception: foto = None
                hid = A.hecha_nueva(int(ruta.split("/")[3]), e, b.get("fecha"), b.get("comentario"), foto); return self._json({"ok": True, "id": hid})
            if ruta.startswith("/api/receta/") and ruta.endswith("/traducir"):
                rid = int(ruta.split("/")[3])
                if not A.obtener(rid, e): return self._err("no existe", 404)
                if not I.CLAVE_IA: return self._err("la IA no está activada en el servidor")
                if not I.traducir_receta(rid, True): return self._err("La IA no ha podido traducirla ahora; inténtalo de nuevo en un momento")
                return self._json({"ok": True})
            if ruta.startswith("/api/receta/") and ruta.endswith("/compartir"):
                tok = A.compartir_receta(int(ruta.split("/")[3]), e); return self._json({"ok": True, "url": (U.URL or "") + "/r/" + tok})
            if ruta.startswith("/api/receta/") and ruta.endswith("/cookidoo"):
                rid = int(ruta.split("/")[3]); r = A.obtener(rid, e); cu = A.cuenta_cookidoo(e)
                if not r: return self._err("no existe", 404)
                if not cu: return self._err("configura tu cuenta de Cookidoo en Ajustes", 403)
                if not A.en_thermomix(rid): return self._err("esta receta no está en un recetario de Thermomix", 403)
                ruta_foto = None
                if cu.get("foto_auto"):
                    b, ct = A.leer_imagen(rid)
                    if b:
                        import tempfile
                        os.makedirs("/tmp/cookidoo-home", exist_ok=True)
                        with tempfile.NamedTemporaryFile(dir="/tmp/cookidoo-home", suffix=".img", delete=False) as f: f.write(b); ruta_foto = f.name
                try: txt = CK.enviar(r, {**cu, "clave": CK.descifrar(cu["clave"])}, ruta_foto)
                except RuntimeError as x: return self._err("Cookidoo: " + str(x)[:700], 502)
                finally:
                    if ruta_foto:
                        try: os.remove(ruta_foto)
                        except OSError: pass
                A.con().execute("UPDATE recetas SET cookidoo=? WHERE id=?", (time.strftime("%Y-%m-%d %H:%M"), rid)); return self._json({"ok": True, "mensaje": "Enviada a Cookidoo: búscala en «Mis recetas» (recetas creadas).", "detalle": txt})
            if ruta == "/api/youtube":
                b = self._cuerpo(maximo=100_000); k = I.clave_youtube_de(b.get("clave") or b.get("texto"))
                if not k:
                    t = str(b.get("clave") or b.get("texto") or "")
                    if "client_secret" in t or "private_key" in t or '"installed"' in t or '"web"' in t: raise ValueError("Ese fichero es una credencial OAuth (la que usa el karaoke para tu lista de YouTube), no una clave de API. Crea una «Clave de API» en el mismo proyecto de Google Cloud (APIs y servicios → Credenciales → Crear credenciales → Clave de API), restríngela a «YouTube Data API v3» y pega aquí esa clave, que empieza por «AIza…»")
                    raise ValueError("No he encontrado ninguna clave de la API de YouTube (empieza por «AIza…») en lo que has pegado o subido")
                mal = I.probar_clave_youtube(k)
                if mal: return self._err("YouTube no acepta esa clave: " + mal, 400)
                A.youtube_clave_guardar(e, CK.cifrar(k)); return self._json({"ok": True})
            if ruta == "/api/cookidoo":
                b = self._cuerpo(); cu = A.cuenta_cookidoo(e); ce = str(b.get("email") or "").strip(); cl = str(b.get("clave") or "")
                if not ce: raise ValueError("indica el correo o teléfono de tu cuenta de Cookidoo")
                if not cl:
                    if not cu or cu["email"] != ce: raise ValueError("indica la contraseña")
                    cl = CK.descifrar(cu["clave"])
                nueva = {"email": ce, "clave": cl, "pais": str(b.get("pais") or "es"), "idioma": str(b.get("idioma") or "es")}
                nueva["pais"], nueva["idioma"] = CK._pais(nueva), CK._idioma(nueva)
                if CK.disponible():
                    try: CK.probar(nueva)
                    except RuntimeError as x: return self._err("No he podido entrar en Cookidoo: " + str(x)[:150], 400)
                A.cuenta_cookidoo_guardar(e, ce, CK.cifrar(cl), nueva["pais"], nueva["idioma"])
                return self._json({"ok": True, "probada": CK.disponible()})
            if ruta == "/api/cookidoo/opciones":
                A.cookidoo_foto_auto(e, bool(self._cuerpo(maximo=2000).get("foto"))); return self._json({"ok": True})
            if ruta == "/api/cookidoo/recetarios":
                ids = self._cuerpo().get("ids"); A.fijar_thermomix(e, ids if isinstance(ids, list) else []); return self._json({"ok": True})
            if ruta.startswith("/api/receta/") and ruta.endswith("/imagen"):
                rid = int(ruta.split("/")[3])
                if not A.obtener(rid, e): return self._err("no existe", 404)
                I.localizar_imagen(rid); return self._json({"ok": True, "imagen": (A.obtener(rid, e) or {}).get("imagen", "")})
            if ruta == "/api/recetarios": return self._json({"ok": True, "id": A.crear_generico((b := self._cuerpo()).get("nombre"), e, b.get("padre"))})
            if ruta.startswith("/api/descubrir/") and ruta.endswith("/foto"):
                return self._json({"ok": True, "foto": I.refinar_foto(int(ruta.split("/")[3]), e)})
            if ruta.startswith("/api/descubrir/") and ruta.endswith("/descartar"):
                A.descartar(int(ruta.split("/")[3]), e); return self._json({"ok": True})
            if ruta.startswith("/api/descubrir/") and ruta.endswith("/guardar"):
                rid = A.guardar_descubrir(int(ruta.split("/")[3]), e, self._cuerpo().get("recetario")); return self._json({"ok": True, "receta_id": rid})
            if ruta.startswith("/api/descubrir/") and ruta.endswith("/estrella"):
                m, rid = A.estrella(int(ruta.split("/")[3]), e); return self._json({"ok": True, "estrella": m, "receta_id": rid})
            if ruta == "/api/fuentes":
                url = (self._cuerpo().get("url") or "").strip(); feed, nombre = I.resolver_fuente(url); A.fuente_alta(e, url, feed, nombre); return self._json({"ok": True, "nombre": nombre})
            if ruta == "/api/descubrir/actualizar": return self._json({"ok": True, **I.actualizar(e, str((b := self._cuerpo()).get("palabras") or "")[:200], b.get("plataformas") if isinstance(b.get("plataformas"), list) else None, b.get("tipos") if isinstance(b.get("tipos"), list) else None, CK.descifrar(A.youtube_clave(e)) if A.youtube_clave(e) else "")})
            if ruta == "/api/atajo": return self._json({"ok": True, "token": A.token_nuevo(e, self._cuerpo().get("nombre")), "url": U.URL})
            if ruta == "/api/invitar":
                c = (self._cuerpo().get("email") or "").strip().lower()
                if not U.correo_valido(c): return self._err("correo no válido")
                if not A.es_dueno(e): return self._err("solo quien creó el espacio puede invitar; los invitados no pueden invitar a otras personas", 403)
                U.invitar(c, e); return self._json({"ok": True})
        except (ValueError, IndexError) as x: return self._err(str(x)[:200])
        except Exception as x: print("[recetas] error en", ruta, type(x).__name__, str(x)[:160], flush=True); return self._err("error interno (%s)" % type(x).__name__, 500)
        self._err("no encontrado", 404)

def _datos_info():
    """Dónde están realmente los datos: lo dice el propio sistema de ficheros del contenedor (carpeta del servidor o volumen oculto de Docker), con su contenido."""
    d = os.environ.get("DATA_DIR", "/data"); origen = ""
    try:
        for l in open("/proc/self/mountinfo"):
            c = l.split()
            if len(c) > 4 and c[4] == d: origen = c[3]
    except Exception: pass
    fotos = len(os.listdir(os.path.join(d, "img"))) if os.path.isdir(os.path.join(d, "img")) else 0
    try: mb = round(os.path.getsize(os.path.join(d, "recetas.db")) / 1048576, 1)
    except Exception: mb = 0
    return {"origen": origen, "tipo": "volumen de Docker" if "/volumes/" in origen else ("carpeta del servidor" if origen else "desconocido"), "mb": mb, "fotos": fotos}

def _fotos():
    """Segundo plano: guarda poco a poco las fotos de las recetas que aún no la tienen (una cada 6 s)."""
    import time
    while True:
        try:
            for rid in A.pendientes_imagen(1): I.localizar_imagen(rid)
            ps = A.propuestas_sin_foto(8)
            if ps:                                                  # las propuestas de Descubrir sin portada se rellenan de ocho en ocho, en paralelo
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=4) as pool: list(pool.map(lambda d: I.foto_propuesta(d, None), ps))
                continue
            for rid in A.pendientes_autor(1): I.completar_autor(rid)
        except Exception as x: print("[recetas] fotos:", type(x).__name__, flush=True)
        time.sleep(6)

def _etiquetas():
    """Segundo plano: etiqueta con IA (dulce/salado, plato, sin horno) las recetas que no lo tienen, una cada 10 s. Con clave de Gemini las afina la IA; sin ella, por palabras clave."""
    import time
    while True:
        try:
            for rid in A.pendientes_etiqueta(1): I.etiquetar(rid)
        except Exception as x: print("[recetas] etiquetas:", type(x).__name__, flush=True)
        time.sleep(10)

def _traducciones():
    """Segundo plano: traduce al castellano y pasa a medidas españolas las recetas guardadas en otro idioma o con unidades no españolas (una cada 12 s). Requiere clave de Gemini."""
    import time
    while True:
        try:
            if I.CLAVE_IA and not I.ia_en_pausa():
                for rid in A.pendientes_traducir(4): I.traducir_receta(rid)
        except Exception as x: print("[recetas] traducciones:", type(x).__name__, flush=True)
        time.sleep(12)

def _nutriciones():
    """Segundo plano: genera y guarda los valores nutricionales de toda receta que no los tenga (una cada 8 s): las nuevas al guardarlas y, poco a poco, las antiguas."""
    import time
    while True:
        try:
            for rid in A.pendientes_nutricion(1): I.nutricion_automatica(rid)
        except Exception as x: print("[recetas] nutrición:", type(x).__name__, flush=True)
        time.sleep(8)

def main():
    if not U.activo():
        print("Recetas: faltan APP_URL o JWT_SECRET (o ALLOWED_EMAILS con el registro cerrado). Defínelas en las variables del stack. No arranco.", flush=True); sys.exit(1)
    A.con(); puerto = int(os.environ.get("PORT") or 8080)
    print(f"Recetas escuchando en el puerto {puerto} · registro {'abierto' if U.ABIERTO else 'cerrado'}", flush=True)
    try: print("[recetas] propuestas de Descubrir sin receta marcadas como descartadas:", A.depurar_descubrir(), flush=True)
    except Exception as x: print("[recetas] depurar:", type(x).__name__, flush=True)
    try:
        marca = os.path.join(os.environ.get("DATA_DIR", "/data"), ".traduccion_v2")
        if not os.path.exists(marca): print("[recetas] recetas que se vuelven a revisar por idioma:", A.reabrir_traducciones(), flush=True); open(marca, "w").write("1")
    except Exception as x: print("[recetas] traducción:", type(x).__name__, flush=True)
    try: print("[recetas] recetas sin foto con intentos renovados:", A.reabrir_fotos(), flush=True)
    except Exception as x: print("[recetas] fotos:", type(x).__name__, flush=True)
    import threading; threading.Thread(target=_fotos, daemon=True).start(); threading.Thread(target=_etiquetas, daemon=True).start(); threading.Thread(target=_traducciones, daemon=True).start(); threading.Thread(target=_nutriciones, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", puerto), H).serve_forever()

if __name__ == "__main__": main()
