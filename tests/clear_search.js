// Runs app.js on a small stand-in for the page: search, then clear the search.
"use strict";
const fs = require("fs");
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.on = {}; this.value = ""; this._text = ""; }
  get firstElementChild() { return this.children[0]; }
  get parentNode() { return this.parent; }
  set textContent(v) { this._text = String(v); this.children.forEach((c) => { c.parent = null; }); this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  appendChild(c) { if (c.parent) c.remove(); c.parent = this; this.children.push(c); return c; }
  remove() { this.parent.children = this.parent.children.filter((c) => c !== this); this.parent = null; }
  setAttribute() {}
  addEventListener(type, f) { (this.on[type] = this.on[type] || []).push(f); }
  querySelector(sel) { return this.find[sel] ? this.find[sel]() : null; }
}
const byId = {};
for (const id of ["q", "group", "kind", "sort", "count", "more", "products", "search"]) byId[id] = new Node("div");
const tbody = new Node("tbody"), bar = new Node("div"), button = new Node("button");
button.textContent = "List all";
byId.more.appendChild(button);
byId.products.appendChild(bar);
byId.products.find = { ".foldbar": () => byId.products.children.find((c) => c === bar) || null };
tbody.find = { ".chip": () => true };
for (const name of ["first kind", "second kind"]) { const r = new Node("tr"); r.textContent = name; tbody.appendChild(r); }
byId.sort.value = "gap";
global.document = {
  querySelector: () => tbody,
  getElementById: (id) => byId[id],
  createElement: (tag) => new Node(tag),
  createTextNode: (t) => { const n = new Node("#text"); n.textContent = t; return n; },
};
const rows = [["Shampoo, 400 ml", 0, "Shampoo", 10, [[0, 100, 0], [1, 110, 0]]]];
global.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve({ chains: ["A", "B"], groups: ["Personal care"], rows }) });
(0, eval)(fs.readFileSync(process.argv[2], "utf8"));
const settle = () => new Promise((r) => setTimeout(r, 5));
const type = async (v) => { byId.q.value = v; byId.q.on.input.forEach((f) => f()); await settle(); };
const now = () => ({ rows: tbody.children.map((r) => r.textContent), bar: byId.products.children.includes(bar), button: button.textContent, more: !byId.more.hidden, count: byId.count.textContent });
(async () => {
  const before = now();
  await type("shampoo");
  const found = now();
  await type("");
  process.stdout.write(JSON.stringify({ before, found, after: now() }));
})();
