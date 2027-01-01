// Dirección de tu app Recetas (la pone el servidor al descargar la extensión)
var RECETAS = "__RECETAS_URL__";

chrome.action.onClicked.addListener(async function (tab) {
  var texto = "";
  try {
    var r = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: function () { return String(getSelection()).trim(); } });
    texto = (r && r[0] && r[0].result) || "";
  } catch (e) { /* página interna de Chrome: solo se guarda el enlace */ }
  var q = /^https?:/.test(tab.url || "") ? "u=" + encodeURIComponent(tab.url) + "&" : "";
  chrome.tabs.create({ url: RECETAS + "/?" + q + "guardar=" + encodeURIComponent(texto) });
});
