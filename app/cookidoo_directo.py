"""Ayudante que se ejecuta con el Python del conector «cookidoo-mcp» (donde están instalados sus módulos): crea la receta en Cookidoo y la rellena con PATCH parciales, como hace el editor de Cookidoo
(ingredientes, preparación y datos por separado), para saber qué acepta y qué no. Lee un JSON por la entrada estándar y escribe un JSON en la última línea. Solo CREA una receta nueva."""
import asyncio, json, sys


def pos16(texto, marca):
    """Posición (UTF-16, como el editor de Cookidoo) de una frase dentro del texto."""
    i = texto.find(marca)
    if i < 0 or not marca.strip(): return None
    return {"offset": len(texto[:i].encode("utf-16-le")) // 2, "length": len(marca.encode("utf-16-le")) // 2}


def paso_api(p):
    """Paso en el formato de Cookidoo; con anotación TTS (tiempo/temperatura/velocidad) si el ajuste es válido, y si no, como texto normal."""
    from schemas import RecipeStep
    texto = str(p.get("texto") or "").strip()
    base = {"type": "STEP", "text": texto}
    a = p.get("ajuste") or {}
    try:
        pos = pos16(texto, str(a.get("marcador") or ""))
        if pos:
            datos = {"speed": str(a["velocidad"]), "time": int(a["segundos"])}
            if a.get("temperatura"): datos["temperature"] = {"value": str(int(a["temperatura"])), "unit": "C"}
            if a.get("inversa"): datos["direction"] = "CCW"
            return RecipeStep(**{**base, "annotations": [{"type": "TTS", "data": datos, "position": pos}]}).model_dump(exclude_none=True), True
    except Exception:
        pass
    return base, False


async def principal(e):
    from cookidoo_service import CookidooService
    r = e["receta"]; svc = CookidooService(e["email"], e["clave"], e.get("pais"), e.get("idioma"))
    api = await svc.login(); hechos, fallos = [], {}
    try:
        loc = api.localization; partes = loc.url.split("/"); base = "%s//%s" % (partes[0], partes[2])
        cab = {**api._api_headers, "Accept": "application/json", "Content-Type": "application/json"}
        async with api._session.post("%s/created-recipes/%s" % (base, loc.language), json={"recipeName": r["nombre"]}, headers=cab) as resp:
            if resp.status != 200: return {"ok": False, "error": "no se pudo crear la receta (%s): %s" % (resp.status, (await resp.text())[:200])}
            rid = (await resp.json()).get("recipeId")
        if not rid: return {"ok": False, "error": "Cookidoo no devolvió el identificador de la receta"}
        await asyncio.sleep(3)
        pasos, guiados = [], 0
        for p in r["pasos"]:
            d, g = paso_api(p); pasos.append(d); guiados += 1 if g else 0
        etapas = [("ingredientes", {"ingredients": [{"type": "INGREDIENT", "text": t} for t in r["ingredientes"]]}),
                  ("pasos", {"instructions": pasos}),
                  ("raciones", {"yield": {"value": r["raciones"], "unitText": "portion"}}),
                  ("tiempos", {"prepTime": r["prep"] * 60, "cookTime": 0, "totalTime": r["total"] * 60}),
                  ("notas", {"hints": r.get("notas") or ""}),
                  ("dispositivos", {"tools": ["TM6", "TM7"]})]            # si Cookidoo no admite TM7 en recetas propias lo rechaza y se queda como TM6
        if r.get("foto"): etapas.append(("foto", r["foto"]))
        for nombre, datos in etapas:
            if nombre == "notas" and not datos["hints"]: continue
            try:
                if nombre == "foto": await svc.upload_custom_recipe_image(rid, datos)
                else: await svc._patch_custom_recipe(rid, datos)
                hechos.append(nombre)
            except Exception as x: fallos[nombre] = str(x)[:260]
            await asyncio.sleep(0.6)
        url = "https://%s/recipes/custom-recipes/%s" % (loc.url.split("/")[2], rid)
        return {"ok": "ingredientes" in hechos and "pasos" in hechos, "id": rid, "url": url, "hechos": hechos, "fallos": fallos, "pasos_guiados": guiados}
    finally:
        await svc.close()


if __name__ == "__main__":
    try: print(json.dumps(asyncio.run(principal(json.loads(sys.stdin.read()))), ensure_ascii=False))
    except Exception as x: print(json.dumps({"ok": False, "error": (type(x).__name__ + ": " + str(x))[:300]}, ensure_ascii=False))
