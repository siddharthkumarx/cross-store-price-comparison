// The search over all products: words, group, kind, sort, and 20 rows at a time. The page
// is complete without it, so the search shows only when this script runs. No dependencies.
// The full product list is loaded once, when somebody first uses the search.
(function () {
  "use strict";
  var tbody = document.querySelector("#cmp tbody");
  var ids = ["q", "group", "kind", "sort"];
  var field = {};
  ids.forEach(function (id) { field[id] = document.getElementById(id); });
  var count = document.getElementById("count"), more = document.getElementById("more");
  var box = document.getElementById("products");
  if (!tbody || !field.q || !tbody.querySelector(".chip")) return;
  var STEP = 20, shown = 0, data = null, loading = null;
  var first = Array.prototype.slice.call(tbody.children), bar = box.querySelector(".foldbar");
  var label = more.firstElementChild.textContent, sort = field.sort.value;
  document.getElementById("search").hidden = false;
  more.hidden = false;

  function load() {
    if (!loading) {
      loading = fetch("data/products.json").then(function (r) {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      }).then(function (d) { data = d; }).catch(function () {
        loading = null;
        count.textContent = "The full list did not load. It is in comparison.csv below.";
        throw new Error("products.json");
      });
    }
    return loading;
  }
  function money(cents) {
    return "€" + (cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function text(tag, cls, value) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value != null) n.textContent = value;
    return n;
  }
  function low(row) {
    return Math.min.apply(null, row[4].map(function (o) { return o[1]; }));
  }
  function filtered() {
    var terms = (field.q.value || "").trim().toLowerCase().split(/[\s,]+/).filter(Boolean);
    var g = field.group.value, k = field.kind.value, key = field.sort.value;
    var out = data.rows.filter(function (r) {
      if (g && data.groups[r[1]] !== g) return false;
      if (k && r[2] !== k) return false;
      var name = " " + r[0].toLowerCase().replace(/,/g, "") + " ";
      return terms.every(function (t) {
        return /^\d/.test(t) ? name.indexOf(" " + t + " ") !== -1 : name.indexOf(t) !== -1;
      });
    });
    if (key === "name") out.sort(function (x, y) { return x[0].localeCompare(y[0], "en", { numeric: true }); });
    if (key === "price") out.sort(function (x, y) { return low(x) - low(y); });
    return out; // the file is sorted by the gap
  }
  function row(r) {
    var tr = document.createElement("tr"), cheapest = low(r);
    var td = text("td", "title"); td.appendChild(text("div", "prod", r[0]));
    td.appendChild(text("small", null, data.groups[r[1]])); tr.appendChild(td);
    var lo = text("td", "num", money(cheapest)); lo.setAttribute("data-label", "Lowest"); tr.appendChild(lo);
    var gap = text("td", "num", r[3].toFixed(1) + "%"); gap.setAttribute("data-label", "Gap"); tr.appendChild(gap);
    var cell = text("td", "wide"), chips = text("div", "chips");
    cell.setAttribute("data-label", "Price at each chain");
    r[4].forEach(function (o) {
      var chip = text("span", "chip" + (o[1] === cheapest ? " low" : ""));
      chip.appendChild(document.createTextNode(data.chains[o[0]] + " "));
      chip.appendChild(text("b", null, money(o[1])));
      if (o[2]) { chip.appendChild(document.createTextNode(" ")); chip.appendChild(text("i", null, "sale")); }
      chips.appendChild(chip);
    });
    cell.appendChild(chips); tr.appendChild(cell);
    return tr;
  }
  function render() {
    var list = filtered();
    count.textContent = list.length.toLocaleString("en-US") + (list.length === 1 ? " product" : " products");
    if (bar && bar.parentNode) bar.remove(); // the search has its own "more"
    tbody.textContent = "";
    list.slice(0, shown).forEach(function (r) { tbody.appendChild(row(r)); });
    if (!list.length) {
      var e = text("tr"), c = text("td", "title empty", "No product matches this search.");
      c.colSpan = 4; e.appendChild(c); tbody.appendChild(e);
    }
    more.firstElementChild.textContent = "Show 20 more products";
    more.hidden = list.length <= shown;
  }
  function update(step) {
    load().then(function () { shown = step(shown); render(); }, function () {});
  }
  function restore() { // nothing is searched any more: the first list again
    tbody.textContent = "";
    first.forEach(function (tr) { tbody.appendChild(tr); });
    if (bar) box.appendChild(bar);
    count.textContent = "";
    more.firstElementChild.textContent = label;
    more.hidden = false;
    shown = 0;
  }
  function unused() {
    return !field.q.value.trim() && !field.group.value && !field.kind.value && field.sort.value === sort;
  }
  ids.forEach(function (id) {
    field[id].addEventListener("input", function () { if (unused()) restore(); else update(function () { return STEP; }); });
    field[id].addEventListener("focus", function () { load().catch(function () {}); }, { once: true });
  });
  more.addEventListener("click", function () { update(function (n) { return n + STEP; }); });
})();
