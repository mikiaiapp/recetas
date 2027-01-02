# 🍲 Manual de Usuario: Recetas

**Versión enero de 2027.** Cómo se usa. Instalación, atajo y variables: [`README.md`](README.md). Funcionamiento por dentro: [`docs/FUNCIONAMIENTO.md`](docs/FUNCIONAMIENTO.md).

---

## 1. Qué hace
Recetas guarda, **casi sin esfuerzo**, las recetas que ves en Instagram, TikTok, YouTube, Facebook o cualquier web. Las convierte en una ficha con **ingredientes y pasos**, **en castellano y en medidas españolas**, y las organiza en tus **recetarios**. También te propone recetas nuevas, te deja compartirlas y crea PDF y libros.

---

## 2. Empezar
1.  **Crea tu cuenta** (o entra con la invitación de un familiar), verifica tu correo y configura el **doble factor** con una app autenticadora. Puedes añadir **Face ID / huella** para entrar sin contraseña.
2.  Si quieres que traduzca y extraiga recetas del texto de los vídeos, añade una **clave de Gemini** (gratuita) donde te indique tu administrador (`GEMINI_API_KEY`). Sin ella, la app funciona pero guarda menos.
3.  Instala la app en tu móvil («Añadir a pantalla de inicio»).

---

## 3. Guardar una receta
*   **Desde el iPhone:** en *Ajustes → Atajo del iPhone* copia el prompt, pégalo en la app **Atajos** y aparecerá **«Guardar receta»** en el botón de Compartir. Te pregunta en qué recetario guardarla.
*   **Desde Android:** la app instalada aparece como destino de **Compartir**.
*   **Desde el PC (Chrome):** en *Ajustes → Guardar desde el PC* descarga la **extensión** «Guardar en Recetas»; un clic guarda la página actual o el texto seleccionado.
*   **A mano:** pestaña **Guardar**: pega un enlace, escríbela, o usa **Foto o captura** (libro, tele, historia…; hasta 4 imágenes).

Si la página no trae una receta clara, se guarda como **borrador** con su enlace: **nunca se inventa nada**. Si ya la tenías, te lo dice («Ya la tenías»).

---

## 4. Organizar
*   **Pendiente de clasificar:** todo lo nuevo cae aquí. **Desliza → ** para llevarla a un recetario o **← ** para eliminarla.
*   **Recetarios dentro de recetarios** (hasta 3 niveles: «Cenas» › «Rápidas»); puedes renombrarlos, moverlos y eliminarlos. **Eliminar un recetario nunca borra las recetas.**
*   **Buscar** por título, autor o ingrediente; el **embudo** filtra por plato (entrantes, primeros, segundos, postres) y por tipo (salado, dulce, carne, pescado…). **🎲 Sorpréndeme** te da una al azar.
*   **Borrar una receta** solo se hace de una en una y con confirmación (por quien la creó o el dueño del espacio).

---

## 5. La ficha de una receta
Foto, ingredientes, pasos, notas y el **vídeo original** al final. Además:
*   **Raciones** con **− / +**: multiplica o divide las cantidades.
*   **Valores nutricionales** por ración (estimados); en rojo lo que supera lo aconsejable.
*   **Traducir al castellano** y **Ver original** si la receta venía en otro idioma o con otras medidas.
*   **Valorar** (1 a 5 estrellas, cada persona la suya) y **«La he hecho»**: historial con fecha, comentario y foto.
*   **Transcribir el vídeo con IA** (YouTube) si la receta no trae los pasos escritos.
*   **✦ Analizar con IA** (el botón verde bajo el título): la IA **ve y escucha el vídeo** original y detalla lo que la receta trae resumido. Eliges con casillas *Ingredientes*, *Preparación* y/o *Valores nutricionales*. Ingredientes y preparación aparecen como **propuesta** en su apartado: pulsa **Guardar** si te convence o **Descartar**; después puedes **Volver a la versión anterior** o analizar de nuevo. Cada apartado es independiente y nunca inventa: si una cantidad no se dice en el vídeo, no la pone. Funciona con vídeos de YouTube, TikTok e Instagram (Instagram a veces exige iniciar sesión y no se puede descargar).
*   **Receta anterior / siguiente:** los dos botones de flecha junto a «Volver» recorren la lista desde la que abriste la receta; el contador (`12/48`) indica en qué receta estás y cuántas hay en ese recetario o búsqueda.
*   **Autor:** su nombre es un enlace a su perfil en Instagram, TikTok o YouTube.
*   **Compartir:** un **PDF** o un **enlace público** único que puedes revocar. **Enviar a Cookidoo** (opcional y experimental).

### Libro de recetas
En el Recetario, **«Crear libro»**: elige recetas (o todas las del filtro) y se genera un PDF con portada, índice con enlaces y una página por receta.

---

## 6. Descubrir
Pulsa **Buscar recetas populares**: la app busca en YouTube, Instagram y TikTok (hasta 30 propuestas, **solo con la receta escrita**). Puedes condicionarlas con palabras («navidad, tarta, -pescado») y tipo de plato. La ⭐ guarda una en el recetario que elijas; **→** la ubica y **←** la descarta. Lo que descubres es **solo tuyo** hasta que lo guardas en un recetario.

---

## 7. Familia
Quien entra por **invitación** se une al espacio de quien le invita: ve sus recetas y recetarios y tiene su propia bandeja, valoraciones y Descubrir. Los invitados no pueden invitar a otros.

---

## 8. Solución de problemas
*   **Se guardó como borrador:** la página no tenía una receta clara; edítala a mano o usa «Foto o captura».
*   **Instagram no reproduce el vídeo:** Instagram no lo permite fuera de su app; usa el botón que lo abre.
*   **Descubrir encuentra pocas de Instagram/TikTok:** dependen de un buscador que puede limitar; repite más tarde.
*   **El atajo avisa de que está desactualizado:** copia de nuevo el prompt desde *Ajustes* y vuelve a crearlo.
*   **«Analizar con IA» dice que no puede acceder al vídeo:** Instagram suele exigir iniciar sesión; prueba con otra receta o usa la transcripción de YouTube. Tampoco funciona con vídeos privados o de más de 60 MB.
*   **Falla la traducción:** comprueba que hay clave de Gemini (Ajustes muestra si la IA está activa).

---
*Manual de Recetas — enero de 2027.*
