#!/usr/bin/env python3
"""Almacén de «Recetas» (SQLite en DATA_DIR). Los datos se agrupan en ESPACIOS: quien se registra por su cuenta recibe un espacio vacío; quien entra por
invitación se une al espacio de quien le invitó. Dentro de un espacio todos ven todas las recetas y recetarios. Una receta existe una sola vez en su espacio
(se identifica por su enlace de origen) y se asocia a uno o varios recetarios (el propio de cada usuario o los genéricos); nunca se duplica."""
import json, os, random, re, sqlite3, threading, time, urllib.parse

DB = os.path.join(os.environ.get("DATA_DIR", "/data"), "recetas.db")
CERROJO = threading.RLock()
_C = None

ESQUEMA = """
CREATE TABLE IF NOT EXISTS espacios(id INTEGER PRIMARY KEY, creado TEXT);
CREATE TABLE IF NOT EXISTS miembros(usuario TEXT PRIMARY KEY, espacio INTEGER NOT NULL, rol TEXT DEFAULT 'miembro', invitado_por TEXT, alta TEXT);
CREATE TABLE IF NOT EXISTS recetas(id INTEGER PRIMARY KEY, espacio INTEGER NOT NULL, url TEXT, titulo TEXT NOT NULL, autor TEXT DEFAULT '', plataforma TEXT DEFAULT '',
  imagen TEXT DEFAULT '', tiempo TEXT DEFAULT '', raciones TEXT DEFAULT '', ingredientes TEXT DEFAULT '[]', pasos TEXT DEFAULT '[]', notas TEXT DEFAULT '',
  tipo TEXT DEFAULT '', plato TEXT DEFAULT '', sin_horno INTEGER DEFAULT 0, estado TEXT DEFAULT 'guardada', texto_original TEXT DEFAULT '',
  creada_por TEXT DEFAULT '', creada TEXT, UNIQUE(espacio, url));
CREATE TABLE IF NOT EXISTS recetarios(id INTEGER PRIMARY KEY, espacio INTEGER NOT NULL, nombre TEXT NOT NULL, propietario TEXT);        -- propietario NULL = genérico
CREATE TABLE IF NOT EXISTS recetario_receta(recetario_id INTEGER, receta_id INTEGER, por TEXT, fecha TEXT, PRIMARY KEY(recetario_id, receta_id));
CREATE TABLE IF NOT EXISTS descubrir(id INTEGER PRIMARY KEY, clave TEXT UNIQUE, datos TEXT, tanda TEXT);
CREATE TABLE IF NOT EXISTS fuentes(id INTEGER PRIMARY KEY, espacio INTEGER NOT NULL, url TEXT, feed TEXT NOT NULL, nombre TEXT, UNIQUE(espacio, feed));
CREATE TABLE IF NOT EXISTS descartadas(espacio INTEGER, did INTEGER, PRIMARY KEY(espacio, did));
CREATE TABLE IF NOT EXISTS vistas(espacio INTEGER, clave TEXT, PRIMARY KEY(espacio, clave));
CREATE TABLE IF NOT EXISTS estrellas(usuario TEXT, descubrir_id INTEGER, PRIMARY KEY(usuario, descubrir_id));
CREATE TABLE IF NOT EXISTS cookidoo_cuentas(usuario TEXT PRIMARY KEY, email TEXT NOT NULL, clave TEXT NOT NULL, pais TEXT DEFAULT 'es', idioma TEXT DEFAULT 'es');
CREATE TABLE IF NOT EXISTS youtube_claves(usuario TEXT PRIMARY KEY, clave TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS valoraciones(receta_id INTEGER, usuario TEXT, estrellas INTEGER, PRIMARY KEY(receta_id, usuario));
CREATE TABLE IF NOT EXISTS hechas(id INTEGER PRIMARY KEY, receta_id INTEGER NOT NULL, usuario TEXT NOT NULL, fecha TEXT NOT NULL, comentario TEXT DEFAULT '', estrellas INTEGER, foto INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, usuario TEXT, nombre TEXT, creado TEXT, ultimo TEXT);
"""

def con():
    global _C
    if _C is None:
        os.makedirs(os.path.dirname(DB), exist_ok=True)
        _C = sqlite3.connect(DB, check_same_thread=False, isolation_level=None); _C.row_factory = sqlite3.Row
        _C.executescript(ESQUEMA)
        for col in ("img_intento INTEGER DEFAULT 0", "embed TEXT DEFAULT ''", "etiq_intento INTEGER DEFAULT 0", "categoria TEXT DEFAULT ''", "autor_intento INTEGER DEFAULT 0", "previa TEXT DEFAULT ''", "propuesta TEXT DEFAULT ''", "trad_intento INTEGER DEFAULT 0", "adaptada TEXT DEFAULT ''", "cookidoo TEXT DEFAULT ''", "compartir TEXT DEFAULT ''", "original TEXT DEFAULT ''", "nutricion TEXT DEFAULT ''", "nutri_intento INTEGER DEFAULT 0"):
            try: _C.execute("ALTER TABLE recetas ADD COLUMN " + col)
            except sqlite3.OperationalError: pass
        for tabla, col in (("descubrir", "espacio INTEGER"), ("recetarios", "padre INTEGER"), ("tokens", "atajo INTEGER DEFAULT 0"), ("recetarios", "thermomix INTEGER DEFAULT 0"), ("cookidoo_cuentas", "foto_auto INTEGER DEFAULT 1")):
            try: _C.execute("ALTER TABLE %s ADD COLUMN %s" % (tabla, col))
            except sqlite3.OperationalError: pass
        for tabla in ("descubrir", "descartadas", "vistas", "fuentes"):       # Descubrir pasa de espacio a usuario: lo que había va a su dueño (o al primer miembro)
            _C.execute("UPDATE %s SET espacio='u:'||COALESCE((SELECT usuario FROM miembros WHERE espacio=%s.espacio AND rol='dueno' LIMIT 1),(SELECT usuario FROM miembros WHERE espacio=%s.espacio LIMIT 1)) WHERE typeof(espacio)='integer' AND EXISTS(SELECT 1 FROM miembros WHERE espacio=%s.espacio)" % (tabla, tabla, tabla, tabla))
        _C.execute("UPDATE cookidoo_cuentas SET idioma=lower(idioma)||'-'||upper(pais) WHERE instr(idioma,'-')=0")         # el idioma de Cookidoo lleva región (es-ES)
        _C.execute("UPDATE recetas SET autor=ltrim(autor,'@') WHERE autor LIKE '@%'")        # el autor se guarda sin «@» (la pantalla la añade); arregla los «@@usuario»
        _C.execute("UPDATE recetas SET embed='' WHERE embed='-' AND url LIKE '%facebook.com%'")          # Facebook: se vuelve a intentar sacar el reproductor
        _C.execute("UPDATE recetas SET cookidoo='' WHERE cookidoo<>'' AND cookidoo<'2026-12-19 18:40'")      # los envíos anteriores a esta fecha se dieron por buenos sin serlo
        _C.execute("UPDATE recetarios SET nombre='Pendiente de clasificar' WHERE propietario IS NOT NULL AND nombre LIKE 'Recetario de %'")   # el recetario de cada usuario es su bandeja
        for r in _C.execute("SELECT DISTINCT receta_id FROM recetario_receta x JOIN recetarios g ON g.id=x.recetario_id WHERE g.propietario IS NULL").fetchall(): _limpiar(r[0])
        limpiar_migradas()
        sembrar()
    return _C

def ahora(): return time.strftime("%Y-%m-%d %H:%M")

def sembrar():
    """Carga las recetas de impacto iniciales en «Descubrir» (solo si está vacío)."""
    c = _C
    if c.execute("SELECT COUNT(*) FROM descubrir").fetchone()[0]: return
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "descubrir_semilla.json")
    if not os.path.exists(f): return
    for r in json.load(open(f, encoding="utf-8")):
        c.execute("INSERT OR IGNORE INTO descubrir(clave, datos, tanda) VALUES(?,?,?)", (r["id"], json.dumps(r, ensure_ascii=False), "semilla"))

# ------------------------------------------------------------------ enlaces
def normalizar_url(u):
    u = (u or "").strip()
    if not re.match(r"https?://", u, re.I): return ""
    p = urllib.parse.urlsplit(u); host = p.netloc.lower().removeprefix("www.")
    claves = {"v", "id", "story_fbid", "p"} if p.query and ("youtube" in host or "facebook" in host) else set()
    q = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(p.query) if k in claves])
    return urllib.parse.urlunsplit((p.scheme.lower(), host, p.path.rstrip("/") or "/", q, ""))

def plataforma(u):
    h = urllib.parse.urlsplit(u).netloc.lower()
    for k, n in (("instagram", "Instagram"), ("tiktok", "TikTok"), ("youtube", "YouTube"), ("youtu.be", "YouTube"), ("facebook", "Facebook"), ("pinterest", "Pinterest"), ("twitter", "X"), ("x.com", "X")):
        if k in h: return n
    return "Web" if h else ""

# ------------------------------------------------------------------ espacios
def amb(email):
    """Ámbito de Descubrir: individual por usuario (propuestas, descartadas, vistas y fuentes nunca se comparten). Solo lo que se mueve a un recetario pasa a ser del espacio."""
    return "u:" + (email or "").strip().lower()
def espacio(email, invitador=None):
    """Espacio del usuario. La primera vez: si alguien le invitó (invitador), se une a su espacio; si no, se crea un espacio vacío propio.
    En ambos casos se crea su recetario con su nombre, que queda como recetario por defecto."""
    with CERROJO:
        c = con(); m = c.execute("SELECT espacio FROM miembros WHERE usuario=?", (email,)).fetchone()
        if m: return m["espacio"]
        padre = c.execute("SELECT espacio FROM miembros WHERE usuario=?", (invitador,)).fetchone() if invitador else None
        if padre: esp, rol = padre["espacio"], "miembro"
        else: esp, rol = c.execute("INSERT INTO espacios(creado) VALUES(?)", (ahora(),)).lastrowid, "dueno"; invitador = None
        c.execute("INSERT INTO miembros VALUES(?,?,?,?,?)", (email, esp, rol, invitador, ahora()))
        c.execute("INSERT INTO recetarios(espacio, nombre, propietario) VALUES(?,?,?)", (esp, "Pendiente de clasificar", email))
        return esp

def es_dueno(email):
    r = con().execute("SELECT rol FROM miembros WHERE usuario=?", (email,)).fetchone(); return bool(r and r["rol"] == "dueno")

def miembros(email):
    esp = espacio(email); return [r["usuario"] for r in con().execute("SELECT usuario FROM miembros WHERE espacio=? ORDER BY alta", (esp,))]

# ------------------------------------------------------------------ recetarios
def recetario_propio(email):
    esp = espacio(email); return con().execute("SELECT id FROM recetarios WHERE espacio=? AND propietario=?", (esp, email)).fetchone()["id"]

def recetarios(email):
    """Bandejas (la propia primero) y recetarios genéricos en árbol (un recetario puede contener otros): cada uno con su ruta («Marta › Dulce»), nivel, padre,
    total de recetas propias y total contando los subrecetarios (sin repetir)."""
    esp = espacio(email); c = con()
    filas = {r["id"]: dict(r) for r in c.execute("SELECT * FROM recetarios WHERE espacio=?", (esp,))}
    hijos = {}
    for f in filas.values(): hijos.setdefault(f.get("padre"), []).append(f["id"])
    def sub(i): return [i] + [x for h in hijos.get(i, []) for x in sub(h)]
    def ruta(f):
        p, partes, n = f["nombre"], [], 0
        partes.append(p); q = f.get("padre")
        while q in filas and n < 6: partes.append(filas[q]["nombre"]); q = filas[q].get("padre"); n += 1
        return " › ".join(reversed(partes))
    def nivel(f):
        n, q = 0, f.get("padre")
        while q in filas and n < 6: n += 1; q = filas[q].get("padre")
        return n
    def total(ids): return c.execute("SELECT COUNT(DISTINCT receta_id) FROM recetario_receta WHERE recetario_id IN (%s)" % ",".join(str(int(x)) for x in ids), ()).fetchone()[0]
    def ficha(f):
        d = dict(f, mio=(f["propietario"] == email), generico=f["propietario"] is None, bandeja=f["propietario"] is not None, ruta=ruta(f), nivel=nivel(f),
                 hijos=len(hijos.get(f["id"], [])), total=total([f["id"]]), total_todo=total(sub(f["id"])))
        if d["bandeja"] and not d["mio"]: d["nombre"] = d["ruta"] = "Pendiente de clasificar de " + f["propietario"].split("@")[0].capitalize()
        return d
    out = [ficha(f) for f in sorted((f for f in filas.values() if f["propietario"] is not None), key=lambda f: (f["propietario"] != email, f["nombre"]))]
    def arbol(padre):
        for i in sorted(hijos.get(padre, []), key=lambda i: filas[i]["nombre"].lower()):
            if filas[i]["propietario"] is None: out.append(ficha(filas[i])); arbol(i)
    arbol(None)
    return out

def crear_generico(nombre, email, padre=None):
    """Crea un recetario compartido; con «padre» (otro recetario compartido del espacio, hasta 3 niveles) queda dentro de él."""
    nombre = (nombre or "").strip()[:60]
    if not nombre: raise ValueError("nombre vacío")
    with CERROJO:
        esp = espacio(email); c = con()
        if padre:
            p = c.execute("SELECT id, padre FROM recetarios WHERE id=? AND espacio=? AND propietario IS NULL", (int(padre), esp)).fetchone()
            if not p: raise ValueError("el recetario de destino no existe")
            n, q = 1, p["padre"]
            while q: n += 1; q = (c.execute("SELECT padre FROM recetarios WHERE id=?", (q,)).fetchone() or {"padre": None})["padre"]
            if n >= 3: raise ValueError("como máximo 3 niveles de recetarios")
        if c.execute("SELECT 1 FROM recetarios WHERE espacio=? AND propietario IS NULL AND padre IS ? AND lower(nombre)=lower(?)", (esp, int(padre) if padre else None, nombre)).fetchone(): raise ValueError("ya existe un recetario con ese nombre aquí")
        return c.execute("INSERT INTO recetarios(espacio, nombre, propietario, padre) VALUES(?,?,NULL,?)", (esp, nombre, int(padre) if padre else None)).lastrowid

def _limpiar(receta_id):
    """Una receta solo se queda en una bandeja («Pendiente de clasificar») si no está en ningún recetario genérico."""
    _C.execute("""DELETE FROM recetario_receta WHERE receta_id=? AND recetario_id IN (SELECT id FROM recetarios WHERE propietario IS NOT NULL)
                  AND EXISTS (SELECT 1 FROM recetario_receta x JOIN recetarios g ON g.id=x.recetario_id WHERE x.receta_id=? AND g.propietario IS NULL)""", (receta_id, receta_id))

def asociar(receta_id, recetario_id, email):
    con().execute("INSERT OR IGNORE INTO recetario_receta VALUES(?,?,?,?)", (recetario_id, receta_id, email, ahora()))
    _limpiar(receta_id)

def fijar_recetarios(receta_id, ids, email):
    """Deja la receta asociada exactamente a los recetarios genéricos de «ids». Si no queda en ninguno, vuelve a la bandeja del usuario («Pendiente de clasificar»);
    si queda en alguno, sale de todas las bandejas."""
    with CERROJO:
        c = con(); esp = espacio(email)
        if not c.execute("SELECT 1 FROM recetas WHERE id=? AND espacio=?", (receta_id, esp)).fetchone(): raise ValueError("no existe")
        genericos = {r["id"] for r in c.execute("SELECT id FROM recetarios WHERE espacio=? AND propietario IS NULL", (esp,))}
        ids = {int(i) for i in ids} & genericos
        for rid in genericos:
            if rid in ids: asociar(receta_id, rid, email)
            else: c.execute("DELETE FROM recetario_receta WHERE recetario_id=? AND receta_id=?", (rid, receta_id))
        if not ids: asociar(receta_id, recetario_propio(email), email)
        else: _limpiar(receta_id)

# ------------------------------------------------------------------ recetas
CAMPOS = ("titulo", "autor", "plataforma", "imagen", "tiempo", "raciones", "notas", "tipo", "plato", "categoria", "estado", "texto_original")

# ---- etiquetas por palabras clave (valen sin IA; la IA, si hay clave, las afina)
import unicodedata
def _n(t): return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
CATEGORIAS = (("marisco", "gamba langostino mejillon almeja pulpo calamar sepia cigala bogavante marisco vieira navaja centollo"),
              ("pescado", "salmon bacalao merluza atun lubina dorada rape pescado sardina anchoa boqueron rodaballo trucha bonito caballa lenguado"),
              ("carne", "pollo cerdo ternera cordero jamon chorizo bacon beicon panceta carne pavo conejo pato costilla lomo solomillo salchicha hamburguesa fuet sobrasada morcilla magro cochinillo albondiga"),
              ("pasta", "pasta espagueti macarron tallarin lasana canelon ravioli fideo noodle arroz paella risotto"),
              ("legumbre", "garbanzo lenteja judia alubia fabada hummus"),
              ("huevo", "huevo tortilla revuelto"),
              ("verdura", "verdura ensalada calabacin berenjena espinaca brocoli coliflor calabaza pimiento champinon seta boniato patata tomate cebolla zanahoria puerro alcachofa esparrago"))
DULCES = ("tarta|pastel|bizcocho|galleta|brownie|flan|natilla|helado|mousse|tiramisu|cookie|magdalena|torrija|donut|dulce|chocolate|crema catalana|cheesecake|coulant|panna cotta|bombon|trufa|roscon|turron|mazapan|polvoron|merengue|mermelada|cupcake|muffin|gofre|crepe|bunuelo|cuajada|tocino de cielo|arroz con leche").split("|")
# ---- misma fuente = mismo autor + mismo plato (el mismo título de otro cocinero NO es duplicado; una variante del mismo cocinero, tampoco)
SIN_VALOR = set("receta recetas de del la el los las con y en al a un una para tu mi casera casero caseras caseros clasico clasica tradicional original facil faciles rapida rapido perfecto perfecta autentica autentico paso como hacer hacemos".split())
def _autor(a): return re.sub(r"[^a-z0-9]", "", _n(a))
def _fichas(t): return frozenset(w for w in re.findall(r"[a-z0-9]+", _n(t)) if w not in SIN_VALOR and len(w) > 1)
def misma_fuente(a1, t1, a2, t2):
    x, y = _autor(a1), _autor(a2)
    return bool(x) and x == y and bool(_fichas(t1)) and _fichas(t1) == _fichas(t2)
def _ya_guardado(esp):
    c = con(); return ([r["url"] for r in c.execute("SELECT url FROM recetas WHERE espacio=? AND url IS NOT NULL", (esp,))], [(r["autor"], r["titulo"]) for r in c.execute("SELECT autor, titulo FROM recetas WHERE espacio=?", (esp,))])
def repetida(esp, a, url, autor, titulo):
    """True si esa receta (por enlace, o por autor y plato) ya está guardada en algún recetario del espacio o ya se mostró en Descubrir."""
    urls, fichas = _ya_guardado(esp)
    if normalizar_url(url) in {normalizar_url(u) for u in urls}: return True
    if any(misma_fuente(autor, titulo, a, t) for a, t in fichas): return True
    for r in con().execute("SELECT datos FROM descubrir WHERE espacio IS NULL OR espacio=?", (a,)):
        d = json.loads(r["datos"])
        if misma_fuente(autor, titulo, d.get("author", ""), d.get("title", "")) and normalizar_url(d.get("url") or "") != normalizar_url(url): return True
    return False

def _palabras(t): return set(_n(t).replace(",", " ").replace(";", " ").replace(".", " ").split())
def categoria_de(titulo, ingredientes=()):
    txt = _n(str(titulo) + " " + " ".join(ingredientes or []))
    for cat, claves in CATEGORIAS:
        if any(k in txt for k in claves.split()): return cat
    return ""
def tipo_de(titulo, ingredientes=()):
    t = _n(titulo)
    return "dulce" if any(k in t for k in DULCES) else "salado"
def _fila(r, c=None):
    d = dict(r); d["original"] = json.loads(d.get("original") or "null"); d["nutricion"] = json.loads(d.get("nutricion") or "null"); d["ingredientes"] = json.loads(d.get("ingredientes") or "[]"); d["pasos"] = json.loads(d.get("pasos") or "[]"); d["sin_horno"] = bool(d["sin_horno"])
    d.pop("texto_original", None)
    d["recetarios"] = [x["recetario_id"] for x in con().execute("SELECT recetario_id FROM recetario_receta WHERE receta_id=?", (d["id"],))]
    return d

def crear(datos, email):
    """Crea la receta (o devuelve la que ya existe con el mismo enlace, asociándola al recetario del usuario). Devuelve (receta, creada_nueva)."""
    with CERROJO:
        c = con(); esp = espacio(email); url = normalizar_url(datos.get("url"))
        if url:
            r = c.execute("SELECT * FROM recetas WHERE espacio=? AND url=?", (esp, url)).fetchone()
            if r: asociar(r["id"], recetario_propio(email), email); return _fila(r), False
        titulo = (datos.get("titulo") or "").strip()[:200] or "Receta sin título"
        rid = c.execute("INSERT INTO recetas(espacio,url,titulo,autor,plataforma,imagen,tiempo,raciones,ingredientes,pasos,notas,tipo,plato,sin_horno,estado,texto_original,creada_por,creada) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (esp, url or None, titulo, (datos.get("autor") or "")[:80], datos.get("plataforma") or plataforma(url), (datos.get("imagen") or "")[:500], (datos.get("tiempo") or "")[:200], (datos.get("raciones") or "")[:60],
             json.dumps(list(datos.get("ingredientes") or [])[:80], ensure_ascii=False), json.dumps(list(datos.get("pasos") or [])[:80], ensure_ascii=False), (datos.get("notas") or "")[:2000],
             datos.get("tipo") or "", datos.get("plato") or "", 1 if datos.get("sin_horno") else 0, datos.get("estado") or "guardada", (datos.get("texto_original") or "")[:20000], email, ahora())).lastrowid
        if datos.get("nutricion"): c.execute("UPDATE recetas SET nutricion=? WHERE id=?", (json.dumps(datos["nutricion"], ensure_ascii=False), rid))
        if datos.get("adaptada"): c.execute("UPDATE recetas SET adaptada=?, original=? WHERE id=?", (str(datos["adaptada"])[:80], json.dumps(datos.get("original") or {}, ensure_ascii=False)[:30000], rid))
        cat = datos.get("categoria") or ("" if (datos.get("tipo") == "dulce" or tipo_de(titulo) == "dulce") else categoria_de(titulo, datos.get("ingredientes")))
        if cat: c.execute("UPDATE recetas SET categoria=? WHERE id=?", (cat, rid))
        asociar(rid, recetario_propio(email), email)
        return _fila(c.execute("SELECT * FROM recetas WHERE id=?", (rid,)).fetchone()), True

def obtener(rid, email):
    r = con().execute("SELECT * FROM recetas WHERE id=? AND espacio=?", (rid, espacio(email))).fetchone()
    return _fila(r) if r else None

def editar(rid, datos, email):
    with CERROJO:
        c = con()
        if not obtener(rid, email): return None
        for k in CAMPOS:
            if k in datos and k != "texto_original": c.execute(f"UPDATE recetas SET {k}=? WHERE id=?", (str(datos[k])[:2000], rid))
        if "sin_horno" in datos: c.execute("UPDATE recetas SET sin_horno=? WHERE id=?", (1 if datos["sin_horno"] else 0, rid))
        for k in ("ingredientes", "pasos"):
            if k in datos: c.execute(f"UPDATE recetas SET {k}=? WHERE id=?", (json.dumps([str(x)[:500] for x in datos[k]][:80], ensure_ascii=False), rid))
        return obtener(rid, email)

def duplicados(email):
    """Grupos de recetas repetidas del espacio: mismo enlace, o mismo autor y mismo plato (los mismos criterios que impiden crear nuevas). Solo lectura."""
    esp = espacio(email); c = con()
    filas = [dict(r) for r in c.execute("SELECT id, titulo, autor, plataforma, url, creada, imagen, estado FROM recetas WHERE espacio=? ORDER BY id", (esp,))]
    padre = {f["id"]: f["id"] for f in filas}
    def raiz(i):
        while padre[i] != i: padre[i] = padre[padre[i]]; i = padre[i]
        return i
    for clave in (lambda f: ("u", normalizar_url(f["url"])) if f["url"] else None, lambda f: ("a", _autor(f["autor"]), _fichas(f["titulo"])) if _autor(f["autor"]) and _fichas(f["titulo"]) else None):
        vistos = {}
        for f in filas:
            k = clave(f)
            if k is None: continue
            if k in vistos: padre[raiz(f["id"])] = raiz(vistos[k])
            else: vistos[k] = f["id"]
    grupos = {}
    for f in filas: grupos.setdefault(raiz(f["id"]), []).append(f)
    nombres = {r["id"]: r["nombre"] for r in c.execute("SELECT id, nombre FROM recetarios WHERE espacio=?", (esp,))}
    out = []
    for g in grupos.values():
        if len(g) < 2: continue
        for f in g:
            f["recetarios"] = [nombres.get(x["recetario_id"], "") for x in c.execute("SELECT recetario_id FROM recetario_receta WHERE receta_id=?", (f["id"],))]
        out.append(g)
    return sorted(out, key=lambda g: -g[-1]["id"])

def fusionar_duplicada(conservar, eliminar, email):
    """Fusiona UNA receta repetida en la que se conserva: pasa los recetarios de la eliminada a la conservada, completa los datos que a esta le falten y borra la eliminada. De una en una."""
    with CERROJO:
        a, b = obtener(int(conservar), email), obtener(int(eliminar), email)
        if not a or not b or a["id"] == b["id"]: raise ValueError("recetas no válidas")
        c = con()
        for rid_ in b["recetarios"]: asociar(a["id"], rid_, email)
        for k in ("autor", "tiempo", "raciones", "notas", "tipo", "plato", "categoria"):
            if not a.get(k) and b.get(k): c.execute("UPDATE recetas SET %s=? WHERE id=?" % k, (b[k], a["id"]))
        if not a.get("nutricion") and b.get("nutricion"): c.execute("UPDATE recetas SET nutricion=? WHERE id=?", (json.dumps(b["nutricion"], ensure_ascii=False), a["id"]))
        if not str(a.get("imagen") or "").startswith("/img/") and str(b.get("imagen") or "").startswith("/img/"):
            d, _ = leer_imagen(b["id"])
            if d: guardar_imagen(a["id"], d)
        c.execute("DELETE FROM recetario_receta WHERE receta_id=?", (b["id"],)); c.execute("DELETE FROM recetas WHERE id=?", (b["id"],))
def borrar(rid, email):
    with CERROJO:
        if not obtener(rid, email): return
        c = con(); c.execute("DELETE FROM recetario_receta WHERE receta_id=?", (rid,)); c.execute("DELETE FROM recetas WHERE id=?", (rid,))

def _filtro(email, q, recetario, tipo, plato, sin_horno, estado, categoria):
    base, a = " FROM recetas r", []
    if recetario: base += " JOIN recetario_receta x ON x.receta_id=r.id AND x.recetario_id=?"; a.append(int(recetario))
    cond = ["r.espacio=?"]; a.append(espacio(email))
    if q:
        for t in q.lower().split():
            cond.append("(lower(r.titulo||' '||r.autor||' '||r.ingredientes||' '||r.notas) LIKE ?)"); a.append("%" + t + "%")
    if tipo: cond.append("r.tipo=?"); a.append(tipo)
    if plato: cond.append("r.plato=?"); a.append(plato)
    if categoria: cond.append("r.categoria=?"); a.append(categoria)
    if sin_horno: cond.append("r.sin_horno=1")
    if estado: cond.append("r.estado=?"); a.append(estado)
    return base + " WHERE " + " AND ".join(cond), a

def listar(email, q="", recetario=None, tipo="", plato="", sin_horno=False, estado="", limite=300, categoria="", desde=0):
    base, a = _filtro(email, q, recetario, tipo, plato, sin_horno, estado, categoria)
    out = []
    for r in con().execute("SELECT DISTINCT r.*" + base + " ORDER BY r.id DESC LIMIT ? OFFSET ?", a + [limite, int(desde)]):
        d = _fila(r); d["ingredientes"] = d["ingredientes"][:0]; d["n_ing"] = len(json.loads(r["ingredientes"] or "[]")); d.pop("pasos"); d.pop("original", None); d.pop("nutricion", None); out.append(d)
    return out

def contar(email, q="", recetario=None, tipo="", plato="", sin_horno=False, estado="", categoria=""):
    base, a = _filtro(email, q, recetario, tipo, plato, sin_horno, estado, categoria)
    return con().execute("SELECT COUNT(DISTINCT r.id)" + base, a).fetchone()[0]

def aleatoria(email, **f):
    l = listar(email, limite=2000, **f); return random.choice(l) if l else None

# ------------------------------------------------------------------ Descubrir (recetas de impacto) y estrellas
def descubrir(email, tipo="", plato="", sin_horno=False, q="", categoria=""):
    c = con(); marcadas = {r[0] for r in c.execute("SELECT descubrir_id FROM estrellas WHERE usuario=?", (email,))}; out = []
    esp = espacio(email); a = amb(email); urls, fichas = _ya_guardado(esp); urls = {normalizar_url(u) for u in urls}
    descartadas = {r[0] for r in c.execute("SELECT did FROM descartadas WHERE espacio=?", (a,))}
    for r in c.execute("SELECT * FROM descubrir WHERE espacio IS NULL OR espacio=? ORDER BY (espacio IS NULL), CASE WHEN espacio IS NULL THEN id ELSE -id END", (a,)):
        if r["id"] in descartadas: continue
        d = json.loads(r["datos"]); d["did"] = r["id"]; d["estrella"] = r["id"] in marcadas
        if normalizar_url(d.get("url") or "https://www.instagram.com/reel/%s" % d.get("id", "")) in urls or any(misma_fuente(d.get("author", ""), d.get("title", ""), a, t) for a, t in fichas): continue    # ya está en un recetario
        d["cat"] = "" if d.get("type") == "dulce" else categoria_de(d.get("title", ""), d.get("ing", []))
        if categoria and d["cat"] != categoria: continue
        if tipo and d.get("type") != tipo: continue
        if plato and d.get("course") != plato: continue
        if sin_horno and not d.get("sinHorno"): continue
        if q and not all(t in (d.get("title", "") + " " + d.get("author", "") + " " + " ".join(d.get("ing", []))).lower() for t in q.lower().split()): continue
        out.append(d)
    return out

def estrella(did, email):
    """Marca/desmarca. Al marcar, la receta pasa al recetario del usuario (sin duplicarla si ya existe por su enlace). Devuelve (marcada, receta_id)."""
    with CERROJO:
        c = con(); r = c.execute("SELECT * FROM descubrir WHERE id=? AND (espacio IS NULL OR espacio=?)", (did, amb(email))).fetchone()
        if not r: raise ValueError("no existe")
        d = json.loads(r["datos"]); url = d.get("url") or "https://www.instagram.com/reel/%s" % d["id"]
        if c.execute("SELECT 1 FROM estrellas WHERE usuario=? AND descubrir_id=?", (email, did)).fetchone():
            c.execute("DELETE FROM estrellas WHERE usuario=? AND descubrir_id=?", (email, did))
            x = c.execute("SELECT id FROM recetas WHERE espacio=? AND url=?", (espacio(email), normalizar_url(url))).fetchone()
            if x: c.execute("DELETE FROM recetario_receta WHERE recetario_id=? AND receta_id=?", (recetario_propio(email), x["id"]))
            return False, x["id"] if x else None
        c.execute("INSERT OR IGNORE INTO estrellas VALUES(?,?)", (email, did))
        rec, _ = crear({"url": url, "titulo": d["title"], "autor": d.get("author", ""), "plataforma": plataforma(url), "tiempo": d.get("time", ""),
                        "ingredientes": d.get("ing", []), "pasos": d.get("steps", []), "notas": " ".join(x for x in (d.get("why"), d.get("note")) if x),
                        "tipo": d.get("type", ""), "plato": d.get("course", ""), "sin_horno": d.get("sinHorno"), "adaptada": d.get("adaptada"), "original": d.get("original"),
                        "estado": "guardada" if d.get("ing") and d.get("steps") else "borrador", "imagen": d.get("foto") if str(d.get("foto") or "").startswith("http") else ""}, email)
        if str(d.get("foto") or "").startswith("/dimg/"):
            b, _ = leer_foto_descubrir(d["foto"].rsplit("/", 1)[1])
            if b: guardar_imagen(rec["id"], b)
        return True, rec["id"]

# ------------------------------------------------------------------ tokens del atajo
def token_nuevo(email, nombre):
    con().execute("DELETE FROM tokens WHERE usuario=? AND ultimo IS NULL", (email,))      # las claves que nunca se usaron se sustituyen
    import hashlib, secrets
    t = "rct_" + secrets.token_urlsafe(32); h = hashlib.sha256(t.encode()).hexdigest()
    con().execute("INSERT INTO tokens(hash,usuario,nombre,creado,ultimo) VALUES(?,?,?,?,NULL)", (h, email, (nombre or "Atajo del iPhone")[:60], ahora())); return t

def token_usuario(t):
    import hashlib
    if not t or not t.startswith("rct_"): return None
    h = hashlib.sha256(t.encode()).hexdigest(); r = con().execute("SELECT usuario FROM tokens WHERE hash=?", (h,)).fetchone()
    if r: con().execute("UPDATE tokens SET ultimo=? WHERE hash=?", (ahora(), h)); return r["usuario"]

def compartir_receta(rid, email):
    """Enlace público de una receta: un código largo e imposible de adivinar, solo lectura y revocable. Devuelve el código."""
    import secrets
    with CERROJO:
        r = obtener(rid, email)
        if not r: raise ValueError("no existe")
        tok = r.get("compartir") or secrets.token_urlsafe(18)
        con().execute("UPDATE recetas SET compartir=? WHERE id=?", (tok, rid)); return tok
def dejar_compartir(rid, email):
    with CERROJO:
        if not obtener(rid, email): raise ValueError("no existe")
        con().execute("UPDATE recetas SET compartir='' WHERE id=?", (rid,))
def receta_publica(token):
    if not token or len(token) < 16: return None
    r = con().execute("SELECT * FROM recetas WHERE compartir=?", (token,)).fetchone()
    return _fila(r) if r else None
def youtube_clave(email):
    r = con().execute("SELECT clave FROM youtube_claves WHERE usuario=?", (email,)).fetchone(); return r["clave"] if r else ""
def youtube_clave_guardar(email, cifrada): con().execute("INSERT OR REPLACE INTO youtube_claves VALUES(?,?)", (email, cifrada))
def youtube_clave_borrar(email): con().execute("DELETE FROM youtube_claves WHERE usuario=?", (email,))
DIR_IMG_H = os.path.join(os.environ.get("DATA_DIR", "/data"), "img_h")
def valorar(rid, email, estrellas):
    """Nota propia de 1 a 5 estrellas (0 la quita). Es del usuario: cada persona del espacio tiene la suya."""
    if not obtener(int(rid), email): raise ValueError("no existe")
    e = max(0, min(5, int(estrellas or 0)))
    if e: con().execute("INSERT OR REPLACE INTO valoraciones VALUES(?,?,?)", (int(rid), email, e))
    else: con().execute("DELETE FROM valoraciones WHERE receta_id=? AND usuario=?", (int(rid), email))
    return e
def valoracion(rid, email):
    r = con().execute("SELECT estrellas FROM valoraciones WHERE receta_id=? AND usuario=?", (int(rid), email)).fetchone(); return r["estrellas"] if r else 0
def hecha_nueva(rid, email, fecha, comentario="", foto=None):
    """Apunta que has cocinado la receta (fecha, comentario y, opcional, foto del resultado). Devuelve el id del apunte."""
    if not obtener(int(rid), email): raise ValueError("no existe")
    fecha = str(fecha or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha): fecha = time.strftime("%Y-%m-%d")
    hid = con().execute("INSERT INTO hechas(receta_id, usuario, fecha, comentario) VALUES(?,?,?,?)", (int(rid), email, fecha, str(comentario or "")[:1000])).lastrowid
    if foto and len(foto) <= 4_500_000:
        ext, _ = _tipo_imagen(foto)
        if ext:
            os.makedirs(DIR_IMG_H, exist_ok=True); open(os.path.join(DIR_IMG_H, "%d.%s" % (hid, ext)), "wb").write(foto); con().execute("UPDATE hechas SET foto=1 WHERE id=?", (hid,))
    return hid
def hechas(rid, email):
    return [dict(r) for r in con().execute("SELECT id, fecha, comentario, foto FROM hechas WHERE receta_id=? AND usuario=? ORDER BY fecha DESC, id DESC", (int(rid), email))]
def hecha_borrar(hid, email):
    """Quita un apunte del historial (solo el tuyo); no toca la receta."""
    r = con().execute("SELECT id FROM hechas WHERE id=? AND usuario=?", (int(hid), email)).fetchone()
    if not r: raise ValueError("no existe")
    con().execute("DELETE FROM hechas WHERE id=?", (r["id"],))
    if os.path.isdir(DIR_IMG_H):
        for f in os.listdir(DIR_IMG_H):
            if f.split(".")[0] == str(r["id"]):
                try: os.remove(os.path.join(DIR_IMG_H, f))
                except OSError: pass
def leer_foto_hecha(hid, email):
    r = con().execute("SELECT id FROM hechas WHERE id=? AND usuario=? AND foto=1", (int(hid), email)).fetchone()
    if r and os.path.isdir(DIR_IMG_H):
        for f in os.listdir(DIR_IMG_H):
            if f.split(".")[0] == str(r["id"]):
                b = open(os.path.join(DIR_IMG_H, f), "rb").read(); return b, _tipo_imagen(b)[1]
    return None, None
def resumen_cocina(ids, email):
    """{id: (estrellas, veces)} de las recetas pedidas, para las listas."""
    out = {}
    if not ids: return out
    q = ",".join(str(int(i)) for i in ids)
    for r in con().execute("SELECT receta_id, estrellas FROM valoraciones WHERE usuario=? AND receta_id IN (%s)" % q, (email,)): out[r["receta_id"]] = [r["estrellas"], 0]
    for r in con().execute("SELECT receta_id, COUNT(*) n FROM hechas WHERE usuario=? AND receta_id IN (%s) GROUP BY receta_id" % q, (email,)): out.setdefault(r["receta_id"], [0, 0])[1] = r["n"]
    return out
def cuenta_cookidoo(email):
    r = con().execute("SELECT email, clave, pais, idioma, COALESCE(foto_auto,1) AS foto_auto FROM cookidoo_cuentas WHERE usuario=?", (email,)).fetchone(); return dict(r) if r else None
def cuenta_cookidoo_guardar(email, ce, clave_cifrada, pais="es", idioma="es"):
    ant = con().execute("SELECT COALESCE(foto_auto,1) FROM cookidoo_cuentas WHERE usuario=?", (email,)).fetchone()
    con().execute("INSERT OR REPLACE INTO cookidoo_cuentas(usuario,email,clave,pais,idioma,foto_auto) VALUES(?,?,?,?,?,?)", (email, ce[:120], clave_cifrada, (pais or "es")[:4].lower(), (idioma or "es")[:4].lower(), ant[0] if ant else 1))
def cookidoo_foto_auto(email, v): con().execute("UPDATE cookidoo_cuentas SET foto_auto=? WHERE usuario=?", (1 if v else 0, email))
def cuenta_cookidoo_borrar(email): con().execute("DELETE FROM cookidoo_cuentas WHERE usuario=?", (email,))
def fijar_thermomix(email, ids):
    """Marca como «de Thermomix» exactamente esos recetarios genéricos del espacio (los demás quedan sin marca)."""
    with CERROJO:
        c = con(); esp = espacio(email); ids = {int(i) for i in ids}
        c.execute("UPDATE recetarios SET thermomix=0 WHERE espacio=? AND propietario IS NULL", (esp,))
        for i in ids: c.execute("UPDATE recetarios SET thermomix=1 WHERE id=? AND espacio=? AND propietario IS NULL", (i, esp))
def en_thermomix(receta_id):
    return bool(con().execute("SELECT 1 FROM recetario_receta rr JOIN recetarios r ON r.id=rr.recetario_id WHERE rr.receta_id=? AND r.thermomix=1", (receta_id,)).fetchone())

ATAJO_VERSION = 5          # súbela cada vez que cambie el prompt del atajo (y el campo «v» del paso 5 del prompt en index.html, README y docs)
def token_version(t, v):
    import hashlib
    try: v = int(v)
    except Exception: v = 0
    con().execute("UPDATE tokens SET atajo=? WHERE hash=? AND COALESCE(atajo,0)<?", (v, hashlib.sha256((t or "").encode()).hexdigest(), v))
def atajo_desactualizado(email):
    """True si el usuario tiene clave del atajo y ninguna de sus claves ha usado la versión actual del atajo."""
    v = [r[0] or 0 for r in con().execute("SELECT atajo FROM tokens WHERE usuario=?", (email,))]
    return bool(v) and max(v) < ATAJO_VERSION
def tokens(email): return [dict(r) | {"id": r["hash"][:10]} for r in con().execute("SELECT hash,nombre,creado,ultimo FROM tokens WHERE usuario=?", (email,))]
def token_borrar(email, tid): con().execute("DELETE FROM tokens WHERE usuario=? AND substr(hash,1,10)=?", (email, tid))

# ------------------------------------------------------------------ limpieza del texto de pantalla que CookNest dejó pegado en los pasos
def limpiar_cooknest(pasos, notas, autor):
    """(pasos, notas, autor, cambiado). Quita «Mis notas / Información nutricional / En tus colecciones…», pasa la «Recomendación» a notas y la «Fuente» a autor."""
    nuevos, fuente, cambiado = [], "", False
    for p in pasos:
        m = re.search(r"Fuente\s+(.+?)\s+En tus colecciones", p)
        if m and re.search(r"Prote[ií]nas|Carbohidratos|kcal", p): fuente = m.group(1).strip(); cambiado = True; continue
        nuevos.append(p)
    if nuevos and re.search(r"Mis notas A[ñn]ade una nota|Informaci[oó]n nutricional|Recomendaciones\s", nuevos[-1]):
        u = nuevos[-1]; reco = ""
        m = re.search(r"Recomendaciones\s+(.*?)\s*(?:Mis notas|Informaci[oó]n nutricional|$)", u, re.S)
        if m: reco = m.group(1).strip()
        nuevos[-1] = re.split(r"\s*Recomendaciones\s|\s*Mis notas A[ñn]ade|\s*Informaci[oó]n nutricional", u)[0].strip(); cambiado = True
        if reco and reco not in (notas or ""): notas = ((notas + "\n") if notas else "") + "Recomendación: " + reco
    nuevos = [p for p in nuevos if p]
    return nuevos, notas or "", (autor or fuente), cambiado or bool(fuente)

def limpiar_migradas():
    c = _C
    for r in c.execute("SELECT id, pasos, notas, autor FROM recetas WHERE pasos LIKE '%Mis notas%' OR pasos LIKE '%En tus colecciones%' OR pasos LIKE '%nutricional%'").fetchall():
        p, n, a, ch = limpiar_cooknest(json.loads(r["pasos"] or "[]"), r["notas"], r["autor"])
        if ch: c.execute("UPDATE recetas SET pasos=?, notas=?, autor=? WHERE id=?", (json.dumps(p, ensure_ascii=False), n, a, r["id"]))

# ------------------------------------------------------------------ migración en bloque (p. ej. desde otra app de recetas)
def _lista(x):
    if isinstance(x, str): x = x.split("\n")
    return [str(i).strip() for i in (x or []) if str(i).strip()]

def migrar(items, email):
    """Carga recetas en bloque. Cada elemento admite titulo/ingredientes/pasos/url/autor/tiempo/raciones/notas/imagen y «recetarios» (lista de nombres: si no
    existe uno con ese nombre en el espacio, se crea genérico). Se guarda el original en texto_original. Sin duplicar por enlace. Devuelve el resumen."""
    esp = espacio(email); res = {"nuevas": 0, "ya_existian": 0, "recetarios_creados": 0, "errores": []}
    with CERROJO:
        c = con()
        for n, it in enumerate(items):
            try:
                if not isinstance(it, dict): raise ValueError("no es un objeto")
                g = lambda *k: next((it[x] for x in k if it.get(x)), "")
                datos = {"url": g("url", "source_url", "link", "origen"), "titulo": g("titulo", "title", "name"), "autor": g("autor", "author"),
                         "tiempo": str(g("tiempo", "time", "total_time")), "raciones": str(g("raciones", "servings", "yield")), "imagen": g("imagen", "image"),
                         "notas": g("notas", "notes", "description"), "ingredientes": _lista(g("ingredientes", "ingredients")), "pasos": _lista(g("pasos", "steps", "instructions")),
                         "texto_original": json.dumps(it, ensure_ascii=False)[:20000]}
                datos["pasos"], datos["notas"], datos["autor"], _ = limpiar_cooknest(datos["pasos"], datos["notas"], datos["autor"])
                datos["estado"] = "guardada" if datos["ingredientes"] and datos["pasos"] else "borrador"
                if not datos["titulo"]: raise ValueError("sin título")
                r, nueva = crear(datos, email); res["nuevas" if nueva else "ya_existian"] += 1
                for nombre in _lista(g("recetarios", "colecciones", "collections")):
                    f = c.execute("SELECT id FROM recetarios WHERE espacio=? AND lower(nombre)=lower(?)", (esp, nombre)).fetchone()
                    if f: rid = f["id"]
                    else: rid = c.execute("INSERT INTO recetarios(espacio, nombre, propietario) VALUES(?,?,NULL)", (esp, nombre[:60])).lastrowid; res["recetarios_creados"] += 1
                    asociar(r["id"], rid, email)
            except Exception as x: res["errores"].append("%d: %s" % (n, str(x)[:80]))
    return res

# ------------------------------------------------------------------ fotos de las recetas (se guardan en el servidor: los enlaces de las redes caducan)
DIR_IMG = os.path.join(os.environ.get("DATA_DIR", "/data"), "img")
def _tipo_imagen(b):
    if b[:3] == b"\xff\xd8\xff": return "jpg", "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n": return "png", "image/png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP": return "webp", "image/webp"
    if b[:4] == b"GIF8": return "gif", "image/gif"
    return None, None

def guardar_imagen(rid, datos):
    ext, _ = _tipo_imagen(datos)
    if not ext or len(datos) > 4_000_000: return False
    os.makedirs(DIR_IMG, exist_ok=True)
    for f in os.listdir(DIR_IMG):
        if f.split(".")[0] == str(rid): os.remove(os.path.join(DIR_IMG, f))
    open(os.path.join(DIR_IMG, "%d.%s" % (rid, ext)), "wb").write(datos)
    con().execute("UPDATE recetas SET imagen=? WHERE id=?", ("/img/%d" % rid, rid)); return True

def leer_imagen(rid):
    if os.path.isdir(DIR_IMG):
        for f in os.listdir(DIR_IMG):
            if f.split(".")[0] == str(rid):
                b = open(os.path.join(DIR_IMG, f), "rb").read(); return b, _tipo_imagen(b)[1]
    return None, None

def pendientes_imagen(n=5):
    return [r["id"] for r in con().execute("SELECT id FROM recetas WHERE COALESCE(img_intento,0)<3 AND url IS NOT NULL AND (imagen IS NULL OR imagen NOT LIKE '/img/%') ORDER BY id DESC LIMIT ?", (n,))]

def pendientes_etiqueta(n=3):
    return [r["id"] for r in con().execute("SELECT id FROM recetas WHERE (tipo='' OR plato='' OR categoria='' OR tipo IS NULL OR plato IS NULL OR categoria IS NULL) AND COALESCE(etiq_intento,0)<2 AND titulo<>'Nueva receta' ORDER BY id DESC LIMIT ?", (n,))]

# ------------------------------------------------------------------ fuentes de Descubrir (canales de YouTube, blogs con RSS) propias de cada espacio
def fuentes(email): return [dict(r) for r in con().execute("SELECT id, url, feed, nombre FROM fuentes WHERE espacio=? ORDER BY id", (amb(email),))]
def fuente_alta(email, url, feed, nombre):
    with CERROJO:
        c = con(); esp = amb(email)
        if c.execute("SELECT COUNT(*) FROM fuentes WHERE espacio=?", (esp,)).fetchone()[0] >= 20: raise ValueError("máximo 20 fuentes")
        c.execute("INSERT OR IGNORE INTO fuentes(espacio,url,feed,nombre) VALUES(?,?,?,?)", (esp, url[:300], feed[:300], (nombre or feed)[:100]))
def fuente_baja(email, fid): con().execute("DELETE FROM fuentes WHERE id=? AND espacio=?", (fid, amb(email)))
def vista(esp, a, clave): return bool(con().execute("SELECT 1 FROM vistas WHERE espacio=? AND clave=?", (a, clave)).fetchone() or con().execute("SELECT 1 FROM recetas WHERE espacio=? AND url=?", (esp, normalizar_url(clave))).fetchone())
def marcar_vista(a, clave): con().execute("INSERT OR IGNORE INTO vistas VALUES(?,?)", (a, clave))
def lista_valida(ing, pasos):
    """Una propuesta solo vale con receta escrita: al menos 2 ingredientes y 1 paso, sin listas de palabras clave («a | b | c») ni hashtags."""
    ing, pasos = list(ing or []), list(pasos or [])
    if len(ing) < 2 or not pasos: return False
    if any(str(x).count("|") >= 2 or str(x).count("#") >= 2 for x in ing + pasos): return False
    return sum(1 for x in ing if len(str(x)) > 110) <= len(ing) // 2
def depurar_descubrir():
    """Marca como descartadas (no borra) las propuestas de Descubrir sin ingredientes y pasos válidos. Idempotente; devuelve cuántas ha marcado."""
    c = con(); esps = ["u:" + r[0] for r in c.execute("SELECT usuario FROM miembros")]; n = 0
    for r in c.execute("SELECT id, espacio, datos FROM descubrir").fetchall():
        try: d = json.loads(r["datos"])
        except Exception: d = {}
        if lista_valida(d.get("ing"), d.get("steps")): continue
        for e in ([r["espacio"]] if r["espacio"] is not None else esps):
            if c.execute("INSERT OR IGNORE INTO descartadas VALUES(?,?)", (e, r["id"])).rowcount: n += 1
    return n
def descubrir_nuevo(esp, clave, datos):
    if not lista_valida(datos.get("ing"), datos.get("steps")): return False
    con().execute("INSERT OR IGNORE INTO descubrir(clave, datos, tanda, espacio) VALUES(?,?,?,?)", (esp + "|" + clave, json.dumps(datos, ensure_ascii=False), time.strftime("%Y-%m-%d"), esp))

def receta_misma_fuente(esp, autor, titulo):
    """Id de la receta del espacio con el mismo origen (autor) y el mismo plato, o None."""
    for r in con().execute("SELECT id, autor, titulo FROM recetas WHERE espacio=?", (esp,)):
        if misma_fuente(autor, titulo, r["autor"], r["titulo"]): return r["id"]
    return None
def pendientes_autor(n=2):
    return [r["id"] for r in con().execute("SELECT id FROM recetas WHERE (autor='' OR autor IS NULL) AND url IS NOT NULL AND COALESCE(autor_intento,0)<2 ORDER BY id DESC LIMIT ?", (n,))]

# ------------------------------------------------------------------ Descubrir: descartar y guardar directamente en un recetario
def descartar(did, email):
    """Quita una propuesta de Descubrir del usuario (no vuelve a salir)."""
    esp = amb(email)
    if not con().execute("SELECT 1 FROM descubrir WHERE id=? AND (espacio IS NULL OR espacio=?)", (did, esp)).fetchone(): raise ValueError("no existe")
    con().execute("INSERT OR IGNORE INTO descartadas VALUES(?,?)", (esp, did))

def guardar_descubrir(did, email, recetario_id):
    """Guarda la propuesta de Descubrir en el recetario elegido (genérico); sin recetario, queda en la bandeja. Devuelve el id de la receta."""
    with CERROJO:
        marcada, rid = estrella(did, email)
        if not marcada:                       # ya estaba marcada: estrella() la desmarcó; se vuelve a marcar
            marcada, rid = estrella(did, email)
        if recetario_id:
            actuales = [x for x in obtener(rid, email)["recetarios"] if con().execute("SELECT 1 FROM recetarios WHERE id=? AND propietario IS NULL", (x,)).fetchone()]
            fijar_recetarios(rid, actuales + [int(recetario_id)], email)
        return rid

def colocar_por_nombre(rid, nombres, email):
    """Asocia la receta a los recetarios genéricos con esos nombres o rutas («Marta › Dulce»); uno o varios; sin distinguir mayúsculas. Devuelve (puestos, no_encontrados)."""
    if isinstance(nombres, str): nombres = nombres.split("\n")
    nombres = [str(n).strip() for n in (nombres or []) if str(n).strip() and str(n).strip().lower() != "pendiente de clasificar"]
    puestos, faltan = [], []
    with CERROJO:
        gen = [r for r in recetarios(email) if r["generico"]]
        ids = [x for x in obtener(rid, email)["recetarios"] if any(g["id"] == x for g in gen)]
        for n in nombres:
            m = [g for g in gen if g["ruta"].lower() == n.lower()] or [g for g in gen if g["nombre"].lower() == n.lower()]
            if len(m) == 1: ids.append(m[0]["id"]); puestos.append(m[0]["ruta"])
            else: faltan.append(n)
        if puestos: fijar_recetarios(rid, ids, email)
    return puestos, faltan

def nombres_principales(email):
    """Para el atajo, primer nivel: «Pendiente de clasificar» y los recetarios compartidos de primer nivel."""
    return ["Pendiente de clasificar"] + [r["ruta"] for r in recetarios(email) if r["generico"] and not r["padre"]]

def subrutas(email, en):
    """Para el atajo, segundo nivel: (hay_hijos, lista). Si el recetario «en» (ruta o nombre) tiene subrecetarios, la lista es él mismo («guardar aquí») y todos sus descendientes con su ruta;
    si no, solo él."""
    en = (en or "").strip(); gen = [r for r in recetarios(email) if r["generico"]]
    m = [g for g in gen if g["ruta"].lower() == en.lower()] or [g for g in gen if g["nombre"].lower() == en.lower()]
    if len(m) != 1: return False, [en] if en else []
    raiz = m[0]; resto = []
    def baja(i):
        for g in gen:
            if g["padre"] == i: resto.append(g["ruta"]); baja(g["id"])
    baja(raiz["id"])
    return bool(resto), [raiz["ruta"]] + resto

def total_recetas(email): return con().execute("SELECT COUNT(*) FROM recetas WHERE espacio=?", (espacio(email),)).fetchone()[0]

def nombres_recetarios(email):
    """Para el atajo: «Pendiente de clasificar» y los recetarios genéricos, en orden."""
    return ["Pendiente de clasificar"] + [r["ruta"] for r in recetarios(email) if r["generico"]]

# ------------------------------------------------------------------ renombrar y eliminar recetarios (solo los compartidos; las recetas nunca se borran)
def _generico(rid, email):
    r = con().execute("SELECT * FROM recetarios WHERE id=? AND espacio=? AND propietario IS NULL", (int(rid), espacio(email))).fetchone()
    if not r: raise ValueError("ese recetario no existe")
    return r

def renombrar_recetario(rid, nombre, email):
    nombre = (nombre or "").strip()[:60]
    if not nombre: raise ValueError("nombre vacío")
    with CERROJO:
        r = _generico(rid, email)
        if con().execute("SELECT 1 FROM recetarios WHERE espacio=? AND propietario IS NULL AND padre IS ? AND lower(nombre)=lower(?) AND id<>?", (r["espacio"], r["padre"], nombre, r["id"])).fetchone():
            raise ValueError("ya existe un recetario con ese nombre aquí")
        con().execute("UPDATE recetarios SET nombre=? WHERE id=?", (nombre, r["id"]))

def mover_recetario(rid, padre, email):
    """Mueve un recetario compartido (con todos sus subrecetarios) a otro padre, o al primer nivel (padre vacío). Máximo 3 niveles; no puede meterse dentro de sí mismo ni de sus subrecetarios."""
    with CERROJO:
        r = _generico(rid, email); c = con(); esp = espacio(email); padre = int(padre) if padre else None
        def hijos(i): return [x["id"] for x in c.execute("SELECT id FROM recetarios WHERE padre=? AND espacio=? AND propietario IS NULL", (i, esp))]
        def sub(i): return [i] + [y for h in hijos(i) for y in sub(h)]
        def altura(i): return 1 + max([altura(h) for h in hijos(i)] or [0])
        def profundidad(i):
            n, q = 0, i
            while q and n < 8: n += 1; q = (c.execute("SELECT padre FROM recetarios WHERE id=?", (q,)).fetchone() or {"padre": None})["padre"]
            return n
        if padre:
            if not c.execute("SELECT 1 FROM recetarios WHERE id=? AND espacio=? AND propietario IS NULL", (padre, esp)).fetchone(): raise ValueError("el recetario de destino no existe")
            if padre in sub(r["id"]): raise ValueError("no se puede mover dentro de sí mismo ni de sus subrecetarios")
        if profundidad(padre) + altura(r["id"]) > 3: raise ValueError("como máximo 3 niveles de recetarios: este con sus subrecetarios no cabe ahí")
        if c.execute("SELECT 1 FROM recetarios WHERE espacio=? AND propietario IS NULL AND padre IS ? AND lower(nombre)=lower(?) AND id<>?", (esp, padre, r["nombre"], r["id"])).fetchone(): raise ValueError("ya existe un recetario con ese nombre en el destino")
        c.execute("UPDATE recetarios SET padre=? WHERE id=?", (padre, r["id"]))
def borrar_recetario(rid, email):
    """Elimina el recetario (debe estar sin subrecetarios). Sus recetas NO se borran: las que se queden sin recetario vuelven a «Pendiente de clasificar». Devuelve cuántas recetas había."""
    with CERROJO:
        r = _generico(rid, email); c = con()
        if c.execute("SELECT 1 FROM recetarios WHERE padre=?", (r["id"],)).fetchone(): raise ValueError("tiene subrecetarios: elimínalos o vacíalos antes")
        recetas = [x[0] for x in c.execute("SELECT receta_id FROM recetario_receta WHERE recetario_id=?", (r["id"],))]
        c.execute("DELETE FROM recetario_receta WHERE recetario_id=?", (r["id"],)); c.execute("DELETE FROM recetarios WHERE id=?", (r["id"],))
        for x in recetas:
            if not c.execute("SELECT 1 FROM recetario_receta WHERE receta_id=?", (x,)).fetchone(): asociar(x, recetario_propio(email), email)
        return len(recetas)

def reabrir_traducciones():
    """Una sola vez (tras mejorar la detección de idioma): las recetas ya revisadas y sin adaptar vuelven a revisarse."""
    return con().execute("UPDATE recetas SET trad_intento=0 WHERE trad_intento=9 AND COALESCE(adaptada,'')=''").rowcount
def pendientes_traducir(n=5): return [r["id"] for r in con().execute("SELECT id FROM recetas WHERE COALESCE(trad_intento,0)=0 ORDER BY id DESC LIMIT ?", (n,))]
def marcar_traduccion(rid, valor): con().execute("UPDATE recetas SET trad_intento=? WHERE id=?", (valor, rid))

# ------------------------------------------------------------------ fotos de las propuestas de Descubrir (las miniaturas de Instagram y TikTok caducan)
DIR_IMG_D = os.path.join(os.environ.get("DATA_DIR", "/data"), "img_d")
def guardar_foto_descubrir(url, datos):
    """Guarda la foto de una propuesta y devuelve su nombre (o '' si no es una imagen válida)."""
    import hashlib
    ext, _ = _tipo_imagen(datos or b"")
    if not ext or len(datos) > 3_000_000: return ""
    h = hashlib.sha1(url.encode()).hexdigest()[:16]; os.makedirs(DIR_IMG_D, exist_ok=True)
    open(os.path.join(DIR_IMG_D, "%s.%s" % (h, ext)), "wb").write(datos); return h
def leer_foto_descubrir(h):
    h = re.sub(r"[^a-f0-9]", "", h or "")[:16]
    if h and os.path.isdir(DIR_IMG_D):
        for f in os.listdir(DIR_IMG_D):
            if f.split(".")[0] == h:
                b = open(os.path.join(DIR_IMG_D, f), "rb").read(); return b, _tipo_imagen(b)[1]
    return None, None

def foto_buena(d):
    """Portada utilizable: guardada en el servidor o miniatura de YouTube (las demás direcciones externas caducan)."""
    f = d.get("foto") or ""
    return f.startswith("/dimg/") or "i.ytimg.com" in f
def propuestas_sin_foto(n=1):
    out = []
    for r in con().execute("SELECT id, espacio, datos FROM descubrir ORDER BY id DESC"):
        d = json.loads(r["datos"])
        if not foto_buena(d) and (d.get("foto_t") or 0) < 3: out.append(r["id"])
        if len(out) >= n: break
    return out
def reabrir_fotos():
    """Al arrancar: las recetas sin foto vuelven a tener intentos (con los nuevos orígenes de portada)."""
    return con().execute("UPDATE recetas SET img_intento=0 WHERE (imagen IS NULL OR imagen='' OR imagen NOT LIKE '/img/%') AND img_intento>=3").rowcount
def descubrir_datos(did, email):
    r = con().execute("SELECT datos FROM descubrir WHERE id=? AND (espacio IS NULL OR espacio=?)", (did, amb(email))).fetchone()
    return json.loads(r["datos"]) if r else None
def descubrir_actualizar(did, email, campos):
    d = descubrir_datos(did, email)
    if d is None: return False
    d.update(campos); con().execute("UPDATE descubrir SET datos=? WHERE id=?", (json.dumps(d, ensure_ascii=False), did)); return True

def guardar_nutricion(rid, email, n):
    if not obtener(rid, email): return False
    con().execute("UPDATE recetas SET nutricion=? WHERE id=?", (json.dumps(n, ensure_ascii=False), rid)); return True

def pendientes_nutricion(n=1):
    """Recetas con ingredientes y sin valores nutricionales (hasta 3 intentos), las más nuevas primero."""
    return [r["id"] for r in con().execute("SELECT id FROM recetas WHERE (nutricion='' OR nutricion IS NULL) AND COALESCE(nutri_intento,0)<3 AND ingredientes LIKE '%,%' ORDER BY id DESC LIMIT ?", (n,))]
def datos_nutricion(rid):
    r = con().execute("SELECT titulo, ingredientes, raciones, texto_original, nutricion FROM recetas WHERE id=?", (rid,)).fetchone()
    return dict(r) if r else None
def guardar_nutricion_id(rid, n): con().execute("UPDATE recetas SET nutricion=? WHERE id=?", (json.dumps(n, ensure_ascii=False), rid))
def intento_nutricion(rid, delta): con().execute("UPDATE recetas SET nutri_intento=MAX(0,COALESCE(nutri_intento,0)+?) WHERE id=?", (delta, rid))
