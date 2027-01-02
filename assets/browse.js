// (c) 2026 HoopsMatic. All rights reserved.
// Team Success browse pages (players A to Z, seasons, stories), hm-ts-7f3a91c2-browse.
// 1) A long list shows its first rows and one button for the rest. Every row is in the page; the CSS
//    (ol.cut, @media (scripting)) hides the rest only where this script can bring it back.
// 2) players/<letter>.html: sort the rows and keep only active players. Rows are moved, never rebuilt.
(function () {
  function button(list) {
    var n = +list.getAttribute("data-cut"), b = list.nextElementSibling;
    if (!b || !b.classList.contains("cut-btn")) {
      b = document.createElement("button");
      b.type = "button"; b.className = "more-btn cut-btn";
      b.addEventListener("click", function () {
        var next = list.children[n], a = next && next.querySelector("a");
        list.classList.add("open"); b.hidden = true;
        if (a) a.focus({ preventScroll: true });
      });
      list.parentNode.insertBefore(b, list.nextSibling);
    }
    b.textContent = "Show all " + list.children.length + " " + list.getAttribute("data-what");
    b.hidden = list.classList.contains("open") || list.children.length <= n;
  }
  Array.prototype.forEach.call(document.querySelectorAll(".cut"), button);

  var list = document.getElementById("plist"), bar = document.getElementById("psort");
  if (!list || !bar) return;
  var rows = Array.prototype.slice.call(list.children), by = "w", now = false, MIN = 200;
  function v(li, k) { return +li.getAttribute("data-" + k); }
  function pct(li) { var g = v(li, "g"); return g ? v(li, "w") / g : -1; }
  var order = {
    w: function (a, b) { return v(b, "w") - v(a, "w"); },
    p: function (a, b) { return (v(b, "g") >= MIN) - (v(a, "g") >= MIN) || pct(b) - pct(a); },
    t: function (a, b) { return v(b, "t") - v(a, "t") || v(b, "w") - v(a, "w"); },
    n: function () { return 0; }
  };
  function draw() {
    var show = rows.filter(function (li) { return !now || li.hasAttribute("data-now"); })
      .sort(function (a, b) { return order[by](a, b) || v(a, "n") - v(b, "n"); });
    list.replaceChildren.apply(list, show);
    list.classList.toggle("open", by === "n");      // looking for a name: the whole alphabet
    button(list);
  }
  bar.hidden = false;
  bar.addEventListener("click", function (ev) {
    var b = ev.target.closest("button");
    if (!b) return;
    if (b.id === "pnow") { now = !now; b.setAttribute("aria-pressed", String(now)); }
    else {
      by = b.getAttribute("data-s");
      Array.prototype.forEach.call(bar.querySelectorAll("[data-s]"), function (x) { x.setAttribute("aria-pressed", String(x === b)); });
    }
    draw();
  });
})();
