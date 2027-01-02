#!/usr/bin/env python3
"""Importar una receta desde un enlace (y, si el atajo lo envía, el texto compartido). Capas: texto compartido → metadatos de la página
(JSON-LD «Recipe», og:*) → IA (Gemini) que lo estructura. Si no sale una receta fiable, se devuelve un borrador (título y enlace) y nunca se inventa nada."""
import base64, html, ipaddress, json, os, re, socket, urllib.parse, urllib.request
import almacen as A

CLAVE_IA = os.environ.get("GEMINI_API_KEY", "")
MODELO = os.environ.get("RECETAS_IA_MODELO", "gemini-2.5-flash")
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"

def url_publica(u):
    """Solo http/https hacia direcciones públicas (evita que la app lea la red local)."""
    p = urllib.parse.urlsplit(u)
    if p.scheme not in ("http", "https") or not p.hostname: return False
    try:
        for i in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(i[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast: return False
    except Exception: return False
    return True

def es_interna(u):
    """True si el enlace apunta a una dirección privada o local (nunca se guarda ni se descarga)."""
    h = urllib.parse.urlsplit(u).hostname or ""
    try:
        for i in socket.getaddrinfo(h, None):
            ip = ipaddress.ip_address(i[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast: return True
    except Exception: return False
    return False

class _SinRedirPrivada(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not url_publica(newurl): raise urllib.error.URLError("redirección no permitida")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def descargar(u):
    if not url_publica(u): return ""
    try:
        op = urllib.request.build_opener(_SinRedirPrivada)
        r = op.open(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "es,en;q=0.8"}), timeout=15)
        if "html" not in (r.headers.get("Content-Type") or "html"): return ""
        return r.read(1_500_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception: return ""

def pagina_navegador(url, espera=9000):
    """HTML de una página tal como la ve un visitante sin sesión en un navegador de verdad (Chromium sin interfaz, que ejecuta el JavaScript). Para páginas públicas que solo se muestran con JS
    (p. ej. Facebook). No inicia sesión ni guarda cookies; el perfil es temporal. Devuelve '' si no hay navegador o falla."""
    import shutil, subprocess, tempfile
    exe = shutil.which("chromium") or shutil.which("chromium-browser")
    if not exe or not url_publica(url): return ""
    perfil = tempfile.mkdtemp(prefix="chromium-", dir="/tmp")
    try:
        r = subprocess.run([exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--hide-scrollbars", "--mute-audio", "--lang=es-ES", "--window-size=412,900",
                            "--virtual-time-budget=%d" % espera, "--user-data-dir=" + perfil, "--dump-dom", url], capture_output=True, text=True, timeout=70, env={"HOME": perfil, "PATH": os.environ.get("PATH", "")})
        return (r.stdout or "")[:2_000_000]
    except Exception: return ""
    finally: shutil.rmtree(perfil, ignore_errors=True)

def descargar_bytes(u, maximo=4_000_000):
    if not u or not url_publica(u): return b""
    try:
        r = urllib.request.build_opener(_SinRedirPrivada).open(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=15)
        if not (r.headers.get("Content-Type") or "").startswith("image/"): return b""
        d = r.read(maximo + 1); return d if len(d) <= maximo else b""
    except Exception: return b""

def candidatos_foto(url):
    """Direcciones de la portada del vídeo de una publicación, de la mejor a la peor: YouTube (miniaturas), TikTok (oEmbed y página), Instagram (página de inserción y og:image)."""
    u = url or ""; out = []
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{6,})", u, re.I)
    if m: out += ["https://i.ytimg.com/vi/%s/%s.jpg" % (m.group(1), n) for n in ("maxresdefault", "hqdefault")]
    if "tiktok.com" in u.lower():
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request("https://www.tiktok.com/oembed?url=" + urllib.parse.quote(u, safe=""), headers={"User-Agent": UA}), timeout=12))
            if d.get("thumbnail_url"): out.append(d["thumbnail_url"])
        except Exception: pass
    if "tiktok.com" in u.lower():
        pag = _web(_destino_final(u) or u)                                   # la portada está en los datos de la página (también con enlaces cortos)
        mc = re.search(r'"(?:originCover|cover|dynamicCover)":"(https:[^"]+)"', pag or "")
        if mc: out.append(mc.group(1).replace("\\u002F", "/"))
    mi = re.search(r"instagram\.com/(?:[\w.]+/)?(reel|reels|p|tv)/([\w-]+)", u, re.I)
    if mi:
        h = descargar("https://www.instagram.com/%s/%s/embed/captioned/" % ("reel" if mi.group(1) == "reels" else mi.group(1), mi.group(2)))
        for pat in (r'class="EmbeddedMediaImage"[^>]*src="([^"]+)"', r'<img[^>]+src="(https://[^"]*(?:cdninstagram|fbcdn)[^"]*(?:t51|s640|p640|e35|e15)[^"]*)"'):
            x = re.search(pat, h or "")
            if x: out.append(html.unescape(x.group(1))); break
    og = _meta(descargar(u), "og:image") if u else ""
    if og: out.append(og)
    return out

def foto_propuesta(did, esp):
    """Busca portada para una propuesta de Descubrir que no la tiene y la guarda en el servidor. Hasta 3 intentos (campo foto_t, que se anota siempre). Devuelve True si la ha puesto.
    La base de datos solo se toca con el cerrojo (hay varios hilos); la red, sin él."""
    with A.CERROJO:
        r = A.con().execute("SELECT datos FROM descubrir WHERE id=?", (did,)).fetchone()
        if not r: return False
        d = json.loads(r["datos"])
        if A.foto_buena(d) or (d.get("foto_t") or 0) >= 3: return A.foto_buena(d)
        n = (d.get("foto_t") or 0) + 1
        A.con().execute("UPDATE descubrir SET datos=? WHERE id=?", (json.dumps({**d, "foto_t": n}, ensure_ascii=False), did))      # el intento se anota ya: si algo falla no se repite sin fin
    url = d.get("url") or ""
    if not url and re.fullmatch(r"[\w-]{8,15}", str(d.get("id") or "")): url = "https://www.instagram.com/reel/%s/" % d["id"]
    f = ""; motivo = "sin candidatos"
    try:
        for c in candidatos_foto(url):
            motivo = "imagen no descargable"
            b = descargar_bytes(c)
            if b and len(b) > 3000:
                with A.CERROJO: h = A.guardar_foto_descubrir(url + "#p", b)
                if h: f = "/dimg/" + h; break
    except Exception as x: motivo = type(x).__name__ + " " + str(x)[:60]
    if f:
        with A.CERROJO:
            r = A.con().execute("SELECT datos FROM descubrir WHERE id=?", (did,)).fetchone()
            if r: d2 = json.loads(r["datos"]); d2["foto"] = f; A.con().execute("UPDATE descubrir SET datos=? WHERE id=?", (json.dumps(d2, ensure_ascii=False), did))
    else: print("[recetas] portada: %s (intento %d) %s" % (url[:60] or "propuesta %s sin enlace" % did, n, motivo), flush=True)
    return bool(f)

def localizar_imagen(rid):
    """Guarda en el servidor la foto de la receta (la suya o la og:image de la página de origen). Una sola vez por receta."""
    c = A.con(); r = c.execute("SELECT url, imagen, img_intento FROM recetas WHERE id=?", (rid,)).fetchone()
    if not r or (r["imagen"] or "").startswith("/img/") or (r["img_intento"] or 0) >= 3: return      # hasta 3 intentos (las redes a veces rechazan una petición)
    c.execute("UPDATE recetas SET img_intento=COALESCE(img_intento,0)+1 WHERE id=?", (rid,))
    cand = [r["imagen"]] if (r["imagen"] or "").startswith("http") else []
    u = r["url"] or ""
    cand += candidatos_foto(u)
    for u in cand:
        if A.guardar_imagen(rid, descargar_bytes(u)): return

def titulo_post(pagina, url):
    """Instagram: el título de la receta es la primera línea del pie del vídeo (og:description: «N likes… - cuenta el fecha: "pie…»), sin el ruido de la plataforma."""
    if not pagina or "instagram.com" not in (url or "").lower(): return ""
    m = re.search(r':\s*["“](.+)', _meta(pagina, "og:description"), re.S)
    if not m: return ""
    linea = m.group(1).strip().split("\n")[0].split(" | ")[0].strip(" \"“”")
    return re.sub(r"\s+", " ", linea)[:90]

def autor_de(url, pagina=""):
    """El origen del post: la cuenta de Instagram, el usuario de TikTok, el canal de YouTube o el autor/sitio de la página. Es lo que permite saber si algo ya lo tenías."""
    u = url or ""
    m = re.search(r"tiktok\.com/@([\w.]+)", u, re.I)
    if m: return "@" + m.group(1)
    if re.search(r"youtube\.com|youtu\.be", u, re.I):
        try: return json.load(urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(u, safe=""), headers={"User-Agent": UA}), timeout=10)).get("author_name", "")
        except Exception: return ""
    if re.search(r"instagram\.com", u, re.I):
        m = re.search(r"-\s+([\w.]+)\s+(?:el|on)\s+[A-Z0-9]", _meta(pagina, "og:description")) or re.search(r"\(@([\w.]+)\)", _meta(pagina, "og:title") + " " + (pagina[:3000] if pagina else ""))
        return "@" + m.group(1) if m else ""
    j = json_ld(pagina) if pagina else None
    return (j or {}).get("autor") or _meta(pagina, "og:site_name") or urllib.parse.urlsplit(u).netloc.removeprefix("www.")

def completar_autor(rid):
    """Rellena el autor de una receta guardada que no lo tiene (leyendo el origen del post). Hasta 2 intentos."""
    c = A.con(); r = c.execute("SELECT url, autor, COALESCE(autor_intento,0) AS n FROM recetas WHERE id=?", (rid,)).fetchone()
    if not r or r["autor"] or not r["url"] or r["n"] >= 2: return
    c.execute("UPDATE recetas SET autor_intento=COALESCE(autor_intento,0)+1 WHERE id=?", (rid,))
    a = autor_de(r["url"], descargar(r["url"]) if "tiktok.com/@" not in r["url"] and "youtu" not in r["url"] else "")
    if a: c.execute("UPDATE recetas SET autor=? WHERE id=? AND (autor='' OR autor IS NULL)", (a.lstrip("@")[:80], rid))

def embed_de(u):
    """Dirección del reproductor incrustable de un enlace (Instagram, YouTube, TikTok, Vimeo, Facebook), o "" si no se puede deducir directamente."""
    u = u or ""
    if "/share/" in u: return ""
    m = re.search(r"instagram\.com/(?:[\w.]+/)?(reel|reels|p|tv)/([\w-]+)", u, re.I)
    if m: return "https://www.instagram.com/%s/%s/embed/" % ("reel" if m.group(1).lower() == "reels" else m.group(1).lower(), m.group(2))
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/|embed/|v/)|youtu\.be/)([\w-]{6,})", u, re.I)
    if m: return "https://www.youtube-nocookie.com/embed/" + m.group(1)
    m = re.search(r"tiktok\.com/[^?#]*/video/(\d+)", u, re.I) or re.search(r"tiktok\.com/v/(\d+)", u, re.I)
    if m: return "https://www.tiktok.com/embed/v2/" + m.group(1)
    m = re.search(r"vimeo\.com/(?:video/)?(\d{6,})", u, re.I)
    if m: return "https://player.vimeo.com/video/" + m.group(1)
    if re.search(r"facebook\.com/.*(?:reel|videos?|watch)|fb\.watch/", u, re.I): return "https://www.facebook.com/plugins/video.php?show_text=false&href=" + urllib.parse.quote(u, safe="")
    return ""

def fb_embed(dom):
    """Reproductor incrustable de Facebook a partir de la página ya cargada (los enlaces «share» no sirven para el reproductor: hace falta la dirección real del vídeo)."""
    for pat in (r'(?:og:url|canonical)[^>]*?(https://(?:www\.)?facebook\.com/(?:reel|[\w.]+/videos|watch)/?[^"\'<> ]*?\d{8,}[^"\'<> ]*)', r'(https://(?:www|m|web)\.facebook\.com/reel/\d{8,})', r'"(?:video_id|videoId)":"(\d{8,})"'):
        m = re.search(pat, dom or "")
        if not m: continue
        g = m.group(1)
        href = g if g.startswith("http") else "https://www.facebook.com/reel/" + g
        return "https://www.facebook.com/plugins/video.php?show_text=false&href=" + urllib.parse.quote(href.replace("\\/", "/").split("?")[0], safe="")
    return ""

def _destino_final(u):
    """Sigue las redirecciones de un enlace corto o «share» y devuelve la dirección final (o la de «next=» si acaba en un inicio de sesión)."""
    if not url_publica(u) or es_interna(u): return ""
    try:
        r = urllib.request.build_opener(_SinRedirPrivada).open(urllib.request.Request(u, headers={"User-Agent": UA, "Cookie": "SOCS=CAI; CONSENT=YES+1"}), timeout=12)
        fin = r.geturl(); r.close()
    except Exception: return ""
    nx = urllib.parse.parse_qs(urllib.parse.urlsplit(fin).query).get("next", [""])[0]
    return urllib.parse.urljoin(fin, nx) if nx else fin

def resolver_embed(rid):
    """Guarda en la receta la dirección del reproductor incrustable (columna embed): directa si el enlace lo permite; si no (enlaces cortos de TikTok, «share» de Instagram o
    Facebook, fb.watch…), siguiendo las redirecciones o preguntando a oEmbed de TikTok. «-» = ya se intentó y no hay visor."""
    c = A.con(); r = c.execute("SELECT url, embed FROM recetas WHERE id=?", (rid,)).fetchone()
    if not r or r["embed"] or not r["url"]: return
    u = r["url"]; e = embed_de(u)
    if not e:
        fin = _destino_final(u)
        if fin: e = embed_de(fin)
        if not e and re.search(r"facebook\.com|fb\.watch", u, re.I): e = fb_embed(pagina_navegador(u, 6000))        # Facebook: la dirección real del vídeo está en la página cargada con navegador
        if not e and "tiktok.com" in (fin or u).lower():
            try:
                d = json.load(urllib.request.urlopen(urllib.request.Request("https://www.tiktok.com/oembed?url=" + urllib.parse.quote(u, safe=""), headers={"User-Agent": UA}), timeout=12))
                if str(d.get("embed_product_id") or "").isdigit(): e = "https://www.tiktok.com/embed/v2/" + str(d["embed_product_id"])
            except Exception: pass
    c.execute("UPDATE recetas SET embed=? WHERE id=?", (e or "-", rid))

def _meta(h, prop):
    m = re.search(r'<meta[^>]+(?:property|name)=["\']%s["\'][^>]*content=["\']([^"\']*)' % re.escape(prop), h, re.I) or re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']%s["\']' % re.escape(prop), h, re.I)
    return html.unescape(m.group(1)).strip() if m else ""

def _buscar_recipe(o):
    if isinstance(o, list):
        for x in o:
            r = _buscar_recipe(x)
            if r: return r
    elif isinstance(o, dict):
        t = o.get("@type"); t = t if isinstance(t, list) else [t]
        if "Recipe" in t: return o
        return _buscar_recipe(o.get("@graph") or list(o.values()))
    return None

def _texto(x):
    if isinstance(x, str): return html.unescape(re.sub(r"<[^>]+>", " ", x)).strip()
    if isinstance(x, dict): return _texto(x.get("text") or x.get("name") or "")
    return ""

def _pasos(x):
    out = []
    for p in x if isinstance(x, list) else [x]:
        if isinstance(p, dict) and p.get("itemListElement"): out += _pasos(p["itemListElement"])
        elif p: out.append(_texto(p))
    return [s for s in out if s]

def json_ld(h):
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', h, re.S | re.I):
        try: r = _buscar_recipe(json.loads(m.group(1)))
        except Exception: continue
        if r:
            img = r.get("image"); img = img[0] if isinstance(img, list) and img else img; img = img.get("url") if isinstance(img, dict) else img
            return {"titulo": _texto(r.get("name")), "imagen": img if isinstance(img, str) else "", "autor": _texto(r.get("author")), "raciones": _texto(r.get("recipeYield") if not isinstance(r.get("recipeYield"), list) else r["recipeYield"][0]),
                    "ingredientes": [_texto(i) for i in r.get("recipeIngredient") or []], "pasos": _pasos(r.get("recipeInstructions") or []),
                    "nutricion": nutricion_json_ld(r.get("nutrition"), r.get("recipeYield") if not isinstance(r.get("recipeYield"), list) else r["recipeYield"][0])}

ULTIMO_ERROR = ""; PAUSA_IA = [0]
def ia_en_pausa(): return time.time() < PAUSA_IA[0]
def _gemini(consigna):
    """Llama a Gemini y devuelve el JSON de la respuesta (dict) o None. Sin clave, None. El motivo del último fallo queda en ULTIMO_ERROR (sin la clave)."""
    global ULTIMO_ERROR
    if not CLAVE_IA: ULTIMO_ERROR = "falta la variable GEMINI_API_KEY"; return None
    try:
        r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % MODELO,
            data=json.dumps({"contents": [{"parts": [{"text": consigna}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": CLAVE_IA})
        d = json.loads(json.load(urllib.request.urlopen(r, timeout=45))["candidates"][0]["content"]["parts"][0]["text"]); ULTIMO_ERROR = ""; return d if isinstance(d, dict) else None
    except Exception as e:
        cuerpo = ""
        if hasattr(e, "read"):
            try: cuerpo = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")
            except Exception: pass
        ULTIMO_ERROR = ("%s %s %s" % (type(e).__name__, getattr(e, "code", ""), cuerpo)).replace(CLAVE_IA, "***").strip()[:200]
        if " 429 " in " %s " % ULTIMO_ERROR: PAUSA_IA[0] = time.time() + 60          # límite de uso de Google: los procesos de fondo esperan un minuto
        print("[recetas] IA no disponible:", ULTIMO_ERROR, flush=True); return None

def probar_ia():
    """Prueba real de punta a punta: una receta de ejemplo con la misma consigna de la extracción. Devuelve (funciona, detalle)."""
    if not CLAVE_IA: return False, "No hay clave: falta la variable GEMINI_API_KEY en el stack."
    d = ia("Tortilla de patatas. Ingredientes: 4 huevos, 3 patatas, aceite de oliva y sal. Preparación: pela y fríe las patatas en aceite; bate los huevos con sal; mezcla ambos y cuaja la tortilla en la sartén por los dos lados.", "https://ejemplo.invalid")
    if d and d.get("ingredientes") and d.get("pasos"): return True, "Funciona: Gemini (%s) ha leído la receta de prueba (%d ingredientes, %d pasos)." % (MODELO, len(d["ingredientes"]), len(d["pasos"]))
    return False, "Gemini no ha respondido bien: %s" % (ULTIMO_ERROR or "respuesta sin ingredientes ni pasos")

def etiquetar(rid):
    """Rellena tipo (salado/dulce), plato, categoría (carne, pescado…) y «sin horno» leyendo título, ingredientes y pasos. Solo los campos vacíos; hasta 2 intentos.
    Con clave de Gemini lo hace la IA; sin ella (o si la IA falla dos veces) se usan palabras clave."""
    c = A.con(); r = c.execute("SELECT titulo, ingredientes, pasos, tipo, plato, categoria, sin_horno, COALESCE(etiq_intento,0) AS n FROM recetas WHERE id=?", (rid,)).fetchone()
    if not r or r["n"] >= 2 or (r["tipo"] and r["plato"] and r["categoria"] is not None and r["categoria"] != ""): return
    c.execute("UPDATE recetas SET etiq_intento=COALESCE(etiq_intento,0)+1 WHERE id=?", (rid,))
    ing, pasos = json.loads(r["ingredientes"] or "[]"), json.loads(r["pasos"] or "[]")
    tipo, plato, cat = r["tipo"] or "", r["plato"] or "", r["categoria"] or ""
    d = None
    if CLAVE_IA:
        d = _gemini("Clasifica esta receta de cocina. Responde solo JSON con: tipo (\"salado\" o \"dulce\"), plato (\"entrante\", \"primero\", \"segundo\" o \"postre\"; pan, masas, salsas y bebidas: el más cercano o \"\"), "
                    "categoria (ingrediente principal: \"carne\", \"pescado\", \"marisco\", \"verdura\", \"pasta\" (incluye arroz), \"legumbre\", \"huevo\" o \"\" si es dulce o no encaja), "
                    "sin_horno (true solo si se hace sin usar el horno). Usa solo lo que dice la receta.\n\nTítulo: %s\nIngredientes: %s\nPasos: %s" % (r["titulo"], "; ".join(ing)[:1500], " ".join(pasos)[:1500]))
        if d:
            if not tipo and d.get("tipo") in ("salado", "dulce"): tipo = d["tipo"]
            if not plato and d.get("plato") in ("entrante", "primero", "segundo", "postre"): plato = d["plato"]
            if not cat and d.get("categoria") in ("carne", "pescado", "marisco", "verdura", "pasta", "legumbre", "huevo"): cat = d["categoria"]
            if d.get("sin_horno") is True and not r["sin_horno"]: c.execute("UPDATE recetas SET sin_horno=1 WHERE id=?", (rid,))
    if not CLAVE_IA or d is not None or r["n"] >= 1:        # reserva por palabras clave
        tipo = tipo or A.tipo_de(r["titulo"], ing)
        if tipo == "dulce" and not plato: plato = "postre"
        if tipo != "dulce" and not cat: cat = A.categoria_de(r["titulo"], ing)
    if tipo: c.execute("UPDATE recetas SET tipo=? WHERE id=? AND (tipo='' OR tipo IS NULL)", (tipo, rid))
    if plato: c.execute("UPDATE recetas SET plato=? WHERE id=? AND (plato='' OR plato IS NULL)", (plato, rid))
    if cat: c.execute("UPDATE recetas SET categoria=? WHERE id=? AND (categoria='' OR categoria IS NULL)", (cat, rid))

def ia(texto, url):
    """Pide a Gemini la receta en JSON. Solo con lo que hay en el texto: si no hay receta, devuelve vacío."""
    if not CLAVE_IA: return None
    consigna = ("Eres un extractor de recetas. Del texto siguiente (pie de un vídeo o página de cocina, en cualquier idioma) extrae la receta EN ESPAÑOL. "
                "Usa SOLO lo que aparece en el texto; no inventes ingredientes, cantidades ni pasos. Si no hay receta, devuelve ingredientes y pasos vacíos. "
                'Responde únicamente JSON con las claves: titulo (el NOMBRE DEL PLATO en pocas palabras, por ejemplo «Verduras asadas con queso feta» o «Tarta de queso al horno»; NO el título de la publicación, sin emojis, sin hashtags, sin frases como «la única receta que necesitas» ni llamadas a la acción), ingredientes (lista de textos), pasos (lista de textos), tiempo, raciones, tipo ("salado" o "dulce"), '
                'plato ("entrante","primero","segundo","postre" u otro vacío), sin_horno (true/false).\n\nEnlace: %s\n\nTexto:\n%s' % (url, texto[:12000]))
    return _gemini(consigna)

def importar(url, texto, email, recetario=""):
    """Como _importar, y si se indica uno o varios nombres de recetario (lista o texto con un nombre por línea), deja la receta en ellos en vez de en «Pendiente de clasificar»."""
    r, nueva, msg = _importar(url, texto, email)
    puestos, faltan = A.colocar_por_nombre(r["id"], recetario, email)
    if puestos: msg = msg.rstrip(".") + ". En " + ", ".join("«%s»" % p for p in puestos) + "."
    if faltan: msg += " (No encuentro: %s; " % ", ".join("«%s»" % f[:40] for f in faltan) + ("el resto sí." if puestos else "queda en Pendiente de clasificar.") + ")"
    return A.obtener(r["id"], email) or r, nueva, msg

# ------------------------------------------------------------------ traducción al castellano y unidades del sistema español
ES = set("de la el los las con y en para una un se al del que por hasta cucharada cucharadita minutos añade mezcla pon cocina hornea deja".split())
EN = set("the and with to of until in for add mix stir cook bake let then minutes minute cup tbsp tsp oven pan salt pepper until into over".split())
IMPERIAL = re.compile(r"\b(cups?|tbsps?|tsps?|tablespoons?|teaspoons?|oz|ounces?|lbs?|pounds?|fl\.? ?oz|sticks?|inch(?:es)?|quarts?|pints?|gallons?|tazas?|onzas?|libras?|pulgadas?|galones?)\b|°\s?F\b|\bdegrees? F\b|\bF\b(?=\s*\))", re.I)
def necesita_adaptar(titulo, ingredientes, pasos):
    """(otro_idioma, unidades_no_españolas) por heurística sobre el texto de la receta."""
    txt = " ".join([titulo or ""] + list(ingredientes or []) + list(pasos or []))
    palabras = re.findall(r"[a-záéíóúñü]+", txt.lower()); es = sum(1 for w in palabras if w in ES); en = sum(1 for w in palabras if w in EN)
    n = len(palabras); raros = len(re.findall(r"[èêëçàùîïôûœãõì]", txt.lower()))       # letras que no existen en castellano: francés, catalán, portugués, italiano…
    otro = (en > es and en >= 3) or (n >= 8 and es / n < 0.08) or raros >= 3
    return otro, bool(IMPERIAL.search(txt))

def _numero(v):
    m = re.search(r"(\d+(?:[.,]\d+)?)", str(v or ""))
    return float(m.group(1).replace(",", ".")) if m else None
def nutricion_json_ld(nu, raciones=""):
    """Valores nutricionales de una receta con datos estructurados (schema.org «nutrition», por ración)."""
    if not isinstance(nu, dict): return None
    g = lambda *k: next((_numero(nu.get(x)) for x in k if _numero(nu.get(x)) is not None), None)
    n = {"kcal": g("calories"), "grasas": g("fatContent"), "saturadas": g("saturatedFatContent"), "carbohidratos": g("carbohydrateContent"), "azucares": g("sugarContent"), "fibra": g("fiberContent"), "proteinas": g("proteinContent")}
    sal = g("saltContent"); na = g("sodiumContent")
    n["sal"] = sal if sal is not None else (round(na * 2.5 / 1000, 2) if na is not None else None)
    if n["kcal"] is None and None not in (n["proteinas"], n["grasas"], n["carbohidratos"]): n["kcal"] = round(4 * n["proteinas"] + 9 * n["grasas"] + 4 * n["carbohidratos"])
    if n["kcal"] is None: return None
    n = {k: (v if v is not None else 0) for k, v in n.items()}
    n.update({"raciones": int(_numero(raciones) or 1), "estimado": False, "origen": "la receta original", "fecha": time.strftime("%Y-%m-%d")}); return n
def nutricion_de_texto(txt):
    """Valores por ración que CookNest dejó en el texto («Proteínas 5 g Grasas 8 g Carbohidratos 30 g Fibra 3 g»). Si no trae las calorías, se calculan (4-9-4)."""
    txt = txt or ""; v = {}
    for k, pat in (("proteinas", r"Prote[ií]nas\s*:?\s*(\d+(?:[.,]\d+)?)"), ("grasas", r"Grasas\s*:?\s*(\d+(?:[.,]\d+)?)"), ("carbohidratos", r"Carbohidratos\s*:?\s*(\d+(?:[.,]\d+)?)"), ("fibra", r"Fibra\s*:?\s*(\d+(?:[.,]\d+)?)"), ("azucares", r"Az[uú]cares\s*:?\s*(\d+(?:[.,]\d+)?)"), ("saturadas", r"Saturadas\s*:?\s*(\d+(?:[.,]\d+)?)")):
        m = re.search(pat, txt, re.I)
        if m: v[k] = float(m.group(1).replace(",", "."))
    if not all(k in v for k in ("proteinas", "grasas", "carbohidratos")): return None
    m = re.search(r"(\d{2,4})\s*kcal", txt, re.I)
    v["kcal"] = float(m.group(1)) if m else round(4 * v["proteinas"] + 9 * v["grasas"] + 4 * v["carbohidratos"])
    for k in ("saturadas", "azucares", "fibra"): v.setdefault(k, 0)
    v["sal"] = 0; v.update({"raciones": 1, "estimado": False, "origen": "la receta original (calorías calculadas)" if not m else "la receta original", "fecha": time.strftime("%Y-%m-%d")}); return v

CAMPOS_NUTRI = {"kcal": (20, 3500), "grasas": (0, 250), "saturadas": (0, 120), "carbohidratos": (0, 450), "azucares": (0, 300), "fibra": (0, 100), "proteinas": (0, 250), "sal": (0, 30)}
def _estimar_nutricion(titulo, ingredientes, raciones):
    d = _gemini("Eres nutricionista. Estima los valores nutricionales POR RACIÓN de esta receta a partir de sus ingredientes y cantidades (tabla de composición de alimentos típica). "
                "Raciones: %s. Si no se indican, estima las raciones razonables y devuélvelas. Si falta alguna cantidad, supón una cantidad habitual. Responde solo JSON con números (sin unidades): "
                "raciones (entero), kcal, grasas (g), saturadas (g), carbohidratos (g), azucares (g), fibra (g), proteinas (g), sal (g).\n\nReceta: %s\nIngredientes:\n- %s" % (raciones or "no consta", titulo, "\n- ".join(ingredientes)[:4000]))
    if not d: return None
    n = {}
    for k, (lo, hi) in CAMPOS_NUTRI.items():
        try: v = float(str(d.get(k)).replace(",", "."))
        except (TypeError, ValueError): return None
        if not lo <= v <= hi: return None
        n[k] = round(v, 1)
    try: n["raciones"] = max(1, min(40, int(float(d.get("raciones") or 4))))
    except (TypeError, ValueError): n["raciones"] = 4
    n.update({"estimado": True, "origen": "estimación con IA", "fecha": time.strftime("%Y-%m-%d")}); return n

def calcular_nutricion(rid, email):
    """A petición (botón de la ficha): estima con IA aunque ya haya valores. Devuelve el diccionario guardado o None."""
    r = A.obtener(rid, email)
    if not r or not CLAVE_IA or len(r.get("ingredientes") or []) < 2: return None
    n = _estimar_nutricion(r["titulo"], r["ingredientes"], r.get("raciones"))
    if n: A.guardar_nutricion(rid, email, n)
    return n

def nutricion_automatica(rid):
    """Segundo plano, nada más guardar una receta (o al revisar las antiguas): si ya trae valores (datos estructurados o texto de CookNest) se usan; si no, los estima Gemini y se guardan."""
    r = A.datos_nutricion(rid)
    if not r or r.get("nutricion"): return                                     # ya tiene valores (los de la receta o una estimación anterior): no se pisan
    n = nutricion_de_texto(r.get("texto_original") or "")                      # recetas migradas de CookNest: sus valores iban en el texto original
    if not n:
        if not CLAVE_IA: return
        if ia_en_pausa(): return
        A.intento_nutricion(rid, 1)
        n = _estimar_nutricion(r["titulo"], json.loads(r["ingredientes"] or "[]"), r.get("raciones"))
        if not n and " 429 " in " %s " % ULTIMO_ERROR: A.intento_nutricion(rid, -1)       # límite de Google: no cuenta como intento
    if n: A.guardar_nutricion_id(rid, n)

def adaptar(datos, forzar=False):
    """Si la receta viene en otro idioma o con unidades no españolas (tazas, onzas, libras, °F, pulgadas…), la traduce al castellano de España y convierte las medidas al sistema métrico con IA.
    Devuelve (datos, cambiado). Sin clave de IA, o si algo falla, devuelve los datos tal cual. Nunca cambia el número de ingredientes ni de pasos."""
    ing, pasos = list(datos.get("ingredientes") or []), list(datos.get("pasos") or [])
    idioma, unidades = necesita_adaptar(datos.get("titulo"), ing, pasos)
    if forzar: idioma = True
    if not CLAVE_IA or not (idioma or unidades) or not (ing or pasos): return datos, False
    d = _gemini("Eres traductor de recetas de cocina. Traduce al castellano de España (si ya está en castellano, déjalo igual) y convierte TODAS las medidas al sistema español/métrico: tazas, onzas, libras, barras de mantequilla, "
                "pulgadas y grados Fahrenheit pasan a gramos, kilos, mililitros, litros, centímetros y grados Celsius (usa gramos para sólidos y mililitros para líquidos; 1 taza de harina ≈ 125 g, de azúcar ≈ 200 g, de líquido ≈ 240 ml; 1 stick de mantequilla = 115 g); "
                "las cucharadas y cucharaditas se mantienen. Redondea a cifras cómodas (por ejemplo 237 ml → 240 ml; 350 °F → 180 °C). NO cambies las cantidades salvo por la conversión, NO añadas ni quites ingredientes ni pasos y conserva el orden y el número de elementos. "
                'Responde solo JSON con: titulo, ingredientes (lista), pasos (lista), tiempo (texto breve como «45 min»), notas (texto, vacío si no hay).\n\nReceta:\n' + json.dumps({"titulo": datos.get("titulo"), "ingredientes": ing, "pasos": pasos, "tiempo": datos.get("tiempo") or "", "notas": datos.get("notas") or ""}, ensure_ascii=False))
    if not d or len(d.get("ingredientes") or []) != len(ing) or len(d.get("pasos") or []) != len(pasos): return datos, False
    if [str(x) for x in d["ingredientes"]] == [str(x) for x in ing] and [str(x) for x in d["pasos"]] == [str(x) for x in pasos]: return datos, False      # la IA no ha cambiado nada: ya estaba en castellano
    nuevo = dict(datos); nuevo["ingredientes"] = [str(x) for x in d["ingredientes"]]; nuevo["pasos"] = [str(x) for x in d["pasos"]]
    nuevo["adaptada"] = "traducida al castellano y medidas convertidas al sistema español" if idioma and unidades else ("traducida al castellano" if idioma else "medidas convertidas al sistema español")
    nuevo["original"] = {"titulo": datos.get("titulo"), "ingredientes": ing, "pasos": pasos, "tiempo": datos.get("tiempo") or "", "notas": datos.get("notas") or ""}
    if d.get("titulo"): nuevo["titulo"] = str(d["titulo"])[:200]
    if d.get("tiempo"): nuevo["tiempo"] = str(d["tiempo"])[:100]
    if "notas" in datos or d.get("notas"): nuevo["notas"] = str(d.get("notas") or datos.get("notas") or "")
    return nuevo, True

def traducir_receta(rid, forzar=False):
    """Segundo plano (o a petición con forzar=True): adapta (traduce y convierte unidades) una receta ya guardada. Se mira una sola vez (trad_intento): 9 = revisada."""
    c = A.con(); r = c.execute("SELECT titulo, ingredientes, pasos, tiempo, notas FROM recetas WHERE id=?", (rid,)).fetchone()
    if not r: return
    datos = {"titulo": r["titulo"], "ingredientes": json.loads(r["ingredientes"] or "[]"), "pasos": json.loads(r["pasos"] or "[]"), "tiempo": r["tiempo"], "notas": r["notas"]}
    idioma, unidades = necesita_adaptar(datos["titulo"], datos["ingredientes"], datos["pasos"])
    if not (idioma or unidades or forzar): A.marcar_traduccion(rid, 9); return
    nuevo, ok = adaptar(datos, forzar)
    if not ok and forzar: nuevo, ok = adaptar(datos, forzar)                       # a petición del usuario se reintenta una vez (la IA a veces cambia el número de pasos)
    if ok:
        c.execute("UPDATE recetas SET titulo=?, ingredientes=?, pasos=?, tiempo=?, notas=?, trad_intento=9, adaptada=?, original=? WHERE id=?", (nuevo["titulo"], json.dumps(nuevo["ingredientes"], ensure_ascii=False), json.dumps(nuevo["pasos"], ensure_ascii=False), nuevo.get("tiempo") or "", nuevo.get("notas") or "", nuevo.get("adaptada") or "", json.dumps(nuevo.get("original") or {}, ensure_ascii=False), rid))
    else: c.execute("UPDATE recetas SET trad_intento=COALESCE(trad_intento,0)+1 WHERE id=?", (rid,))          # fallo de la IA: hasta 2 intentos más (al llegar a 3 no se vuelve a mirar)
    if not ok and (c.execute("SELECT trad_intento FROM recetas WHERE id=?", (rid,)).fetchone()[0] or 0) >= 3: A.marcar_traduccion(rid, 9)
    return ok

def pie_tiktok(url, pagina):
    """Descripción (pie) de un vídeo de TikTok: de los datos de la página o, si no, del título de oEmbed; es donde suelen venir los ingredientes."""
    m = re.search(r'"desc":"((?:[^"\\]|\\.)*)"', pagina or "")
    if m:
        try: t = json.loads('"' + m.group(1) + '"')
        except Exception: t = ""
        if len(t) > 20: return t
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request("https://www.tiktok.com/oembed?url=" + urllib.parse.quote(url, safe=""), headers={"User-Agent": UA}), timeout=12))
        return d.get("title") or ""
    except Exception: return ""

def _importar(url, texto, email):
    """Devuelve (receta, nueva, mensaje)."""
    url = A.normalizar_url(url)
    if url and re.match(r"https?://(?:vm|vt)\.tiktok\.com/|https?://(?:www\.)?(?:tiktok\.com/t/|instagram\.com/share/|facebook\.com/share/|fb\.watch/)", url, re.I):
        fin = A.normalizar_url(_destino_final(url) or ""); url = fin or url           # enlaces cortos de compartir: se usa la dirección real de la publicación
    if not url and not (texto or "").strip(): raise ValueError("falta el enlace o el texto")
    if url and es_interna(url): raise ValueError("enlace no permitido")
    if url:
        ya = A.con().execute("SELECT id FROM recetas WHERE espacio=? AND url=?", (A.espacio(email), url)).fetchone()
        if ya: r, _ = A.crear({"url": url}, email); return r, False, "Ya estaba guardada: la he añadido a tu recetario."
    pagina = descargar(url) if url else ""
    visible = ""
    if url and len(pagina) < 5000 and re.search(r"facebook\.com|fb\.watch", url, re.I):         # Facebook solo muestra la publicación con JavaScript: se visita con un navegador sin sesión
        dom = pagina_navegador(url)
        if len(dom) > 5000:
            pagina = dom; visible = re.sub(r"\s+", " ", html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", dom, flags=re.S)))[:6000]
    datos = json_ld(pagina) if pagina else None
    og = {"titulo": titulo_post(pagina, url) or _meta(pagina, "og:title") or _meta(pagina, "twitter:title"), "desc": _meta(pagina, "og:description") or _meta(pagina, "description"), "imagen": _meta(pagina, "og:image")} if pagina else {}
    base = (texto or "").strip()
    pie = pie_tiktok(url, pagina) if "tiktok.com" in (url or "").lower() else ""
    if not (datos and datos["ingredientes"] and datos["pasos"]):
        fuente = "\n".join(x for x in (base, og.get("titulo"), pie, og.get("desc"), visible) if x)
        res = ia(fuente, url) if len(fuente) > 40 else None
        if res and res.get("ingredientes") and res.get("pasos"): datos = {**(datos or {}), **{k: v for k, v in res.items() if v not in (None, "", [])}}
        else:
            b = extraer_basico(fuente)                       # sin IA o sin resultado: «Ingredientes … Preparación …» tal como están escritos
            if b: ds, _ = adaptar({"titulo": og.get("titulo") or "", "ingredientes": b[0], "pasos": b[1]}); datos = {**(datos or {}), "ingredientes": ds["ingredientes"], "pasos": ds["pasos"]}
            else:
                ing = (res or {}).get("ingredientes") or solo_ingredientes(fuente)       # sin pasos escritos: se guardan al menos los ingredientes (borrador)
                if ing: datos = {**(datos or {}), "ingredientes": [str(x)[:160] for x in ing][:60]}
                elif not datos: datos = None
    nuevo = {"url": url, "imagen": (datos or {}).get("imagen") or og.get("imagen", ""), "texto_original": (base + "\n" + (pie or og.get("desc", "")))[:20000]}
    if datos:
        nuevo.update({k: datos.get(k) for k in ("titulo", "autor", "raciones", "tiempo", "ingredientes", "pasos", "tipo", "plato", "sin_horno", "imagen", "nutricion") if datos.get(k)})
    nuevo["titulo"] = nuevo.get("titulo") or og.get("titulo") or (base.split("\n")[0][:80] if base and not base.lower().startswith("http") else "") or ("Receta de %s (%s)" % (A.plataforma(url) or "internet", (re.findall(r"[\w-]{6,}", urllib.parse.urlsplit(url).path) or ["sin título"])[-1][:14]) if url else "Receta")
    if url and not nuevo.get("autor"): nuevo["autor"] = autor_de(url, pagina)
    if nuevo.get("autor"): nuevo["autor"] = str(nuevo["autor"]).lstrip("@")
    sitio = bool(re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", str(nuevo.get("autor") or "")))        # el «autor» es solo el dominio (no se pudo leer la publicación): no sirve para detectar duplicados
    if url and nuevo.get("autor") and not sitio and not nuevo["titulo"].startswith("Receta de "):
        dup = A.receta_misma_fuente(A.espacio(email), nuevo["autor"], nuevo["titulo"])
        if dup:
            r = A.obtener(dup, email); return r, False, "Ya la tenías: «%s» (misma fuente, %s). No la he duplicado." % (r["titulo"], nuevo["autor"])
    ok = bool(nuevo.get("ingredientes") and nuevo.get("pasos"))
    adaptada = False; necesitaba = False
    if ok: necesitaba = any(necesita_adaptar(nuevo.get("titulo"), nuevo.get("ingredientes"), nuevo.get("pasos"))); nuevo, adaptada = adaptar(nuevo)
    nuevo["estado"] = "guardada" if ok else "borrador"
    r, creada = A.crear(nuevo, email)
    if creada and url and visible:
        emb = fb_embed(pagina)
        if emb: A.con().execute("UPDATE recetas SET embed=? WHERE id=?", (emb, r["id"]))
    if ok and (adaptada or not necesitaba): A.marcar_traduccion(r["id"], 9)
    if not ok and url and re.search(r"facebook\.com|fb\.watch", url, re.I) and (len(pagina or "") < 5000 or re.search(r"iniciar sesi[oó]n|log in", visible[:1500], re.I)) and not base:
        return r, creada, "Guardada como borrador: Facebook no deja leer esta publicación sin iniciar sesión. Copia la descripción de la publicación (y, si hace falta, la de los comentarios) y vuelve a compartirla con el atajo nuevo (lee el portapapeles) o pégala en Guardar junto con el enlace."
    if not ok and nuevo.get("ingredientes"): return r, creada, "Guardada como borrador con los ingredientes: la publicación no trae los pasos (míralos en el vídeo o añádelos con Editar)."
    return r, creada, ("Receta guardada" + (" y traducida al castellano con medidas españolas." if adaptada else ".")) if ok else "Guardada como borrador: no he podido leer los ingredientes y los pasos. Abre el enlace o pega el texto de la receta."


# ------------------------------------------------------------------ Descubrir por cuenta propia: feeds RSS/Atom (canales de YouTube, blogs de cocina)
import xml.etree.ElementTree as ET, threading, time
COOKIES = "SOCS=CAI; CONSENT=YES+1"
def _get(u, maximo=2_000_000):
    if not u or not url_publica(u): return ""
    try:
        r = urllib.request.build_opener(_SinRedirPrivada).open(urllib.request.Request(u, headers={"User-Agent": UA, "Cookie": COOKIES, "Accept-Language": "es,en;q=0.8"}), timeout=15)
        return r.read(maximo).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception: return ""

def _xml(texto):
    if not texto or "<!DOCTYPE" in texto[:3000].upper() or "<!ENTITY" in texto.upper(): return None
    try: return ET.fromstring(texto.encode("utf-8"))
    except Exception: return None
def _t(el, *rutas):
    for r in rutas:
        x = el.find(r)
        if x is not None and (x.text or "").strip(): return x.text.strip()
    return ""
NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/", "c": "http://purl.org/rss/1.0/modules/content/"}

def leer_feed(texto):
    """Entradas de un feed Atom o RSS: lista de {titulo, url, desc, autor}. Devuelve (nombre_del_feed, entradas)."""
    raiz = _xml(texto)
    if raiz is None: return "", []
    out = []
    if raiz.tag.endswith("feed"):
        nombre = _t(raiz, "a:title", "{*}title")
        for e in raiz.findall("a:entry", NS):
            l = e.find("a:link", NS); url = l.get("href") if l is not None else ""
            desc = _t(e, "m:group/m:description", "a:summary", "a:content") or ""
            out.append({"titulo": _t(e, "a:title"), "url": url, "desc": desc, "autor": _t(e, "a:author/a:name") or nombre})
    else:
        ch = raiz.find("channel") if raiz.find("channel") is not None else raiz; nombre = _t(ch, "title")
        for e in ch.findall("item"):
            out.append({"titulo": _t(e, "title"), "url": _t(e, "link"), "desc": _t(e, "c:encoded", "description") or "", "autor": nombre})
    return nombre, [x for x in out if x["url"] and x["titulo"]]

def resolver_fuente(url):
    """De una dirección (canal de YouTube, blog o el propio feed) saca el feed y su nombre. Lanza ValueError si no se puede leer."""
    url = (url or "").strip()
    if not re.match(r"https?://", url, re.I): raise ValueError("pega una dirección que empiece por https://")
    feed = ""
    if "youtube.com" in url.lower() or "youtu.be" in url.lower():
        m = re.search(r"channel/(UC[\w-]{20,})", url) or re.search(r"channel_id=(UC[\w-]{20,})", url)
        if not m:
            pag = _get(url); m = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{20,})"', pag) or re.search(r'channel/(UC[\w-]{20,})', pag)
        if not m: raise ValueError("no he encontrado ese canal de YouTube")
        feed = "https://www.youtube.com/feeds/videos.xml?channel_id=" + m.group(1)
    else:
        pag = _get(url)
        if pag.lstrip()[:200].lower().find("<rss") >= 0 or "<feed" in pag[:500]: feed = url
        else:
            m = re.search(r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', pag, re.I)
            h = re.search(r'href=["\']([^"\']+)', m.group(0)) if m else None
            if not h: raise ValueError("esa web no ofrece feed RSS")
            feed = urllib.parse.urljoin(url, html.unescape(h.group(1)))
    nombre, ent = leer_feed(_get(feed))
    if not ent: raise ValueError("no he podido leer entradas de esa fuente")
    return feed, nombre or feed

def _receta_de_entrada(e):
    """Receta verificada de una entrada: datos estructurados de la página o IA sobre el texto. Si no hay ingredientes y pasos, None (nunca se inventa)."""
    texto = re.sub(r"<[^>]+>", " ", html.unescape(e["desc"])).strip(); datos = None
    if "youtube.com" not in e["url"] and "youtu.be" not in e["url"]:
        pag = descargar(e["url"]); datos = json_ld(pag) if pag else None
        if pag and not texto: texto = _meta(pag, "og:description")
    if not (datos and datos["ingredientes"] and datos["pasos"]):
        res = ia(e["titulo"] + "\n" + texto, e["url"]) if len(texto) > 60 else None
        if res and res.get("ingredientes") and res.get("pasos"): datos = {**(datos or {}), **{k: v for k, v in res.items() if v not in (None, "", [])}}
    if not (datos and datos.get("ingredientes") and datos.get("pasos")): return None
    datos, _ = adaptar(datos)               # a castellano y medidas españolas
    return {"id": e["url"], "url": e["url"], "title": datos.get("titulo") or e["titulo"], "author": e["autor"], "type": datos.get("tipo") or "", "course": datos.get("plato") or "",
            "sinHorno": bool(datos.get("sin_horno")), "time": datos.get("tiempo") or "", "why": "", "ing": datos["ingredientes"][:60], "steps": datos["pasos"][:60], "note": "", "adaptada": datos.get("adaptada") or "", "original": datos.get("original") or None}

ACT = {}      # espacio -> estado de la última actualización
# ------------------------------------------------------------------ Descubrir por plataformas: lo más visto en YouTube, Instagram y TikTok (sin claves)
UA_PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
EPOCA = {1: "invierno", 2: "carnaval", 3: "primavera", 4: "semana santa", 5: "primavera", 6: "verano", 7: "verano", 8: "verano", 9: "otoño", 10: "otoño", 11: "otoño", 12: "navidad"}

def _num(t):
    """«3.031.695», «1,208», «87», «1.2K», «2,4 M» → número."""
    t = str(t or "").strip().lower().replace("\xa0", " ")
    m = re.match(r"([\d.,]+)\s*(k|mil|m|mill)?", t)
    if not m: return 0
    n, suf = m.group(1), m.group(2)
    if suf:
        n = n.replace(",", ".") if n.count(",") == 1 and "." not in n else n.replace(",", "")
        try: v = float(n)
        except ValueError: return 0
        return int(v * {"k": 1_000, "mil": 1_000, "m": 1_000_000, "mill": 1_000_000}[suf])
    return int(re.sub(r"[.,]", "", n) or 0)

def _web(u, ua=UA_PC, maximo=3_000_000):
    if not u or not url_publica(u): return ""
    try:
        r = urllib.request.build_opener(_SinRedirPrivada).open(urllib.request.Request(u, headers={"User-Agent": ua, "Accept-Language": "es-ES,es;q=0.9", "Cookie": COOKIES}), timeout=20)
        return r.read(maximo).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception: return ""

def _buscador(q):
    """Texto (sin codificar) de una búsqueda en DuckDuckGo HTML. Si el buscador responde con su página anti-robots, no habrá enlaces."""
    return urllib.parse.unquote(_web("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q)))

def _bing(q):
    """Enlaces de resultados de Bing (vienen codificados en base64 dentro de «u=a1…»)."""
    h = _web("https://www.bing.com/search?q=" + urllib.parse.quote(q) + "&setlang=es"); out = []
    for c in re.findall(r"u=a1([A-Za-z0-9_\-]+)", h):
        try: out.append(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)).decode("utf-8", "replace"))
        except Exception: pass
    return "\n".join(out)

def _gemini_busqueda(prompt):
    """Gemini con la herramienta de búsqueda de Google: devuelve (texto, enlaces citados ya resueltos). Solo con clave de IA."""
    if not CLAVE_IA: return "", []
    try:
        r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % MODELO,
            data=json.dumps({"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": CLAVE_IA})
        d = json.load(urllib.request.urlopen(r, timeout=60))["candidates"][0]
        texto = "".join(p.get("text", "") for p in d.get("content", {}).get("parts", []))
        uris = [c.get("web", {}).get("uri", "") for c in d.get("groundingMetadata", {}).get("groundingChunks", [])]
        return texto, [u for u in (_destino_final(x) for x in uris[:15] if x) if u]
    except Exception as e:
        print("[recetas] búsqueda con Gemini:", type(e).__name__, flush=True); return "", []

_CACHE_ENLACES = {}                 # (sitio, consulta) -> (hora, enlaces): evita repetir la misma búsqueda y que el buscador nos limite
def _enlaces_de(sitio, dominio, patron, consultas, n=16, prog=None):
    """Con caché de 6 horas por búsqueda: si ya se hizo, se reutilizan los enlaces (sin volver a molestar al buscador) y solo se consulta lo nuevo."""
    ahora = time.time(); previos, nuevas = [], []
    for q in consultas:
        h = _CACHE_ENLACES.get((sitio, q))
        if h and ahora - h[0] < 6 * 3600: previos += h[1]
        else: nuevas.append(q)
    if previos: _p(prog, "reutilizo %d enlaces de búsquedas recientes…" % len(set(previos)))
    links, motivo = ([], "")
    if nuevas or not previos: links, motivo = _enlaces_de_red(sitio, dominio, patron, nuevas or consultas, n, prog)
    if links:
        for q in (nuevas or consultas): _CACHE_ENLACES[(sitio, q)] = (ahora, list(links))
    for k in [k for k, v in _CACHE_ENLACES.items() if ahora - v[0] > 24 * 3600]: _CACHE_ENLACES.pop(k, None)
    todo = list(dict.fromkeys(links + previos))[:max(n, 24)]
    return todo, ("" if todo else motivo)

def _enlaces_de_red(sitio, dominio, patron, consultas, n=16, prog=None):
    """Enlaces de publicaciones de una plataforma: DuckDuckGo, y si no responde Bing, y si tampoco Gemini con la búsqueda de Google. Devuelve (enlaces, motivo)."""
    corta = [re.sub(r"\s+ingredientes( y preparación)?", "", q).strip() for q in consultas]
    links, motivos = [], []
    for i, q in enumerate(consultas[:2]):
        if i: time.sleep(5)
        _p(prog, "buscando con DuckDuckGo (%d/%d)…" % (i + 1, min(2, len(consultas))))
        l = re.findall(patron, _buscador(sitio + " " + q)); links += l
    if not links: motivos.append("DuckDuckGo no responde")
    if len(set(links)) < 6:
        for q in corta[:2]:
            _p(prog, "probando con Bing…")
            links += re.findall(patron, _bing(sitio + " " + q)); time.sleep(1.5)
        if len(set(links)) < 3: motivos.append("Bing no da resultados")
    if len(set(links)) < 6 and CLAVE_IA:
        _p(prog, "preguntando a Gemini con la búsqueda de Google…")
        texto, uris = _gemini_busqueda("Busca en Google publicaciones concretas de %s con recetas de cocina muy populares sobre: %s. Usa búsquedas como «site:%s %s». Responde solo con las direcciones completas (URL) de las publicaciones, una por línea." % (dominio, corta[0], dominio, corta[0]))
        links += re.findall(patron, texto + "\n" + "\n".join(uris))
        if not re.findall(patron, texto + "\n" + "\n".join(uris)): motivos.append("la búsqueda de Google con Gemini no encontró publicaciones")
    links = list(dict.fromkeys(links))[:n]
    return links, "; ".join(motivos)

def _p(prog, txt):
    if prog:
        try: prog(txt)
        except Exception: pass

def _yt_candidatos(consultas, n=60, prog=None):
    """Vídeos de YouTube para esas búsquedas (una o varias), ordenados por visualizaciones y sin repetir."""
    if isinstance(consultas, str): consultas = [consultas]
    vistos, out, hubo = set(), [], False
    for i, q in enumerate(consultas):
        _p(prog, "buscando «%s» (%d/%d)…" % (q[:38], i + 1, len(consultas)))
        h = _web("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q) + "&sp=CAM%253D"); time.sleep(0.5)
        m = re.search(r"var ytInitialData = (\{.*?\});</script>", h, re.S)
        if not m: continue
        hubo = True
        def rec(o):
            if isinstance(o, dict):
                v = o.get("videoRenderer")
                if v and v.get("videoId") and v["videoId"] not in vistos:
                    vistos.add(v["videoId"])
                    out.append({"url": "https://www.youtube.com/watch?v=" + v["videoId"], "titulo": "".join(x.get("text", "") for x in v.get("title", {}).get("runs", [])), "autor": "".join(x.get("text", "") for x in (v.get("ownerText") or {}).get("runs", [])),
                                "vistas": _num((v.get("viewCountText") or {}).get("simpleText", "")), "foto": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % v["videoId"], "plataforma": "YouTube"})
                for x in o.values(): rec(x)
            elif isinstance(o, list):
                for x in o: rec(x)
        rec(json.loads(m.group(1)))
    if not hubo: raise RuntimeError("YouTube")
    _p(prog, "✓ %d vídeos encontrados" % len(out))
    return sorted(out, key=lambda x: -x["vistas"])[:n]

_RE_CLAVE_YT = re.compile(r"AIza[0-9A-Za-z_\-]{30,}")
def clave_youtube_de(texto):
    """Clave de la API de YouTube a partir de lo que pegue o suba el usuario: la clave sola o un fichero JSON/texto que la contenga. '' si no hay."""
    m = _RE_CLAVE_YT.search(str(texto or "")); return m.group(0) if m else ""

def probar_clave_youtube(clave):
    """Comprueba la clave con una consulta que cuesta 1 unidad de cuota. Devuelve '' si vale o el motivo del fallo."""
    try:
        urllib.request.urlopen(urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=id&id=dQw4w9WgXcQ&key=" + urllib.parse.quote(clave)), timeout=12); return ""
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read().decode("utf-8", "replace"))["error"]["message"]
        except Exception: msg = "error %s" % e.code
        return re.sub(r"<[^>]+>|\s+", " ", msg)[:160]
    except Exception as e: return type(e).__name__

def _yt_candidatos_api(consultas, clave, n=60, prog=None):
    """Vídeos más vistos de YouTube con la API oficial (Data API v3): búsqueda por visualizaciones y detalle (descripción completa y estadísticas) en una sola pasada.
    Cuota: 100 unidades por búsqueda y 1 por lote de detalles (el límite habitual es de 10 000 al día). Lanza RuntimeError si la API falla (cuota, clave…)."""
    def llamar(ruta, **p):
        try: return json.load(urllib.request.urlopen(urllib.request.Request("https://www.googleapis.com/youtube/v3/" + ruta + "?" + urllib.parse.urlencode({**p, "key": clave})), timeout=20))
        except urllib.error.HTTPError as e:
            try: msg = json.loads(e.read().decode("utf-8", "replace"))["error"]["message"]
            except Exception: msg = "error %s" % e.code
            raise RuntimeError(re.sub(r"<[^>]+>|\s+", " ", msg)[:120])
    ids = []
    for i, q in enumerate(consultas):
        _p(prog, "API de YouTube: «%s» (%d/%d)…" % (q[:34], i + 1, len(consultas)))
        d = llamar("search", part="id", type="video", order="viewCount", maxResults=25, q=q, relevanceLanguage="es", regionCode="ES")
        ids += [x["id"]["videoId"] for x in d.get("items", []) if x.get("id", {}).get("videoId") and x["id"]["videoId"] not in ids]
    out = []
    for k in range(0, len(ids), 50):
        d = llamar("videos", part="snippet,statistics", id=",".join(ids[k:k + 50]), maxResults=50)
        for v in d.get("items", []):
            sn, st = v.get("snippet", {}), v.get("statistics", {}); mi = sn.get("thumbnails", {})
            foto = (mi.get("maxres") or mi.get("high") or mi.get("medium") or {}).get("url") or "https://i.ytimg.com/vi/%s/hqdefault.jpg" % v["id"]
            out.append({"url": "https://www.youtube.com/watch?v=" + v["id"], "titulo": sn.get("title", ""), "autor": sn.get("channelTitle", ""), "vistas": int(st.get("viewCount") or 0), "likes": int(st.get("likeCount") or 0),
                        "comentarios": int(st.get("commentCount") or 0), "foto": foto, "desc": sn.get("description", ""), "desc_completa": True, "plataforma": "YouTube"})
    if not out: raise RuntimeError("sin resultados")
    _p(prog, "✓ %d vídeos (API oficial)" % len(out))
    return sorted(out, key=lambda x: -x["vistas"])[:n]

def _yt_descripcion(url):
    h = _web(url); m = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', h)
    try: return json.loads('"' + m.group(1) + '"') if m else ""
    except Exception: return ""

MOTIVOS = {}
def _leer_paginas(links, leer, prog, nombre):
    """Descarga las páginas públicas de las publicaciones de tres en tres (con una pequeña pausa) e informa del avance."""
    from concurrent.futures import ThreadPoolExecutor
    out = []; hechas = [0]
    def una(u):
        time.sleep(0.4); r = leer(u); hechas[0] += 1; _p(prog, "leyendo %s %d de %d (popularidad y texto)…" % (nombre, hechas[0], len(links))); return r
    with ThreadPoolExecutor(max_workers=3) as pool: out = list(pool.map(una, links))
    return [x for x in out if x]

def _ig_candidatos(consultas, n=24, prog=None):
    """Reels y publicaciones de Instagram; la popularidad son los «me gusta» + comentarios que muestra su página pública."""
    links, motivo = _enlaces_de("site:instagram.com/reel", "instagram.com", r"https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:reel|p)/[\w-]+", consultas, n, prog)
    if not links: MOTIVOS["Instagram"] = motivo or "sin resultados"; _p(prog, "✗ " + (motivo or "sin resultados")); raise RuntimeError("Instagram")
    def leer(u):
        p = _web(u.split("?")[0].rstrip("/") + "/", UA)
        d = _meta(p, "og:description"); m = re.search(r"([\d.,KkMm]+)\s+likes?,\s+([\d.,KkMm]+)\s+comments?", d); cap = re.search(r':\s*["“](.+)', d, re.S)
        return {"url": u.split("?")[0], "titulo": titulo_post(p, u) or _meta(p, "og:title"), "autor": autor_de(u, p), "likes": _num(m.group(1)) if m else 0, "comentarios": _num(m.group(2)) if m else 0,
                "desc": cap.group(1).strip(' "”') if cap else "", "foto": _meta(p, "og:image"), "plataforma": "Instagram"}
    out = _leer_paginas(links, leer, prog, "publicación")
    _p(prog, "✓ %d publicaciones" % len(out))
    return sorted(out, key=lambda x: -(x["likes"] + 3 * x["comentarios"]))

def _tt_candidatos(consultas, n=24, prog=None):
    links, motivo = _enlaces_de("site:tiktok.com", "tiktok.com", r"https?://(?:www\.)?tiktok\.com/@[\w.]+/video/\d+", consultas, n, prog)
    if not links: MOTIVOS["TikTok"] = motivo or "sin resultados"; _p(prog, "✗ " + (motivo or "sin resultados")); raise RuntimeError("TikTok")
    def leer(u):
        p = _web(u)
        pc, dg = re.search(r'"playCount":(\d+)', p), re.search(r'"diggCount":(\d+)', p); ds = re.search(r'"desc":"((?:[^"\\]|\\.)*)"', p); cv = re.search(r'"(?:originCover|cover)":"(https:[^"]+)"', p)
        try: desc = json.loads('"' + ds.group(1) + '"') if ds else ""
        except Exception: desc = ""
        return {"url": u, "titulo": desc.split("\n")[0][:90] or "Receta en TikTok", "autor": "@" + re.search(r"tiktok\.com/@([\w.]+)", u).group(1), "vistas": int(pc.group(1)) if pc else 0, "likes": int(dg.group(1)) if dg else 0,
                "desc": desc, "foto": cv.group(1).replace("\\u002F", "/") if cv else "", "plataforma": "TikTok"}
    out = _leer_paginas(links, leer, prog, "vídeo")
    _p(prog, "✓ %d vídeos" % len(out))
    return sorted(out, key=lambda x: -x["vistas"])

TIPOS = {"entrante": "entrante", "primero": "primer plato", "segundo": "segundo plato", "postre": "postre", "carne": "carne", "pescado": "pescado", "marisco": "marisco", "vegetariano": "vegetariana",
         "pasta": "pasta", "arroz": "arroz", "legumbres": "legumbres", "huevos": "huevos", "sopas": "sopa crema", "ensaladas": "ensalada", "sinhorno": "sin horno"}
VARIANTES = ("", "fácil y rápida", "tradicional casera", "para sorprender", "económica", "paso a paso")
def _consultas(inc, tipos, ronda=0):
    """Búsquedas de la ronda indicada: cada ronda añade una variante distinta para encontrar publicaciones nuevas."""
    var = VARIANTES[ronda % len(VARIANTES)]
    return [re.sub(r"\s+", " ", (q + " " + var)).strip() for q in _consultas_base(inc, tipos)]
def _consultas_base(inc, tipos):
    """Búsquedas: las palabras del filtro (o la época del año) combinadas con cada tipo de plato elegido (hasta 4); sin tipos, tres variantes."""
    base = " ".join(inc) if inc else EPOCA.get(time.localtime().tm_mon, "")
    kws = [TIPOS[x] for x in (tipos or []) if x in TIPOS][:4]
    if kws: return [re.sub(r"\s+", " ", "receta %s %s ingredientes" % (base, k)).strip() for k in kws]
    return [re.sub(r"\s+", " ", x).strip() for x in ("receta " + base + " ingredientes y preparación", base + " recetas caseras ingredientes", "receta " + base + " paso a paso ingredientes")]

# ---- lector de recetas sin IA: busca «Ingredientes» y «Preparación» en descripciones y pies de vídeo
_CAB_PRE = r"preparaci[oó]n|elaboraci[oó]n|pasos?|procedimiento|instrucciones|modo de (?:hacer|preparaci[oó]n)|c[oó]mo (?:se )?hac(?:er|e)|manos a la obra|receta"
_FIN = re.compile(r"^(?:#|https?://|www\.)|suscr[ií]b|s[ií]gueme|siguenos|s[ií]guenos|guarda (?:este|esta|el)|comparte|dale (?:a )?like|etiqueta a|redes sociales|instagram|tiktok|colabora|enlaces|m[aá]s recetas|music|m[uú]sica|copyright|todos los derechos|s[ií]gueme|follow|subscribe|\bmi (?:libro|canal|web)\b|@\w+", re.I)
def _limpia(l): return re.sub(r"^\d+\s*[.)\-–]\s+", "", re.sub(r"^[\W_]+", "", l.strip())).strip(" -–")
def _en_pasos(txt):
    pasos = [x for x in (re.sub(r"\s*#\w+", "", _limpia(l)).strip() for l in txt) if x]
    if len(pasos) == 1 and re.search(r"[.!?]\s+\S", pasos[0]): pasos = [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=\S)", pasos[0]) if x.strip()]
    return [x[:600] for x in pasos][:40]
def lista_valida(ing, pasos):
    """Rechaza lo que no es una receta escrita: listas de palabras clave («pizza | papa | …»), hashtags o frases sueltas del título."""
    return A.lista_valida(ing, pasos)
def extraer_basico(texto):
    """(ingredientes, pasos) si el texto trae una sección «Ingredientes» y otra de preparación con contenido; si no, None. No inventa nada: solo recorta lo que está escrito."""
    texto = html.unescape(texto or "").replace("\r", "")
    L = texto.split("\n")
    cab = lambda l, pat: re.match(r"^[\W_]*(?:%s)\b(?:[^:\n]{0,40}:)?\s*(.*)$" % pat, l.strip(), re.I)
    resto = lambda l, pat: (lambda m: m.group(1) if m and ":" in l[:m.start(1)] else "")(cab(l, pat))
    ii = next((k for k, l in enumerate(L) if cab(l, r"ingredientes?") and len(l.strip()) < 140), None)
    ip = next((k for k in range(ii + 1, len(L)) if cab(L[k], _CAB_PRE) and len(L[k].strip()) < 140), None) if ii is not None else None
    if ii is not None and ip is not None:
        r0 = resto(L[ii], r"ingredientes?")
        ing = ([r0] if r0 else []) + L[ii + 1:ip]
        ing = [x for x in (_limpia(l) for l in ing) if x and not _FIN.search(x)]
        if len(ing) == 1 and re.search(r"[,;]", ing[0]): ing = [x.strip() for x in re.split(r"[,;]", ing[0]) if x.strip()]
        pr = resto(L[ip], _CAB_PRE); cuerpo = [pr] if pr else []
        for l in L[ip + 1:]:
            if _FIN.search(l.strip()): break
            cuerpo.append(l)
        pasos = _en_pasos(cuerpo); ing = [x[:160] for x in ing][:40]
        if lista_valida(ing, pasos): return ing, pasos
    m = re.search(r"ingredientes?\s*[:\-]?\s*(?P<ing>.{10,900}?)[\s.]*(?:%s)\s*[:\-]?\s*(?P<pas>.{20,2500})" % _CAB_PRE, re.sub(r"[ \t]*\n+[ \t]*", " \n ", texto).strip(), re.I | re.S)   # todo en una línea (pies de Instagram)
    if m:
        ing = [x.strip(" .") for x in re.split(r"[,;\n]", m.group("ing")) if x.strip(" .")]
        cuerpo = re.split(r"\s#|https?://|suscr[ií]b|s[ií]gueme|@\w+", m.group("pas"), 1, flags=re.I)[0]
        pasos = _en_pasos(cuerpo.split("\n"))
        if lista_valida(ing, pasos): return [x[:160] for x in ing][:40], pasos
    return None

def solo_ingredientes(texto):
    """Lista de ingredientes cuando el texto trae la sección «Ingredientes» pero no los pasos (muy habitual en los pies de Instagram). None si no hay al menos dos."""
    L = html.unescape(texto or "").replace("\r", "").split("\n")
    ii = next((k for k, l in enumerate(L) if re.match(r"^[\W_]*ingredientes?\b", l.strip(), re.I) and len(l.strip()) < 140), None)
    if ii is None: return None
    ing = []; r0 = re.sub(r"^[\W_]*ingredientes?[^:\n]{0,40}:?\s*", "", L[ii].strip(), flags=re.I)
    if r0: ing.append(r0)
    for l in L[ii + 1:]:
        t = l.strip()
        if not t:
            if ing: break
            continue
        if _FIN.search(t) or re.match(r"^[\W_]*(?:%s)\b" % _CAB_PRE, t, re.I): break
        ing.append(t)
    ing = [x[:160] for x in (_limpia(l) for l in ing) if x][:40]
    if len(ing) == 1 and re.search(r"[,;]", ing[0]): ing = [x.strip() for x in re.split(r"[,;]", ing[0]) if x.strip()]
    return ing if len(ing) >= 2 and not any(x.count("|") >= 2 for x in ing) else None

# ---- foto representativa del plato
def _gemini_vision(prompt, imagenes):
    """Gemini con imágenes (lista de bytes JPEG/PNG/WebP); devuelve el JSON de la respuesta o None."""
    if not CLAVE_IA or not imagenes: return None
    partes = [{"text": prompt}] + [{"inline_data": {"mime_type": A._tipo_imagen(b)[1] or "image/jpeg", "data": base64.b64encode(b).decode()}} for b in imagenes]
    try:
        r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % MODELO,
            data=json.dumps({"contents": [{"parts": partes}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": CLAVE_IA})
        d = json.loads(json.load(urllib.request.urlopen(r, timeout=60))["candidates"][0]["content"]["parts"][0]["text"]); return d if isinstance(d, dict) else None
    except Exception as e:
        print("[recetas] visión:", type(e).__name__, flush=True); return None

def _gemini_video(prompt, url):
    """Gemini con un vídeo de YouTube como entrada (enlace público; función en vista previa de la API). Devuelve el JSON de la respuesta o None."""
    if not CLAVE_IA: return None
    try:
        r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % MODELO,
            data=json.dumps({"contents": [{"parts": [{"text": prompt}, {"file_data": {"file_uri": url}}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": CLAVE_IA})
        d = json.loads(json.load(urllib.request.urlopen(r, timeout=240))["candidates"][0]["content"]["parts"][0]["text"]); return d if isinstance(d, dict) else None
    except Exception as e:
        print("[recetas] vídeo:", type(e).__name__, str(e)[:100], flush=True); return None

def transcribir_video(rid, email):
    """Receta de un vídeo de YouTube que no la trae escrita: Gemini lo ve y lo escucha y rellena ingredientes y pasos. Solo lo que se dice o se ve; queda marcada como transcrita para revisarla."""
    r = A.obtener(rid, email)
    if not r: raise ValueError("no existe")
    if not re.search(r"youtube\.com|youtu\.be", r.get("url") or "", re.I): raise ValueError("Solo se pueden transcribir vídeos de YouTube")
    if not CLAVE_IA: raise ValueError("La IA no está activada en el servidor")
    d = _gemini_video("Mira y escucha este vídeo de cocina y escribe su receta EN ESPAÑOL. Usa SOLO lo que se dice o se ve en el vídeo (voz, texto en pantalla, subtítulos); no inventes ingredientes, cantidades ni pasos. "
                      "Si una cantidad no se dice, no la pongas. Si el vídeo no es una receta, deja ingredientes y pasos vacíos. Responde solo JSON con: titulo (nombre del plato), ingredientes (lista, una línea por ingrediente), pasos (lista, uno por paso), "
                      "tiempo (texto breve o vacío), raciones (texto o vacío), notas (aclaraciones útiles o vacío).", r["url"])
    ing = [str(x).strip() for x in (d or {}).get("ingredientes") or [] if str(x).strip()]; pasos = [str(x).strip() for x in (d or {}).get("pasos") or [] if str(x).strip()]
    if not (ing and pasos): raise ValueError("No he podido sacar la receta del vídeo (puede ser privado, sin voz o no ser una receta). Inténtalo de nuevo más tarde")
    nota = "Transcrita del vídeo con IA: conviene revisar las cantidades y los pasos." + ("\n" + str(d.get("notas")) if d.get("notas") else "")
    c = A.con()
    c.execute("UPDATE recetas SET ingredientes=?, pasos=?, estado='guardada', notas=?, tiempo=CASE WHEN COALESCE(tiempo,'')='' THEN ? ELSE tiempo END, raciones=CASE WHEN COALESCE(raciones,'')='' THEN ? ELSE raciones END, trad_intento=0 WHERE id=?",
              (json.dumps(ing[:60], ensure_ascii=False), json.dumps(pasos[:60], ensure_ascii=False), (str(r.get("notas") or "") + ("\n" if r.get("notas") else "") + nota)[:2000], str(d.get("tiempo") or "")[:100], str(d.get("raciones") or "")[:100], int(rid)))
    return A.obtener(rid, email)

def _url_video_directo(url):
    """Dirección del fichero de vídeo de un reel de Instagram o un TikTok público (si la red la deja ver sin sesión), o ''."""
    u = url or ""; paginas = []
    mi = re.search(r"instagram\.com/(?:[\w.]+/)?(reels?|p|tv)/([\w-]+)", u, re.I)
    if mi: paginas.append("https://www.instagram.com/%s/%s/embed/captioned/" % ("reel" if mi.group(1).lower().startswith("reel") else mi.group(1).lower(), mi.group(2)))
    if "tiktok.com" in u.lower(): paginas.append(u)
    for pg in paginas:
        h = descargar(pg) or ""
        for pat in (r'"video_url"\s*:\s*"([^"]+)"', r'"playAddr"\s*:\s*"([^"]+)"', r'<meta[^>]+property="og:video(?::secure_url)?"[^>]+content="([^"]+)"', r'<source[^>]+src="([^"]+\.mp4[^"]*)"'):
            x = re.search(pat, h)
            if x:
                v = html.unescape(x.group(1)).replace("\\u0026", "&").replace("\\u002F", "/").replace("\\/", "/")
                if v.startswith("http"): return v
    return ""

def _descargar_video(u, maximo=60_000_000):
    if not u or not url_publica(u): return b""
    try:
        r = urllib.request.build_opener(_SinRedirPrivada).open(urllib.request.Request(u, headers={"User-Agent": UA, "Referer": "https://www.instagram.com/"}), timeout=30)
        if "video" not in (r.headers.get("Content-Type") or "video"): return b""
        d = r.read(maximo + 1); return d if len(d) <= maximo else b""
    except Exception: return b""

def _descargar_video_ytdlp(url, maximo=60_000_000):
    """Descarga el vídeo (calidad baja, con audio, hasta ~60 MB) con yt-dlp: TikTok e Instagram públicos. Devuelve los bytes o b'' si no se puede (p. ej. Instagram pide iniciar sesión)."""
    import shutil, subprocess, sys, tempfile
    if not url_publica(url): return b""
    carpeta = tempfile.mkdtemp(prefix="video-", dir="/tmp")
    try:
        subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings", "--quiet", "-f", "worst[ext=mp4]/worst", "--max-filesize", str(maximo), "--socket-timeout", "20", "-o", carpeta + "/v.%(ext)s", url],
                       capture_output=True, timeout=150, env={"HOME": carpeta, "PATH": os.environ.get("PATH", "")})
        for f in os.listdir(carpeta):
            if f.startswith("v.") and not f.endswith((".part", ".ytdl")):
                d = open(os.path.join(carpeta, f), "rb").read(maximo + 1)
                return d if len(d) <= maximo else b""
    except Exception as e:
        print("[recetas] yt-dlp:", type(e).__name__, flush=True)
    finally: shutil.rmtree(carpeta, ignore_errors=True)
    return b""

def _gemini_video_bytes(prompt, datos):
    """Gemini con un vídeo subido a su API de ficheros (admite vídeos grandes; se borra al terminar). Devuelve el JSON de la respuesta o None."""
    if not CLAVE_IA: return None
    import time as _t
    base = "https://generativelanguage.googleapis.com"; cab = {"x-goog-api-key": CLAVE_IA}; nombre = ""
    try:
        r = urllib.request.Request(base + "/upload/v1beta/files", data=json.dumps({"file": {"display_name": "receta"}}).encode(), method="POST",
            headers=dict(cab, **{"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start", "X-Goog-Upload-Header-Content-Length": str(len(datos)), "X-Goog-Upload-Header-Content-Type": "video/mp4", "Content-Type": "application/json"}))
        destino = urllib.request.urlopen(r, timeout=60).headers["X-Goog-Upload-URL"]
        r = urllib.request.Request(destino, data=datos, method="POST", headers={"Content-Length": str(len(datos)), "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"})
        f = json.load(urllib.request.urlopen(r, timeout=300))["file"]; nombre = f["name"]
        for _ in range(45):                                          # el vídeo se procesa unos segundos antes de poder usarse
            if f.get("state") == "ACTIVE": break
            if f.get("state") == "FAILED": raise ValueError("Gemini no pudo procesar el vídeo")
            _t.sleep(4); f = json.load(urllib.request.urlopen(urllib.request.Request(base + "/v1beta/" + nombre, headers=cab), timeout=30))
        else: raise ValueError("el vídeo tarda demasiado en procesarse")
        r = urllib.request.Request(base + "/v1beta/models/%s:generateContent" % MODELO,
            data=json.dumps({"contents": [{"parts": [{"file_data": {"mime_type": "video/mp4", "file_uri": f["uri"]}}, {"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode(),
            headers=dict(cab, **{"Content-Type": "application/json"}))
        d = json.loads(json.load(urllib.request.urlopen(r, timeout=300))["candidates"][0]["content"]["parts"][0]["text"]); return d if isinstance(d, dict) else None
    except Exception as e:
        print("[recetas] vídeo (fichero):", type(e).__name__, str(e)[:160], flush=True); return None
    finally:
        if nombre:
            try: urllib.request.urlopen(urllib.request.Request(base + "/v1beta/" + nombre, method="DELETE", headers=cab), timeout=20)
            except Exception: pass

SECCIONES = {"ingredientes": "los INGREDIENTES (todos, cada uno con su cantidad y unidad cuando se diga o se vea, en una línea cada uno)",
             "pasos": "los PASOS de preparación (completos y ordenados, con tiempos, temperaturas, velocidades, tamaños de corte, puntos de cocción y trucos que se digan o se vean)"}

def analizar_video(rid, email, seccion):
    """Receta ya guardada de un vídeo (YouTube, Instagram o TikTok): la IA ve y escucha el vídeo y redacta con más detalle UN apartado («ingredientes» o «pasos»), de forma independiente del otro.
    Solo lo que se dice o se ve. Deja el resultado como propuesta de ese apartado (columna «propuesta») sin tocar la receta; se aplica con guardar_propuesta()."""
    if seccion not in SECCIONES: raise ValueError("apartado desconocido")
    r = A.obtener(rid, email)
    if not r: raise ValueError("no existe")
    if not CLAVE_IA: raise ValueError("La IA no está activada en el servidor")
    url = r.get("url") or ""
    yt = bool(re.search(r"youtube\.com|youtu\.be", url, re.I))
    if not (yt or re.search(r"instagram\.com|tiktok\.com", url, re.I)): raise ValueError("Solo se pueden analizar vídeos de YouTube, Instagram o TikTok")
    actual = "Receta actual (puede estar incompleta o resumida):\nIngredientes:\n" + "\n".join(r.get("ingredientes") or []) + "\nPasos:\n" + "\n".join(r.get("pasos") or [])
    prompt = ("Mira y escucha este vídeo de cocina y redacta EN ESPAÑOL, con el máximo detalle útil, SOLO " + SECCIONES[seccion] + ". "
              "Usa SOLO lo que se dice o se ve en el vídeo (voz, texto en pantalla, subtítulos); no inventes ingredientes, cantidades ni pasos; si una cantidad no se dice, no la pongas. "
              "Puedes apoyarte en la receta actual, pero corrígela y complétala con el vídeo. Responde solo JSON con: " + seccion + " (lista de textos), tiempo (texto breve o vacío), raciones (texto o vacío), notas (aclaraciones útiles o vacío).\n\n" + actual)
    if yt: d = _gemini_video(prompt, url)
    else:
        datos = _descargar_video_ytdlp(url)
        if not datos:
            v = _url_video_directo(url); datos = _descargar_video(v) if v else b""
        if not datos: raise ValueError("No he podido descargar el vídeo: Instagram suele exigir iniciar sesión para bajarlo (TikTok y YouTube sí se pueden), o el vídeo pesa más de 60 MB")
        d = _gemini_video_bytes(prompt, datos)
    lista = [str(x).strip() for x in (d or {}).get(seccion) or [] if str(x).strip()]
    if not lista: raise ValueError("La IA no ha sacado %s del vídeo (puede ser privado, sin voz o no ser una receta). Inténtalo de nuevo más tarde" % ("los ingredientes" if seccion == "ingredientes" else "los pasos"))
    try: prop = json.loads(r.get("propuesta") or "{}") or {}
    except Exception: prop = {}
    prop[seccion] = {"lista": lista[:80], "tiempo": str(d.get("tiempo") or "")[:100], "raciones": str(d.get("raciones") or "")[:100], "notas": str(d.get("notas") or "")[:1000]}
    A.con().execute("UPDATE recetas SET propuesta=? WHERE id=?", (json.dumps(prop, ensure_ascii=False), int(rid)))      # la receta no cambia hasta que Miki la guarde
    return A.obtener(rid, email)

def _json_col(r, col):
    try: return json.loads(r.get(col) or "{}") or {}
    except Exception: return {}

def guardar_propuesta(rid, email, seccion):
    """Aplica la propuesta de un apartado: guarda la versión actual de ese apartado en «previa» (para poder volver) y la sustituye."""
    if seccion not in SECCIONES: raise ValueError("apartado desconocido")
    r = A.obtener(rid, email)
    if not r: raise ValueError("no existe")
    prop = _json_col(r, "propuesta"); p = prop.pop(seccion, None)
    if not p: raise ValueError("No hay propuesta que guardar")
    if isinstance(p, list): p = {"lista": p}          # formato anterior
    previa = _json_col(r, "previa")
    if not isinstance(previa.get("notas"), dict): previa["notas"] = {}
    previa[seccion] = r.get(seccion) or []; previa.setdefault("notas", {})[seccion] = r.get("notas") or ""
    nota = "%s detallados con IA a partir del vídeo: conviene revisar las cantidades y los pasos." % ("Ingredientes" if seccion == "ingredientes" else "Pasos") + ("\n" + p["notas"] if p.get("notas") else "")
    A.con().execute("UPDATE recetas SET previa=?, propuesta=?, %s=?, estado='guardada', notas=?, tiempo=CASE WHEN COALESCE(tiempo,'')='' THEN ? ELSE tiempo END, raciones=CASE WHEN COALESCE(raciones,'')='' THEN ? ELSE raciones END WHERE id=?" % seccion,
                    (json.dumps(previa, ensure_ascii=False), json.dumps(prop, ensure_ascii=False) if prop else "", json.dumps(p["lista"], ensure_ascii=False), (str(r.get("notas") or "") + ("\n" if r.get("notas") else "") + nota)[:2000], p.get("tiempo") or "", p.get("raciones") or "", int(rid)))
    return A.obtener(rid, email)

def descartar_propuesta(rid, email, seccion):
    r = A.obtener(rid, email)
    if not r: raise ValueError("no existe")
    prop = _json_col(r, "propuesta"); prop.pop(seccion, None)
    A.con().execute("UPDATE recetas SET propuesta=? WHERE id=?", (json.dumps(prop, ensure_ascii=False) if prop else "", int(rid)))
    return A.obtener(rid, email)

def restaurar_previa(rid, email, seccion):
    """Vuelve a la versión anterior de un apartado (la que había antes de guardar la propuesta de la IA)."""
    r = A.obtener(rid, email)
    if not r: raise ValueError("no existe")
    previa = _json_col(r, "previa")
    if seccion not in SECCIONES or seccion not in previa: raise ValueError("No hay versión anterior")
    lista = previa.pop(seccion); notas = previa.get("notas") if isinstance(previa.get("notas"), dict) else {}; nt = notas.pop(seccion, r.get("notas") or "")
    if not any(k in previa for k in SECCIONES): previa = {}
    A.con().execute("UPDATE recetas SET %s=?, notas=?, previa=? WHERE id=?" % seccion, (json.dumps(lista, ensure_ascii=False), str(nt)[:2000], json.dumps(previa, ensure_ascii=False) if previa else "", int(rid)))
    return A.obtener(rid, email)

def importar_fotos(imagenes, email):
    """Receta a partir de una o varias fotos o capturas (libro, tele, historia de Instagram…): Gemini con visión lee lo que se ve, sin inventar. Devuelve (receta, mensaje)."""
    if not CLAVE_IA: raise ValueError("La IA no está activada en el servidor")
    if not imagenes: raise ValueError("falta la imagen")
    d = _gemini_vision("Eres un lector de recetas de cocina. En las imágenes (fotos de un libro o revista, capturas de pantalla, historias de redes sociales…) lee la receta y devuélvela EN ESPAÑOL. Usa SOLO lo que se ve o se lee; no inventes ingredientes, cantidades ni pasos. "
                       "Si no hay una receta legible, deja ingredientes y pasos vacíos. Responde solo JSON con las claves: titulo (nombre del plato), ingredientes (lista, una línea por ingrediente con su cantidad), pasos (lista de pasos), tiempo (texto breve como «45 min» o vacío), raciones (texto o vacío), "
                       'tipo ("dulce"|"salado"|""), plato ("entrante"|"primero"|"segundo"|"postre"|""), sin_horno (true/false), notas (texto o vacío).', imagenes[:4])
    if not d: raise ValueError("La IA no ha podido leer la imagen ahora; inténtalo de nuevo en un momento")
    ing = [str(x).strip() for x in d.get("ingredientes") or [] if str(x).strip()]; pasos = [str(x).strip() for x in d.get("pasos") or [] if str(x).strip()]
    if not ing and not pasos: raise ValueError("No he encontrado ninguna receta legible en la imagen")
    nuevo = {"titulo": str(d.get("titulo") or "Receta de una foto")[:200], "plataforma": "Foto", "tiempo": str(d.get("tiempo") or "")[:100], "raciones": str(d.get("raciones") or "")[:100], "ingredientes": ing, "pasos": pasos,
             "tipo": d.get("tipo") if d.get("tipo") in ("dulce", "salado") else "", "plato": d.get("plato") if d.get("plato") in ("entrante", "primero", "segundo", "postre") else "", "sin_horno": bool(d.get("sin_horno")), "notas": str(d.get("notas") or "")}
    ok = bool(ing and pasos); adaptada = False
    if ok: nuevo, adaptada = adaptar(nuevo)
    nuevo["estado"] = "guardada" if ok else "borrador"
    r, creada = A.crear(nuevo, email)
    A.guardar_imagen(r["id"], imagenes[0])
    if ok: A.marcar_traduccion(r["id"], 9)
    return r, ("Receta guardada desde la foto" + (" y traducida al castellano" if adaptada else "") + ". Revísala: la ha leído una IA." if ok else "Guardada como borrador: solo se ha podido leer una parte (faltan ingredientes o pasos). Revísala o complétala con Editar.")

def refinar_foto(did, email):
    """Elige la mejor foto del plato terminado para una propuesta de Descubrir: en YouTube, entre la miniatura en máxima calidad y tres fotogramas del vídeo; con IA, la que mejor enseña el plato
    (sin personas en primer plano ni texto encima). Se hace una sola vez, al abrir la propuesta. Devuelve la ruta de la foto o ''."""
    d = A.descubrir_datos(did, email)
    if not d or d.get("foto_ok"): return (d or {}).get("foto", "")
    cands = []
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{6,})", d.get("url") or "")
    if m:
        v = m.group(1)
        for nombre in ("maxresdefault", "hqdefault", "sd1", "sd2", "sd3"):                 # portada en máxima calidad y tres fotogramas del vídeo (25 %, 50 % y 75 %)
            if nombre == "hqdefault" and cands and cands[0][0] == "maxresdefault": continue
            b = descargar_bytes("https://i.ytimg.com/vi/%s/%s.jpg" % (v, nombre))
            if b and len(b) > 4000: cands.append((nombre, b))
    elif (d.get("foto") or "").startswith("/dimg/"):
        b, _ = A.leer_foto_descubrir(d["foto"].rsplit("/", 1)[1])
        if b: cands.append(("portada", b))
    if not cands: return d.get("foto", "")
    elegida = cands[0][1]
    if CLAVE_IA and len(cands) > 1:
        r = _gemini_vision("Estas %d imágenes son fotogramas y portadas de un vídeo de cocina titulado «%s». Elige la que mejor muestra el PLATO TERMINADO o apetecible (nítida, sin personas en primer plano ni texto superpuesto). Responde solo JSON: {\"mejor\": número de la imagen empezando en 1}." % (len(cands), (d.get("title") or "")[:80]), [b for _, b in cands[:4]])
        try: elegida = cands[max(0, min(len(cands[:4]) - 1, int(r["mejor"]) - 1))][1]
        except Exception: pass
    h = A.guardar_foto_descubrir((d.get("url") or d.get("id") or "") + "#hq", elegida)
    if h: A.descubrir_actualizar(did, email, {"foto": "/dimg/" + h, "foto_ok": True}); return "/dimg/" + h
    return d.get("foto", "")

COCINA = re.compile(r"receta|cocin|ingrediente|prepar|casero|casera|paso a paso|f[aá]cil|r[aá]pid|aperitivo|entrante|postre|tarta|pastel|men[uú]|canap[eé]|plato|salsa|horno|sart[eé]n|thermomix|airfryer|freidora|guiso|croqueta|bizcocho|galleta|ensalada", re.I)
def parece_receta(c):
    """Descarta lo que gana la búsqueda por visualizaciones sin ser una receta (canciones, vídeos virales…): el título o el texto deben hablar de cocina."""
    return bool(COCINA.search((c.get("titulo") or "") + " " + (c.get("desc") or "")[:600]))

def _propuesta_social(c):
    """Propuesta de Descubrir a partir de una publicación, SOLO con receta escrita (ingredientes y pasos): la lee la IA (Gemini) y, si no, el lector básico de «Ingredientes / Preparación».
    Devuelve None si no trae receta."""
    desc = c.get("desc") or ""
    if c["plataforma"] == "YouTube" and not c.get("desc_completa"): desc = _yt_descripcion(c["url"]) or desc
    e = {"titulo": c["titulo"], "url": c["url"], "desc": desc, "autor": c["autor"]}
    d = _receta_de_entrada(e) if (CLAVE_IA and len(desc) > 60) else None
    if d and not lista_valida(d.get("ing") or [], d.get("steps") or []): d = None
    if not d:
        b = extraer_basico(desc)
        if not b: return None
        datos, _ = adaptar({"titulo": c["titulo"], "ingredientes": b[0], "pasos": b[1]})
        d = {"title": datos.get("titulo") or c["titulo"], "type": "", "course": "", "sinHorno": False, "time": "", "ing": datos["ingredientes"], "steps": datos["pasos"], "adaptada": datos.get("adaptada") or "", "original": datos.get("original")}
    titulo = re.sub(r"\s+", " ", re.sub(r"[?¿!¡]{2,}|#\w+", "", d.get("title") or c["titulo"] or "")).strip(" -–|·") or "Receta de " + c["plataforma"]
    base = {"id": c["url"], "url": c["url"], "title": titulo[:120], "author": c["autor"], "plataforma": c["plataforma"],
            "stats": {k: c[k] for k in ("vistas", "likes", "comentarios") if c.get(k)}, "type": "", "course": "", "sinHorno": False, "time": "", "why": "", "ing": [], "steps": [], "note": ""}
    base.update({k: d[k] for k in ("type", "course", "sinHorno", "time", "ing", "steps", "adaptada", "original") if k in d and d[k] not in (None, "")})
    f = c.get("foto") or ""
    if f and c["plataforma"] == "YouTube": base["foto"] = f
    elif f:                  # las miniaturas de Instagram y TikTok caducan: se guardan en el servidor
        h = A.guardar_foto_descubrir(c["url"], descargar_bytes(f))
        f = ("/dimg/" + h) if h else ""
        if f: base["foto"] = f
    if not base.get("foto"):
        for cf in candidatos_foto(c["url"]):
            b = descargar_bytes(cf)
            if b and len(b) > 3000:
                h = A.guardar_foto_descubrir(c["url"] + "#p", b)
                if h: base["foto"] = "/dimg/" + h; break
    return base

def _terminos(palabras):
    """Palabras de filtro: separadas por comas (o por espacios si no hay comas); las que empiezan por «-» se excluyen. Sin tildes ni mayúsculas."""
    palabras = palabras or ""
    trozos = re.split(r"[,;\n]+", palabras) if re.search(r"[,;\n]", palabras) else re.split(r"\s+", palabras)
    inc, exc = [], []
    for x in trozos:
        x = x.strip()
        if x: (exc if x.startswith("-") else inc).append(A._n(x.lstrip("-").strip()))
    return [k for k in inc if k], [k for k in exc if k]
def _coincide(texto, inc, exc):
    n = A._n(texto)
    return (not inc or any(k in n for k in inc)) and not any(k in n for k in exc)

OBJETIVO = 30
def actualizar(email, palabras="", plataformas=None, tipos=None, yt_clave=""):
    """Busca en YouTube, Instagram y TikTok las publicaciones de recetas con más visualizaciones (con las palabras del filtro y los tipos de plato elegidos o, sin ellos, la época del año) y añade a
    Descubrir hasta 30 propuestas nuevas CON RECETA ESCRITA (ingredientes y pasos: los lee la IA o, si no hay, el lector básico), que no estén ya guardadas ni vistas y repartidas entre las
    plataformas; además lee las fuentes propias del espacio, si las hay. Publica su progreso (fase, leídas, nuevas). Solo se ejecuta cuando el usuario lo pide; 1 minuto de espera entre búsquedas."""
    esp = A.espacio(email); amb = A.amb(email); est = ACT.get(amb, {}); inc, exc = _terminos(palabras)
    plat = [p for p in (plataformas or ["youtube", "instagram", "tiktok"]) if p in ("youtube", "instagram", "tiktok")] or ["youtube", "instagram", "tiktok"]
    tipos = [x for x in (tipos or []) if x in TIPOS]
    if est.get("corre"): return {"estado": "en_curso"}
    if est.get("fin") and time.time() - est["fin"] < 60: return {"estado": "espera", "minutos": 1}
    ACT[amb] = {"corre": True, "nuevas": 0, "revisadas": 0, "coinciden": 0, "fallos": [], "por": {}, "fase": "Preparando la búsqueda…", "objetivo": OBJETIVO, "leidas": 0, "total": 0, "descartadas": 0}
    def fase(**k): ACT[amb].update(k)
    def trabajo():
        n = rev = coin = desc = 0; fallos = []; por_plat = {}; t0 = time.time()
        try:
            def ronda(qs):
                nonlocal n, rev, coin, desc, fallos
                listas = {}
                from concurrent.futures import ThreadPoolExecutor
                def yt(qs, prog=None):                       # con clave de la API oficial (la del usuario o YOUTUBE_API_KEY del servidor); si falla (cuota, clave…) se lee la web como siempre
                    k = yt_clave or os.environ.get("YOUTUBE_API_KEY", "")
                    if k:
                        try: return _yt_candidatos_api(qs, k, prog=prog)
                        except Exception as x: _p(prog, "⚠ API de YouTube (%s): leo su web" % str(x)[:60])
                    return _yt_candidatos(qs, prog=prog)
                activas = [(nombre, fn, et) for nombre, fn, et in (("youtube", yt, "YouTube"), ("instagram", _ig_candidatos, "Instagram"), ("tiktok", _tt_candidatos, "TikTok")) if nombre in plat]
                fase(fase="Buscando en %s a la vez…" % ", ".join(et for _, _, et in activas), plat={et: "empezando…" for _, _, et in activas})
                def buscar(par):
                    nombre, fn, et = par
                    try: return nombre, et, fn(qs, prog=lambda txt, et=et: ACT[amb]["plat"].__setitem__(et, txt)), None
                    except Exception as x: print("[recetas] descubrir", nombre, type(x).__name__, flush=True); return nombre, et, [], x
                with ThreadPoolExecutor(max_workers=3) as pool: resultados = list(pool.map(buscar, activas))
                for nombre, et, cands, err in resultados:
                    if err: fallos.append(et); continue
                    libres = []
                    for c in cands:
                        if A.vista(esp, amb, c["url"]): continue
                        rev += 1
                        if exc and not _coincide(c["titulo"] + " " + (c.get("desc") or ""), [], exc): continue
                        if not parece_receta(c): A.marcar_vista(amb, c["url"]); continue
                        if A.repetida(esp, amb, c["url"], c["autor"], c["titulo"]): A.marcar_vista(amb, c["url"]); continue
                        libres.append(c)
                    listas[nombre] = libres
                orden = []                                                   # reparto por turnos entre plataformas; lo que no aporta una lo ocupan las otras
                while any(listas.values()) and len(orden) < 100:
                    for nombre in list(listas):
                        if listas[nombre]: orden.append(listas[nombre].pop(0))
                coin += len(orden); fase(fase="Leyendo las recetas (ingredientes y pasos)…", total=len(orden), leidas=0)
                def una(c):
                    ACT[amb]["detalle"] = "%s · %s" % (c["plataforma"], (c["titulo"] or "")[:48])
                    try: return c, _propuesta_social(c)
                    except Exception as x: print("[recetas] propuesta", type(x).__name__, flush=True); return c, None
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=2 if CLAVE_IA else 4) as pool:
                    for k in range(0, len(orden), 8):                        # por tandas de 8, hasta reunir 30 con receta completa
                        if n >= OBJETIVO: break
                        for c, d in pool.map(una, orden[k:k + 8]):
                            ACT[amb]["leidas"] += 1
                            if n >= OBJETIVO: continue
                            A.marcar_vista(amb, c["url"])
                            if not d: desc += 1; ACT[amb]["descartadas"] = desc; continue         # sin receta escrita: no se propone
                            if not A.repetida(esp, amb, c["url"], d["author"], d["title"]):
                                A.descubrir_nuevo(amb, c["url"], d); n += 1; por_plat[c["plataforma"]] = por_plat.get(c["plataforma"], 0) + 1; ACT[amb]["nuevas"] = n; ACT[amb]["por"] = dict(por_plat)

            for r in range(4):                                       # hasta 4 rondas con variantes de búsqueda, hasta reunir el objetivo (o 8 minutos)
                if n >= OBJETIVO or time.time() - t0 > 480: break
                fase(fase="Buscando (ronda %d)…" % (r + 1) if r else ACT[amb].get("fase", ""))
                ronda(_consultas(inc, tipos, r))
            if A.fuentes(email): fase(fase="Leyendo tus fuentes propias…")
            for f in A.fuentes(email):                  # fuentes propias (opcionales): canales y blogs que el usuario haya añadido
                for e in leer_feed(_get(f["feed"]))[1][:(30 if (inc or exc) else 8)]:
                    if A.vista(esp, amb, e["url"]): continue
                    rev += 1
                    if (inc or exc) and not _coincide(e["titulo"] + " " + re.sub(r"<[^>]+>", " ", html.unescape(e["desc"])), inc, exc): continue
                    coin += 1; A.marcar_vista(amb, e["url"])
                    if A.repetida(esp, amb, e["url"], e["autor"], e["titulo"]): continue
                    d = _receta_de_entrada(e)
                    if d and not A.repetida(esp, amb, e["url"], d["author"], d["title"]): A.descubrir_nuevo(amb, e["url"], d); n += 1; por_plat["Fuentes propias"] = por_plat.get("Fuentes propias", 0) + 1
        except Exception as x: print("[recetas] actualizar:", type(x).__name__, str(x)[:80], flush=True)
        fallos = sorted(set(fallos)); ACT[amb] = {"corre": False, "nuevas": n, "revisadas": rev, "coinciden": coin, "fallos": fallos, "motivos": {k: MOTIVOS.get(k, "") for k in fallos}, "por": por_plat, "descartadas": desc, "objetivo": OBJETIVO, "fin": time.time()}
    threading.Thread(target=trabajo, daemon=True).start(); return {"estado": "iniciado"}
def estado_actualizacion(email): return ACT.get(A.amb(email), {"corre": False, "nuevas": 0})
