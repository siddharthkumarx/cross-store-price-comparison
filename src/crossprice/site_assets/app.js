// Page interactions: search, group and kind filter, sort and "show more" for the
// comparison table, and the "your store" picker. No dependencies. The full product list
// is loaded once, after the page itself, so the first view stays light.
(function () {
  "use strict";
  var you = document.getElementById("you");
  if (you) {
    you.addEventListener("change", function () {
      document.querySelectorAll(".demo").forEach(function (d) {
        d.hidden = d.getAttribute("data-retailer") !== you.value;
      });
    });
  }

  var tbody = document.querySelector("#cmp tbody");
  var ids = ["q", "group", "kind", "sort"];
  var field = {};
  ids.forEach(function (id) { field[id] = document.getElementById(id); });
  var count = document.getElementById("count"), more = document.getElementById("more");
  if (!tbody || !field.q) return;
  var STEP = 20, shown = STEP, data = null, loading = null;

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
    var td = text("td"); td.setAttribute("data-label", "");
    var prod = text("div", "prod"); prod.appendChild(text("small", null, data.groups[r[1]]));
    prod.appendChild(document.createTextNode(r[0])); td.appendChild(prod); tr.appendChild(td);
    var lo = text("td", "num", money(cheapest)); lo.setAttribute("data-label", "Lowest"); tr.appendChild(lo);
    var gap = text("td", "num", r[3].toFixed(1) + "%"); gap.setAttribute("data-label", "Gap"); tr.appendChild(gap);
    var cell = text("td"), chips = text("div", "chips");
    r[4].forEach(function (o) {
      var chip = text("span", "chip" + (o[1] === cheapest ? " low" : ""));
      chip.appendChild(document.createTextNode(data.chains[o[0]] + " "));
      chip.appendChild(text("b", null, money(o[1])));
      if (o[2]) chip.appendChild(text("i", null, "sale"));
      chips.appendChild(chip);
    });
    cell.appendChild(chips); tr.appendChild(cell);
    return tr;
  }
  function render() {
    var list = filtered();
    count.textContent = list.length.toLocaleString("en-US") + (list.length === 1 ? " product" : " products");
    tbody.textContent = "";
    list.slice(0, shown).forEach(function (r) { tbody.appendChild(row(r)); });
    if (!list.length) {
      var e = text("tr"), c = text("td", "empty", "No product matches this search.");
      c.colSpan = 4; e.appendChild(c); tbody.appendChild(e);
    }
    if (more) more.hidden = list.length <= shown;
  }
  function update(step) {
    load().then(function () { shown = step(shown); render(); }, function () {});
  }
  ids.forEach(function (id) {
    field[id].addEventListener("input", function () { update(function () { return STEP; }); });
    field[id].addEventListener("focus", function () { load().catch(function () {}); }, { once: true });
  });
  if (more) more.addEventListener("click", function () { update(function (n) { return n + STEP; }); });
})();
