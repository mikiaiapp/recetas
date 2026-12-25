"""PDF de una receta y libros de recetas (portada, índice con enlaces y números de página, separadores por sección y una página por receta) con ReportLab.
Diseño: verde bosque, dorado y granate sobre crema. Solo usa fuentes estándar de PDF (Times y Helvetica); los símbolos que no admiten se sustituyen."""
import io, re, time
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

W, H = A4
VERDE, ORO, GRANATE = (0.118, 0.290, 0.227), (0.722, 0.502, 0.184), (0.545, 0.184, 0.235)
CREMA, CAJA, GRIS, TINTA = (0.965, 0.945, 0.906), (0.933, 0.945, 0.918), (0.42, 0.40, 0.36), (0.10, 0.10, 0.10)
MARGEN = 42
ROJO = (0.753, 0.149, 0.176)
UMBRAL = {"kcal": 700, "grasas": 25, "saturadas": 7, "azucares": 15, "sal": 1.5}      # por ración; aviso orientativo (dieta saludable)
SECCIONES = [("entrante", "Entrantes", VERDE), ("primero", "Primeros", (0.48, 0.34, 0.10)), ("segundo", "Segundos", GRANATE), ("postre", "Postres", GRANATE), ("", "Otras recetas", VERDE)]
_SUST = {"→": "->", "←": "<-", "≥": ">=", "≤": "<=", "≈": "~", "×": "x", "✓": "", "★": "", "☆": "", "’": "'", "‘": "'", "–": "-", "—": "-", "…": "..."}


def T(s):
    """Texto apto para las fuentes estándar (cp1252): sin emojis ni símbolos raros."""
    s = "".join(_SUST.get(ch, ch) for ch in str(s or ""))
    return re.sub(r"\s+", " ", s.encode("cp1252", "ignore").decode("cp1252")).strip()


def foto(datos, ancho, alto=None, calidad=78):
    """Imagen reducida y recortada al centro (relación ancho:alto) lista para dibujar; None si no hay o no es válida."""
    if not datos: return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(datos)).convert("RGB")
        if alto:
            r = ancho / alto; w, h = im.size
            if w / h > r: nw = int(h * r); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
            else: nh = int(w / r); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        px = int(ancho * 3.2); im.thumbnail((px, int(px * (alto / ancho)) if alto else px))
        b = io.BytesIO(); im.save(b, "JPEG", quality=calidad, optimize=True); b.seek(0); return ImageReader(b)
    except Exception:
        return None


def rellenar(c, rgb): c.setFillColorRGB(*rgb)
def trazo(c, rgb): c.setStrokeColorRGB(*rgb)


def foto_redonda(c, img, x, y, w, h, r=7, borde=True):
    if img is None:
        rellenar(c, (0.90, 0.88, 0.82)); c.roundRect(x, y, w, h, r, fill=1, stroke=0); rellenar(c, GRIS); c.setFont("Helvetica", 8); c.drawCentredString(x + w / 2, y + h / 2, "Sin foto"); return
    c.saveState(); p = c.beginPath(); p.roundRect(x, y, w, h, r); c.clipPath(p, stroke=0, fill=0); c.drawImage(img, x, y, w, h); c.restoreState()
    if borde: trazo(c, (0.85, 0.82, 0.75)); c.setLineWidth(0.8); c.roundRect(x, y, w, h, r, fill=0, stroke=1)


def texto_ajustado(c, texto, fuente, tam, x, y, ancho, interlineado, color=TINTA, centro=False, maximo=None):
    """Dibuja un párrafo; devuelve la y justo después de la última línea."""
    rellenar(c, color); c.setFont(fuente, tam)
    lineas = simpleSplit(T(texto), fuente, tam, ancho)
    for k, l in enumerate(lineas[:maximo] if maximo else lineas):
        (c.drawCentredString(x + ancho / 2, y, l) if centro else c.drawString(x, y, l)); y -= interlineado
    return y


def alto_texto(texto, fuente, tam, ancho, interlineado): return len(simpleSplit(T(texto), fuente, tam, ancho)) * interlineado


def seccion_de(r):
    p = (r.get("plato") or "").lower()
    return p if p in ("entrante", "primero", "segundo", "postre") else ""


def boton_origen(r):
    u = str(r.get("url") or "").lower()
    for clave, txt in (("instagram", "Ver el reel en Instagram"), ("tiktok", "Ver el vídeo en TikTok"), ("youtu", "Ver el vídeo en YouTube"), ("facebook", "Ver la publicación en Facebook"), ("fb.watch", "Ver la publicación en Facebook")):
        if clave in u: return txt
    return "Ver la receta original"


def pie(c, izq, pagina):
    trazo(c, ORO); c.setLineWidth(0.7); c.line(MARGEN, 48, W - MARGEN, 48)
    rellenar(c, GRIS); c.setFont("Helvetica", 7.5); c.drawString(MARGEN, 36, T(izq)[:90]); c.drawRightString(W - MARGEN, 36, str(pagina))


def fondo(c, rgb): c.oscuro = rgb == VERDE; rellenar(c, rgb); c.rect(0, 0, W, H, fill=1, stroke=0)


class Lienzo(canvas.Canvas):
    """Canvas que firma cada página al cerrarla, con las direcciones pulsables."""
    oscuro = False

    def showPage(self):
        partes = (("Creado por ", None), ("https://mafede.i234.me", True), (" desde la web ", None), ("https://recetas.mafede.i234.me", True))
        self.saveState(); rellenar(self, (0.86, 0.90, 0.87) if self.oscuro else GRIS); self.setFont("Helvetica", 7.5)
        x = (W - self.stringWidth("".join(t for t, _ in partes), "Helvetica", 7.5)) / 2
        for t, enlace in partes:
            ancho = self.stringWidth(t, "Helvetica", 7.5); self.drawString(x, 20, t)
            if enlace: self.linkURL(t, (x, 18, x + ancho, 28), relative=0)
            x += ancho
        self.restoreState(); self.oscuro = False
        super().showPage()


# ------------------------------------------------------------------ página de receta
def pagina_receta(c, r, pagina, num=None, pie_txt="", img=None, imagenes_leer=None):
    """Dibuja una receta (puede ocupar varias páginas). Devuelve la página en la que acaba."""
    fondo(c, CREMA); rellenar(c, VERDE); c.rect(0, H - 10, W, 10, fill=1, stroke=0)
    if pie_txt: pie(c, pie_txt, pagina)
    x0 = MARGEN; y = H - 60; tx = x0
    if num is not None:
        rellenar(c, VERDE); c.circle(x0 + 20, y - 6, 20, fill=1, stroke=0); rellenar(c, (1, 1, 1)); c.setFont("Times-Bold", 17); c.drawCentredString(x0 + 20, y - 12, str(num)); tx = x0 + 52
    sec = {"entrante": "Entrante", "primero": "Primero", "segundo": "Segundo", "postre": "Postre"}.get((r.get("plato") or "").lower(), "")
    cab = " · ".join(x for x in (sec, ("@" + str(r["autor"]).lstrip("@")) if r.get("autor") else "", "sin horno" if r.get("sin_horno") else "", (r.get("tipo") or "")) if x).upper()
    rellenar(c, VERDE); c.setFont("Helvetica-Bold", 8); c.drawString(tx, y + 5, T(cab)[:80])
    ancho_t = W - MARGEN - tx
    y = texto_ajustado(c, r.get("titulo"), "Times-Bold", 21, tx, y - 14, ancho_t, 24, VERDE)
    sub = " · ".join(x for x in (("Tiempo: " + str(r["tiempo"])) if r.get("tiempo") else "", ("Raciones: " + str(r["raciones"])) if r.get("raciones") else "") if x)
    if sub: y = texto_ajustado(c, sub, "Helvetica", 8.5, tx, y - 1, ancho_t, 11, GRIS)
    y = min(y, H - 100) - 6
    trazo(c, ORO); c.setLineWidth(1.2); c.line(x0, y, W - MARGEN, y); y -= 16
    # columna izquierda: foto + pie + botón; derecha: ingredientes y nutrición
    wf = 222; hf = 276; xf = x0; yf = y - hf
    foto_redonda(c, img, xf, yf, wf, hf, 9)
    cred = "Foto: portada del vídeo de @%s" % str(r["autor"]).lstrip("@") if r.get("autor") else "Foto de la receta"
    rellenar(c, GRIS); c.setFont("Helvetica-Oblique", 7); c.drawString(xf, yf - 10, T(cred)[:70])
    yb = yf - 36
    if str(r.get("url") or "").startswith("http"):
        rellenar(c, GRANATE); c.roundRect(xf, yb, wf, 22, 5, fill=1, stroke=0); rellenar(c, (1, 1, 1)); c.setFont("Helvetica-Bold", 9.5); c.drawCentredString(xf + wf / 2, yb + 7, T(boton_origen(r)))
        c.linkURL(str(r["url"]), (xf, yb, xf + wf, yb + 22), relative=0)
    else: yb = yf - 12
    xr = x0 + wf + 22; wr = W - MARGEN - xr; ing = [T(i) for i in r.get("ingredientes") or [] if T(i)]
    h_ing = 30 + sum(alto_texto("•  " + i, "Helvetica", 9.2, wr - 28, 12) + 3 for i in ing) + 8
    rellenar(c, CAJA); c.roundRect(xr, y - h_ing, wr, h_ing, 9, fill=1, stroke=0); trazo(c, (0.80, 0.86, 0.82)); c.setLineWidth(0.8); c.roundRect(xr, y - h_ing, wr, h_ing, 9, fill=0, stroke=1)
    rellenar(c, VERDE); c.setFont("Times-Bold", 13); c.drawString(xr + 14, y - 20, "Ingredientes"); yy = y - 36
    for i in ing: yy = texto_ajustado(c, "•  " + i, "Helvetica", 9.2, xr + 14, yy, wr - 28, 12, TINTA) - 3
    yr = y - h_ing - 10
    n = r.get("nutricion") or None
    if isinstance(n, dict) and n.get("kcal") is not None:
        f = lambda v: str(round(float(v), 1)).replace(".0", "").replace(".", ",")
        filas = [("Energía", f(n.get("kcal")) + " kcal", "kcal", 0), ("Grasas", f(n.get("grasas", 0)) + " g", "grasas", 0), ("de las cuales saturadas", f(n.get("saturadas", 0)) + " g", "saturadas", 1), ("Carbohidratos", f(n.get("carbohidratos", 0)) + " g", None, 0),
                 ("de los cuales azúcares", f(n.get("azucares", 0)) + " g", "azucares", 1), ("Fibra", f(n.get("fibra", 0)) + " g", None, 0), ("Proteínas", f(n.get("proteinas", 0)) + " g", None, 0), ("Sal", f(n.get("sal", 0)) + " g", "sal", 0)]
        def alto(k):
            try: return bool(k) and float(n.get(k) or 0) > UMBRAL[k]
            except (TypeError, ValueError): return False
        hay = any(alto(k) for _, _, k, _ in filas)
        hn = 40 + len(filas) * 13 + (12 if hay else 0)
        if yr - hn > 60:
            rellenar(c, (1, 1, 1)); c.roundRect(xr, yr - hn, wr, hn, 9, fill=1, stroke=0); trazo(c, (0.85, 0.82, 0.75)); c.roundRect(xr, yr - hn, wr, hn, 9, fill=0, stroke=1)
            rellenar(c, VERDE); c.setFont("Times-Bold", 11.5); c.drawString(xr + 14, yr - 18, "Valores nutricionales")
            rellenar(c, GRIS); c.setFont("Helvetica-Oblique", 7); c.drawRightString(xr + wr - 14, yr - 18, "por ración" + (" · estimación" if n.get("estimado") is not False else ""))
            yy = yr - 33
            for a_, b_, k_, sub in filas:
                rojo = alto(k_)
                rellenar(c, GRIS if sub else TINTA); c.setFont("Helvetica", 8.6 if sub else 8.8); c.drawString(xr + 14 + (10 if sub else 0), yy, a_)
                rellenar(c, ROJO if rojo else TINTA); c.setFont("Helvetica-Bold", 8.8); c.drawRightString(xr + wr - 14, yy, b_); yy -= 13
            if hay: rellenar(c, ROJO); c.setFont("Helvetica-Oblique", 6.8); c.drawString(xr + 14, yy - 1, "En rojo: por encima de lo aconsejable por ración (orientativo)")
            yr -= hn + 10
    y = min(yb - 18, yr) - 6
    # pasos
    pasos = [T(p) for p in r.get("pasos") or [] if T(p)]
    def titulo_pasos(yv, cont=False):
        rellenar(c, VERDE); c.setFont("Times-Bold", 14); c.drawString(x0, yv, "Paso a paso" + (" (continuación)" if cont else "")); return yv - 20
    if pasos:
        y = titulo_pasos(y)
        for k, p in enumerate(pasos, 1):
            h = alto_texto(p, "Helvetica", 10, W - 2 * MARGEN - 22, 13.2)
            if y - h < 72:
                c.showPage(); pagina += 1; fondo(c, CREMA); rellenar(c, VERDE); c.rect(0, H - 10, W, 10, fill=1, stroke=0)
                if pie_txt: pie(c, pie_txt, pagina)
                y = titulo_pasos(H - 60, True)
            rellenar(c, GRANATE); c.setFont("Helvetica", 10); c.drawString(x0 + 4, y, "%d." % k)
            y = texto_ajustado(c, p, "Helvetica", 10, x0 + 22, y, W - 2 * MARGEN - 22, 13.2, TINTA) - 5
    notas = T(r.get("notas"))
    if notas:
        h = alto_texto("Nota: " + notas, "Helvetica-Oblique", 8.5, W - 2 * MARGEN - 28, 11.5) + 18
        if y - h < 62:
            c.showPage(); pagina += 1; fondo(c, CREMA); rellenar(c, VERDE); c.rect(0, H - 10, W, 10, fill=1, stroke=0)
            if pie_txt: pie(c, pie_txt, pagina)
            y = H - 60
        rellenar(c, (0.99, 0.975, 0.94)); c.roundRect(x0, y - h + 4, W - 2 * MARGEN, h, 8, fill=1, stroke=0); trazo(c, (0.88, 0.84, 0.70)); c.roundRect(x0, y - h + 4, W - 2 * MARGEN, h, 8, fill=0, stroke=1)
        texto_ajustado(c, "Nota: " + notas, "Helvetica-Oblique", 8.5, x0 + 14, y - 11, W - 2 * MARGEN - 28, 11.5, GRIS)
    return pagina


def pdf_receta(r, imagen_bytes=None):
    """PDF de una sola receta (para compartir)."""
    b = io.BytesIO(); c = Lienzo(b, pagesize=A4); c.setTitle(T(r.get("titulo")) or "Receta"); c.setAuthor("Recetas")
    pagina_receta(c, r, 1, None, "Receta compartida desde la app Recetas", foto(imagen_bytes, 222, 276)); c.save(); return b.getvalue()


# ------------------------------------------------------------------ libro
def _indice_paginas(n_items):
    """Páginas que ocupa el índice (dos columnas de 17 entradas, más las cabeceras de sección)."""
    return max(1, -(-n_items // 34))


def libro(titulo, recetas, imagenes, subtitulo=""):
    """PDF de un libro. `recetas`: lista de recetas (dict); `imagenes`: {id: bytes}. Se dibuja dos veces para que el índice lleve los números de página reales."""
    grupos = []
    for clave, nombre, color in SECCIONES:
        rs = [r for r in recetas if seccion_de(r) == clave]
        if rs: grupos.append((clave, nombre, color, rs))
    con_sep = len(grupos) > 1
    imgs = {r["id"]: foto(imagenes.get(r["id"]), 222, 276) for r in recetas}
    mini = {r["id"]: foto(imagenes.get(r["id"]), 34, 34, 70) for r in recetas}
    def dibujar(numeros):
        b = io.BytesIO(); c = Lienzo(b, pagesize=A4); c.setTitle(T(titulo)); c.setAuthor("Recetas"); pie_t = T(titulo)
        pag = [1]; reg = {}; sec_pag = {}
        # portada
        fondo(c, VERDE); mosaico = [imagenes.get(r["id"]) for r in recetas if imagenes.get(r["id"])][:6]
        if mosaico:
            tw = W / len(mosaico)
            for k, d in enumerate(mosaico):
                im = foto(d, tw, 330, 72)
                if im: c.drawImage(im, k * tw, H - 330, tw, 330)
        rellenar(c, ORO); c.rect(0, H - 334, W, 4, fill=1, stroke=0)
        y = H - 400; y = texto_ajustado(c, titulo, "Times-Bold", 34, 60, y, W - 120, 40, (1, 1, 1), True)
        rellenar(c, (0.91, 0.85, 0.66)); c.setFont("Times-Italic", 15); c.drawCentredString(W / 2, y - 8, T(subtitulo or "%d recetas" % len(recetas)))
        rellenar(c, (1, 1, 1)); c.setFont("Helvetica-Bold", 9.5); c.drawCentredString(W / 2, y - 34, T(" · ".join(g[1] for g in grupos if g[0])) or "")
        sel = [r for r in recetas if imagenes.get(r["id"])][:4]
        if sel:
            tw = 118; gap = 14; x = (W - (len(sel) * tw + (len(sel) - 1) * gap)) / 2
            for r in sel: foto_redonda(c, foto(imagenes.get(r["id"]), tw, 150), x, y - 220, tw, 150, 8); x += tw + gap
        rellenar(c, (0.86, 0.90, 0.87)); c.setFont("Helvetica", 8.5)
        for k, l in enumerate(simpleSplit("Cada receta con su foto, ingredientes, valores nutricionales y paso a paso. La foto es la portada del vídeo de su autor; en cada página va el enlace para verlo.", "Helvetica", 8.5, 400)): c.drawCentredString(W / 2, y - 250 - k * 11, l)
        c.showPage(); pag[0] += 1
        # índice
        entradas = sum(len(g[3]) for g in grupos); n_ind = _indice_paginas(entradas + len(grupos) if con_sep else entradas)
        primera_receta = 2 + n_ind + (len(grupos) if con_sep else 0) if False else None
        fondo(c, CREMA); items = []
        for clave, nombre, color, rs in grupos:
            items.append(("h", nombre, color, None)); items += [("r", r, color, None) for r in rs]
        col_w = (W - 2 * MARGEN - 30) / 2; x = MARGEN; ytop = H - 150; y = ytop; col = 0; pagina_i = 0
        def cab_indice(c):
            fondo(c, CREMA); rellenar(c, VERDE); c.setFont("Times-Bold", 30); c.drawString(MARGEN, H - 70, "Índice")
            rellenar(c, GRIS); c.setFont("Times-Italic", 10); c.drawString(MARGEN, H - 92, T("%s. Toca un título para ir a la receta." % ", ".join("%d %s" % (len(g[3]), g[1].lower()) for g in grupos)))
            trazo(c, ORO); c.setLineWidth(1); c.line(MARGEN, H - 106, W - MARGEN, H - 106); pie(c, pie_t, pag[0])
        cab_indice(c)
        for tipo, it, color, _ in items:
            alto = 30 if tipo == "h" else max(34, 12 * len(simpleSplit(T("00. " + it.get("titulo", "")), "Helvetica", 8.6, col_w - 80)) + 14)
            if y - alto < 70:
                if col == 0: col = 1; x = MARGEN + col_w + 30; y = ytop
                else: c.showPage(); pag[0] += 1; cab_indice(c); col = 0; x = MARGEN; y = ytop
            if tipo == "h":
                rellenar(c, color); c.setFont("Helvetica-Bold", 11); c.drawString(x, y - 12, T(it).upper()); y -= 30
            else:
                r = it; foto_redonda(c, mini[r["id"]], x, y - 30, 30, 30, 5, True)
                rid = r["id"]; num = numeros.get(("n", rid), 0); pg = numeros.get(("p", rid), 0)
                lineas = simpleSplit(T("%d. %s" % (num, r.get("titulo", ""))), "Helvetica", 8.6, col_w - 80); rellenar(c, TINTA); c.setFont("Helvetica", 8.6)
                yy = y - 12 - (30 - 12 * len(lineas)) / 4
                for l in lineas[:3]: c.drawString(x + 40, yy, l); yy -= 11
                rellenar(c, color); c.setFont("Helvetica-Bold", 9); c.drawRightString(x + col_w, y - 16, str(pg) if pg else "")
                c.linkRect("", "r%s" % rid, (x, y - 32, x + col_w, y + 2), relative=0); y -= alto
        c.showPage(); pag[0] += 1
        # secciones y recetas
        n = 0
        for clave, nombre, color, rs in grupos:
            if con_sep:
                fondo(c, VERDE); a = pag[0] + 1; fin_est = numeros.get(("s", clave), "")
                rellenar(c, (1, 1, 1)); c.setFont("Times-Bold", 46); c.drawCentredString(W / 2, H * 0.58, T(nombre))
                rellenar(c, (0.91, 0.85, 0.66)); c.setFont("Helvetica", 11.5); c.drawCentredString(W / 2, H * 0.58 - 28, T("%d receta%s · páginas %s" % (len(rs), "" if len(rs) == 1 else "s", numeros.get(("s", clave), ""))))
                tres = [r for r in rs if imagenes.get(r["id"])][:3]
                if tres:
                    tw = 150; gap = 16; x = (W - (len(tres) * tw + (len(tres) - 1) * gap)) / 2
                    for r in tres:
                        foto_redonda(c, foto(imagenes.get(r["id"]), tw, 190), x, H * 0.58 - 290, tw, 190, 8)
                        rellenar(c, (0.86, 0.90, 0.87)); c.setFont("Helvetica-Oblique", 7.5)
                        for k, l in enumerate(simpleSplit(T(r.get("titulo")), "Helvetica-Oblique", 7.5, tw)[:2]): c.drawCentredString(x + tw / 2, H * 0.58 - 306 - k * 9, l)
                        x += tw + gap
                pie(c, pie_t, pag[0]); c.showPage(); pag[0] += 1
            ini = pag[0]
            for r in rs:
                n += 1; rid = r["id"]; c.bookmarkPage("r%s" % rid); reg[("p", rid)] = pag[0]; reg[("n", rid)] = n
                pag[0] = pagina_receta(c, r, pag[0], n, pie_t + (" · " + nombre if clave else ""), imgs[rid]); c.showPage(); pag[0] += 1
            sec_pag[("s", clave)] = "%d-%d" % (ini, pag[0] - 1)
        c.save(); reg.update(sec_pag); return b.getvalue(), reg
    _, reg = dibujar({})
    final, _ = dibujar(reg)
    return final
