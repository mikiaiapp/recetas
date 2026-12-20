"""Página pública de una receta compartida (solo lectura, enlace único e imposible de adivinar). Imprimible: desde el navegador se puede guardar como PDF."""
import html

def _e(x): return html.escape(str(x or ""), quote=True)

def pagina(r, token):
    ing = "".join("<li>%s</li>" % _e(i) for i in r.get("ingredientes") or [])
    pas = "".join("<li>%s</li>" % _e(p) for p in r.get("pasos") or [])
    foto = '<img class="foto" src="/r/%s/foto" alt="">' % _e(token) if str(r.get("imagen") or "").startswith("/img/") else ""
    meta = " · ".join(x for x in (("@" + str(r["autor"]).lstrip("@")) if r.get("autor") else "", r.get("plataforma"), r.get("tiempo"), r.get("raciones")) if x)
    orig = ('<p class="orig">Vídeo o publicación original: <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></p>' % (_e(r["url"]), _e(r["url"][:70]))) if str(r.get("url") or "").startswith("http") else ""
    return """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>%(t)s</title><meta property="og:title" content="%(t)s"><meta property="og:type" content="article">
<style>
:root{--bg:#f6f1e7;--ink:#1a1a1a;--lima:#8dc63f;--mut:#6b655a}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:720px;margin:0 auto;padding:18px 18px 60px}h1{font-family:"Arial Black",Arial,sans-serif;text-transform:uppercase;font-size:1.7rem;line-height:1.1;letter-spacing:-.02em;margin:14px 0 4px}h1::after{content:"";display:block;width:44px;height:5px;background:var(--lima);margin-top:10px}
.foto{width:100%%;max-height:420px;object-fit:cover;border-radius:6px;display:block}.meta{color:var(--mut);font-size:.9rem;margin:10px 0 0}
h2{font-family:"Arial Black",Arial,sans-serif;text-transform:uppercase;font-size:1rem;margin:26px 0 8px;border-top:3px solid var(--ink);padding-top:8px}
ul,ol{padding-left:1.3rem;margin:0}li{margin-bottom:7px}.orig{margin-top:26px;font-size:.9rem;color:var(--mut);word-break:break-all}.orig a{color:var(--ink)}
.acciones{margin-top:26px}button{font:inherit;font-weight:700;border:1px solid var(--ink);background:var(--lima);color:var(--ink);padding:.65rem 1.1rem;border-radius:4px;box-shadow:3px 3px 0 var(--ink);cursor:pointer}
footer{margin-top:34px;color:var(--mut);font-size:.8rem}@media print{body{background:#fff}.acciones,footer{display:none}main{padding:0}h1{font-size:1.4rem}}
</style></head><body><main>%(foto)s<h1>%(t)s</h1><p class="meta">%(meta)s</p>
%(ing)s%(pas)s%(notas)s%(orig)s
<div class="acciones"><button onclick="window.print()">Imprimir / guardar como PDF</button></div>
<footer>Receta compartida desde la app Recetas · enlace privado</footer></main></body></html>""" % {
        "t": _e(r.get("titulo")), "foto": foto, "meta": _e(meta),
        "ing": ("<h2>Ingredientes</h2><ul>%s</ul>" % ing) if ing else "", "pas": ("<h2>Preparación</h2><ol>%s</ol>" % pas) if pas else "",
        "notas": ("<h2>Notas</h2><p>%s</p>" % _e(r["notas"]).replace("\n", "<br>")) if r.get("notas") else "", "orig": orig}
