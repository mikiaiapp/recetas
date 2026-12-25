"""Página pública de una receta compartida (solo lectura, enlace único e imposible de adivinar). Imprimible: desde el navegador se puede guardar como PDF."""
import html

def _e(x): return html.escape(str(x or ""), quote=True)

def pagina(r, token):
    ing = "".join("<li>%s</li>" % _e(i) for i in r.get("ingredientes") or [])
    pas = "".join("<li>%s</li>" % _e(p) for p in r.get("pasos") or [])
    foto = '<img class="foto" src="/r/%s/foto" alt="">' % _e(token) if str(r.get("imagen") or "").startswith("/img/") else ""
    meta = " · ".join(x for x in (("@" + str(r["autor"]).lstrip("@")) if r.get("autor") else "", r.get("plataforma"), r.get("tiempo"), r.get("raciones")) if x)
    orig = ('<p class="orig">Vídeo o publicación original: <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></p>' % (_e(r["url"]), _e(r["url"][:70]))) if str(r.get("url") or "").startswith("http") else ""
    n = r.get("nutricion") if isinstance(r.get("nutricion"), dict) else None
    nut = ""
    if n and n.get("kcal") is not None:
        f = lambda v: str(round(float(v or 0), 1)).replace(".0", "").replace(".", ",")
        U = {"kcal": 700, "grasas": 25, "saturadas": 7, "azucares": 15, "sal": 1.5}
        filas = [("Energía", f(n.get("kcal")) + " kcal", "kcal", 0), ("Grasas", f(n.get("grasas")) + " g", "grasas", 0), ("de las cuales saturadas", f(n.get("saturadas")) + " g", "saturadas", 1), ("Carbohidratos", f(n.get("carbohidratos")) + " g", None, 0),
                 ("de los cuales azúcares", f(n.get("azucares")) + " g", "azucares", 1), ("Fibra", f(n.get("fibra")) + " g", None, 0), ("Proteínas", f(n.get("proteinas")) + " g", None, 0), ("Sal", f(n.get("sal")) + " g", "sal", 0)]
        def alto(k):
            try: return bool(k) and float(n.get(k) or 0) > U[k]
            except (TypeError, ValueError): return False
        hay = any(alto(k) for _, _, k, _ in filas)
        nut = "<h2>Valores nutricionales <small>por ración%s</small></h2><table>%s</table>%s" % (" · estimación" if n.get("estimado") is not False else "", "".join('<tr class="%s"><td>%s</td><td><b%s>%s</b></td></tr>' % ("sub" if s else "", a, ' class="alto"' if alto(k) else "", b) for a, b, k, s in filas),
                                                                                                 '<p class="alto" style="font-size:.8rem;margin:6px 0 0">En rojo: por encima de lo aconsejable por ración en una dieta saludable (orientativo).</p>' if hay else "")
    return """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>%(t)s</title><meta property="og:title" content="%(t)s"><meta property="og:type" content="article">
<style>
:root{--bg:#f6f1e7;--ink:#1a1a1a;--lima:#8dc63f;--mut:#6b655a}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:720px;margin:0 auto;padding:18px 18px 60px}h1{font-family:"Arial Black",Arial,sans-serif;text-transform:uppercase;font-size:1.7rem;line-height:1.1;letter-spacing:-.02em;margin:14px 0 4px}h1::after{content:"";display:block;width:44px;height:5px;background:var(--lima);margin-top:10px}
.foto{width:100%%;max-height:420px;object-fit:cover;border-radius:6px;display:block}.meta{color:var(--mut);font-size:.9rem;margin:10px 0 0}
h2{font-family:"Arial Black",Arial,sans-serif;text-transform:uppercase;font-size:1rem;margin:26px 0 8px;border-top:3px solid var(--ink);padding-top:8px}
ul,ol{padding-left:1.3rem;margin:0}li{margin-bottom:7px}.orig{margin-top:26px;font-size:.9rem;color:var(--mut);word-break:break-all}.orig a{color:var(--ink)}
.acciones{margin-top:26px}button{font:inherit;font-weight:700;border:1px solid var(--ink);background:var(--lima);color:var(--ink);padding:.65rem 1.1rem;border-radius:8px;box-shadow:0 4px 0 var(--ink);cursor:pointer}
tr.sub td:first-child{padding-left:14px;color:var(--mut);font-size:.92em}.alto{color:#c0262d}b.alto{font-weight:900}
table{border-collapse:collapse;width:100%%;max-width:340px}td{padding:4px 0;border-bottom:1px solid #ddd5c3}td:last-child{text-align:right}h2 small{font:400 .72rem Arial;text-transform:none;color:var(--mut)}.bt{display:inline-block;font-weight:700;border:1px solid var(--ink);background:var(--lima);color:var(--ink);padding:.65rem 1.1rem;border-radius:8px;box-shadow:0 4px 0 var(--ink);text-decoration:none}
footer{margin-top:34px;color:var(--mut);font-size:.8rem}@media print{body{background:#fff}.acciones,footer{display:none}main{padding:0}h1{font-size:1.4rem}}
</style></head><body><main>%(foto)s<h1>%(t)s</h1><p class="meta">%(meta)s</p>
%(ing)s%(nut)s%(pas)s%(notas)s%(orig)s
<div class="acciones"><a class="bt" href="/r/%(tok)s/pdf"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" style="vertical-align:-3px;margin-right:6px"><path d="M6 2h9l5 5v15H6zM14 2v6h6M9 18c3-2 5-8 4-8s-1 5 4 6"/></svg>Descargar PDF</a> <button onclick="window.print()">Imprimir</button></div>
<footer>Receta compartida desde la app Recetas · enlace privado</footer></main></body></html>""" % {
        "t": _e(r.get("titulo")), "tok": _e(token), "nut": nut, "foto": foto, "meta": _e(meta),
        "ing": ("<h2>Ingredientes</h2><ul>%s</ul>" % ing) if ing else "", "pas": ("<h2>Preparación</h2><ol>%s</ol>" % pas) if pas else "",
        "notas": ("<h2>Notas</h2><p>%s</p>" % _e(r["notas"]).replace("\n", "<br>")) if r.get("notas") else "", "orig": orig}
