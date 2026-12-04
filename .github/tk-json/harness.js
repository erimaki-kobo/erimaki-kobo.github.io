// Loads page.js with a stub DOM. usage: const tk = require("./harness.js")(pageJsText, dataObject)
module.exports = function (script, data) {
  const els = {};
  function el(id) {
    return els[id] || (els[id] = {id, value: "", innerHTML: "", textContent: "", files: [], children: [], listeners: {},
      addEventListener(ev, f) { this.listeners[ev] = f; }, appendChild(c) { this.children.push(c); }, getAttribute() { return null; }});
  }
  el("data").textContent = JSON.stringify(data);
  global.document = {getElementById: el, createElement: () => ({value: "", textContent: "", click() {}}), body: {appendChild() {}, removeChild() {}}};
  global.window = global;
  (0, eval)(script);
  const tk = global.__tk;
  tk.el = el;
  return tk;
};
