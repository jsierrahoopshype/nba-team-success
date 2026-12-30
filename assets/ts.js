// (c) 2026 HoopsMatic. All rights reserved.
// Team Success shared script, hm-ts-7f3a91c2-ts. No third-party code, no network beyond this site.
// 1) A URL with a query string is a filtered/sorted view of a page: tell crawlers not to index it
//    (the canonical already points at the unfiltered page).
// 2) Sortable tables (Chrome Modern Web Guidance "sortable-table"): a <button> in each sortable
//    <th>, aria-sort on the sorted header only, raw values from data-value, Intl.Collator for text,
//    existing rows moved (never re-rendered), one role="status" message per sort.
// Back: shown only when the previous page was a Team Success page; it is history.back(), so the
// browser restores that page's URL state (?hl=, filters, opened games) and its scroll position.
(function () {
  var b = document.querySelector("[data-back]");
  if (!b) return;
  var ref = document.referrer, base = location.origin + "/team-success/";
  var local = location.pathname.indexOf("/team-success/") === 0 ? base : location.origin + location.pathname.replace(/[^/]*$/, "");
  if (!ref || ref.indexOf(location.origin) !== 0 || (ref.indexOf(base) !== 0 && ref.indexOf(local) !== 0) || history.length < 2) return;
  if (ref.split("#")[0] === location.href.split("#")[0]) return;
  b.hidden = false;
  b.addEventListener("click", function (ev) { ev.preventDefault(); history.back(); });
})();

(function () {
  // old in-page comparison links (player/<slug>.html?peer=<slug>) now open the compare page
  var pr = document.querySelector("[data-peer-redirect]"), peer = new URLSearchParams(location.search).get("peer");
  if (pr && peer) {
    location.replace(pr.getAttribute("data-up") + "compare/?a=" + encodeURIComponent(pr.getAttribute("data-peer-redirect")) +
      "&b=" + encodeURIComponent(peer));
    return;
  }
  if (location.search) {
    // hoopsmatic.com adds its own robots tag (max-image-preview:large) to every page, so add
    // noindex to it rather than skipping when one exists; a tag that already says noindex stays.
    var robots = document.querySelectorAll('meta[name="robots"]'), has = false;
    for (var ri = 0; ri < robots.length; ri++) if (/noindex/i.test(robots[ri].content)) has = true;
    if (!has && robots.length) robots[0].content = robots[0].content + ", noindex, follow";
    else if (!has) {
      var m = document.createElement("meta");
      m.name = "robots";
      m.content = "noindex, follow";
      document.head.appendChild(m);
    }
  }

  var collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

  function cellValue(row, i) {
    var c = row.cells[i];
    if (!c) return "";
    var v = c.getAttribute("data-value");
    return v !== null ? v : c.textContent.trim();
  }

  function sortTable(table, th, direction) {
    var tbody = table.tBodies[0];
    var head = table.tHead.rows[0].cells;
    var i = Array.prototype.indexOf.call(head, th);
    var type = th.getAttribute("data-type") || "text";
    var factor = direction === "ascending" ? 1 : -1;
    // an opened detail row (class "detail") travels with the row above it
    var rows = Array.prototype.slice.call(tbody.rows).filter(function (r) {
      return !r.classList.contains("detail");
    }).map(function (r, k) {
      var v = cellValue(r, i);
      return { r: r, k: k, v: type === "number" ? (v === "" ? NaN : parseFloat(v)) : v };
    });
    rows.sort(function (a, b) {
      var d;
      if (type === "number") {
        var an = isNaN(a.v), bn = isNaN(b.v);
        if (an || bn) return an === bn ? a.k - b.k : (an ? 1 : -1);   // N/A always last
        d = a.v - b.v;
      } else {
        d = collator.compare(a.v, b.v);
      }
      return d ? factor * d : a.k - b.k;                               // stable
    });
    for (var h = 0; h < head.length; h++) head[h].removeAttribute("aria-sort");
    th.setAttribute("aria-sort", direction);
    rows.forEach(function (x) {
      var det = x.r.nextElementSibling && x.r.nextElementSibling.classList.contains("detail") ? x.r.nextElementSibling : null;
      if (tbody.moveBefore) tbody.moveBefore(x.r, null); else tbody.appendChild(x.r);
      if (det) { if (tbody.moveBefore) tbody.moveBefore(det, null); else tbody.appendChild(det); }
    });
    var st = table.parentNode.querySelector(".sort-status");
    var label = th.querySelector("button");
    if (st) st.textContent = "Sorted by " + (label ? label.textContent.trim() : "") + ", " + direction + ", " + rows.length + " rows";
  }

  function wire(table) {
    table.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("th > button") : null;
      if (!b || !table.contains(b)) return;
      var th = b.parentNode;
      var cur = th.getAttribute("aria-sort");
      // first click: the column's natural direction (numbers high to low unless data-first says asc)
      var first = th.getAttribute("data-first") || (th.getAttribute("data-type") === "number" ? "descending" : "ascending");
      var dir = cur ? (cur === "ascending" ? "descending" : "ascending") : first;
      sortTable(table, th, dir);
    });
  }

  var tables = document.querySelectorAll("table.sortable");
  for (var t = 0; t < tables.length; t++) wire(tables[t]);
  window.TS = window.TS || {};
  window.TS.sortTable = sortTable;
})();

// 3) Player finder (combobox + listbox, WAI-ARIA pattern). The suggestions render IN THE PAGE
//    FLOW under the input (they push content down; no pop-up, no floating dropdown). Arrow keys
//    move, Enter opens, Esc clears. Headshots and years/teams tell same-name players apart.
//    data-mode="go" opens the player page; "cmp" opens compare/?a=<data-a>&b=<slug>; "side" fills
//    one side of the compare page (TSCompare.set).
(function () {
  var boxes = document.querySelectorAll(".finder");
  if (!boxes.length) return;
  var index = null, waiting = [];
  function fold(s) {
    return s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
      .replace(/['’.]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
  }
  function load(src, cb) {
    if (index) return cb();
    waiting.push(cb);
    if (waiting.length > 1) return;
    fetch(src, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (rows) {
      index = rows.map(function (r) { return { n: r[0], s: r[1], a: r[2], b: r[3], h: r[4] || "", t: r[5] || "", f: fold(r[0]) }; });
      var w = waiting; waiting = []; w.forEach(function (f) { f(); });
    });
  }
  Array.prototype.forEach.call(boxes, function (box, k) {
    var input = box.querySelector("input");
    var list = box.querySelector("ul");
    var up = box.getAttribute("data-up") || "";
    var mode = box.getAttribute("data-mode") || "go";
    var active = -1, hits = [];
    list.id = list.id || "finder-list-" + k;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-expanded", "false");
    list.setAttribute("role", "listbox");
    function choose(h) {
      if (!h) return;
      if (mode === "cmp") {            // player page block: open the compare page with him on the left
        location.href = up + "compare/?a=" + encodeURIComponent(box.getAttribute("data-a")) + "&b=" + encodeURIComponent(h.s);
        return;
      }
      if (mode === "side" && window.TSCompare) {   // compare page: fill one side, stay on the page
        input.value = h.n; clear(); window.TSCompare.set(box.getAttribute("data-side"), h.s); return;
      }
      location.href = up + "player/" + encodeURIComponent(h.s) + ".html";
    }
    function clear() {
      while (list.firstChild) list.removeChild(list.firstChild);
      hits = []; active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }
    function mark() {
      Array.prototype.forEach.call(list.children, function (li, i) {
        li.setAttribute("aria-selected", i === active ? "true" : "false");
      });
      if (active >= 0 && list.children[active]) input.setAttribute("aria-activedescendant", list.children[active].id);
      else input.removeAttribute("aria-activedescendant");
    }
    function render() {
      var q = fold(input.value);
      clear();
      if (q.length < 2) return;
      var words = q.split(" "), found = [];
      for (var i = 0; i < index.length; i++) {
        var f = index[i].f, ok = true, starts = 0;
        for (var j = 0; j < words.length; j++) {
          var at = f.indexOf(words[j]);
          if (at === -1) { ok = false; break; }
          if (at === 0 || f.charAt(at - 1) === " " || (" " + f).indexOf(" " + words[j]) >= 0) starts++;
        }
        if (!ok) continue;
        // rank: full name starts with the query, every word starts a name part, longer careers first
        var span = index[i].a ? (+index[i].b.slice(0, 4) - +index[i].a.slice(0, 4)) : 0;
        found.push({ h: index[i], k: (f.indexOf(q) === 0 ? 2 : 0) + (starts === words.length ? 1 : 0), span: span });
      }
      found.sort(function (x, y) { return (y.k - x.k) || (y.span - x.span) || (x.h.n < y.h.n ? -1 : 1); });
      hits = found.slice(0, 8).map(function (x) { return x.h; });
      if (!hits.length) {
        var none = document.createElement("li");
        none.className = "none"; none.textContent = "No player found.";
        list.appendChild(none);
        return;
      }
      hits.forEach(function (h, i) {
        var li = document.createElement("li");
        li.id = list.id + "-o" + i;
        li.setAttribute("role", "option");
        if (h.h) {  // no photo: no picture at all (no empty or initials circle)
          var pic = document.createElement("img");
          pic.className = "hs sm";
          pic.src = up + "assets/hs/" + h.h; pic.alt = ""; pic.width = 36; pic.height = 36; pic.loading = "lazy";
          li.appendChild(pic);
        }
        var txt = document.createElement("span");
        var nm = document.createElement("strong"); nm.textContent = h.n;
        var ctx = document.createElement("span"); ctx.className = "sub blk";
        ctx.textContent = (h.a ? h.a + (h.b && h.b !== h.a ? " to " + h.b : "") : "") + (h.t ? " · " + h.t : "");
        txt.appendChild(nm); txt.appendChild(ctx);
        li.appendChild(txt);
        li.addEventListener("click", function () { choose(h); });
        list.appendChild(li);
      });
      input.setAttribute("aria-expanded", "true");
    }
    input.addEventListener("input", function () { load(box.getAttribute("data-index"), render); });
    input.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowDown" && hits.length) { active = (active + 1) % hits.length; mark(); ev.preventDefault(); }
      else if (ev.key === "ArrowUp" && hits.length) { active = (active - 1 + hits.length) % hits.length; mark(); ev.preventDefault(); }
      else if (ev.key === "Enter") {
        if (ev.isComposing) return;
        ev.preventDefault();
        load(box.getAttribute("data-index"), function () { if (!hits.length) render(); choose(hits[active >= 0 ? active : 0]); });
      }
      else if (ev.key === "Escape") { input.value = ""; clear(); }
    });
    var form = box.closest("form");
    if (form) form.addEventListener("submit", function (ev) { ev.preventDefault(); });
  });
})();

// 4) Separate minimums for games played and missed (current with/without board). Rows carry
//    data-gp / data-gm; rows below either minimum are hidden. State is kept in the URL.
(function () {
  var f = document.getElementById("minf");
  if (!f) return;
  var q = new URLSearchParams(location.search);
  ["mp", "mm"].forEach(function (k) { if (q.get(k)) f.querySelector('[name="' + k + '"]').value = q.get(k); });
  function apply() {
    var mp = +f.querySelector('[name="mp"]').value || 1, mm = +f.querySelector('[name="mm"]').value || 1;
    var rows = document.querySelectorAll("table.minfilter tbody tr");
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      r.hidden = (+r.getAttribute("data-gp") < mp) || (+r.getAttribute("data-gm") < mm);
    }
    var p = new URLSearchParams(location.search);
    p.set("mp", mp); p.set("mm", mm);
    history.replaceState(null, "", location.pathname + "?" + p.toString());
  }
  f.addEventListener("input", apply);
  // ?hl=<slug>: highlight that player's row (links from the homepage list)
  var hl = q.get("hl"), hr = hl && document.getElementById("p-" + hl);
  if (hr) { hr.classList.add("hl"); setTimeout(function () { if (!hr.hidden) hr.scrollIntoView({ block: "center" }); }, 50); }
  f.addEventListener("submit", function (ev) { ev.preventDefault(); apply(); });
  // the defaults come from the page (data-mp / data-mm, the same constants as the initial HTML)
  if (q.get("mp") || q.get("mm")) apply(); else {
    var dmp = +f.getAttribute("data-mp") || 1, dmm = +f.getAttribute("data-mm") || 1;
    var rows = document.querySelectorAll("table.minfilter tbody tr");
    for (var i = 0; i < rows.length; i++) rows[i].hidden = (+rows[i].getAttribute("data-gp") < dmp) || (+rows[i].getAttribute("data-gm") < dmm);
  }
})();

// 5) Player pages on phones: one line per season, per opponent and per teammate; a tap opens that
//    row's full card. Every number stays in the page's HTML and nothing here fetches data; the style
//    lives in this file, so a cached ts.css can never leave a half-changed page. Above 699px (and
//    without JavaScript) the page keeps its own layout. Opened rows, sorts and the scroll position
//    are kept in this history entry, so Back returns to the same place.
(function () {
  // table: the four or fewer columns on the closed line, their short headings, the grid
  var TABLES = {
    "cap-seasons": { word: "season", cols: ["Season", "Team", "Team W\u2013L", "Final NBA finish"], head: ["Season", "Team", "W\u2013L", "Finish"], grid: "3.4rem minmax(0,1fr) 2.8rem 3.9rem" },
    "cap-lineup": { word: "season", cols: ["Season", "Team", "On court per 100", "On/off per 100"], head: ["Season", "Team", "On court", "On/off"], grid: "3.4rem minmax(0,1fr) 3.7rem 3rem", limit: 10 },
    "cap-opp": { word: "opponent", cols: ["Opponent", "W\u2013L", "Win %"], head: ["Opponent", "W\u2013L", "Win %"], grid: "minmax(0,1fr) 4.4rem 3.6rem" },
    "cap-po": { word: "postseason", cols: ["Season", "Team", "With him", "Final NBA finish"], head: ["Season", "Team", "W\u2013L", "Finish"], grid: "3.4rem minmax(0,1fr) 2.8rem 3.9rem", limit: 10 },
    "cap-arr": { word: "move", cols: ["Move", "Team", "Season", "Change"], head: ["Move", "Team", "Season", "Change"], grid: "3.1rem minmax(0,1fr) 3.4rem 3rem", limit: 10 },
    "cap-trades": { word: "stint", cols: ["Season", "Team", "While he was there", "His games"], head: ["Season", "Team", "W\u2013L", "Games"], grid: "3.4rem minmax(0,1fr) 2.8rem 3rem", limit: 10 }
  };
  var opened = {}, notes = {}, restoring = (history.state && history.state.lines) || null;
  if (restoring) { opened = restoring.o || {}; notes = restoring.n || {}; }
  var css = "", found = false;

  function el(tag, cls, text) {
    var x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text) x.textContent = text;
    return x;
  }
  function txt(x) { return x ? x.textContent.replace(/\s+/g, " ").trim() : ""; }
  function setOpen(row, on) {
    row.classList.toggle("ln-open", on);
    row.querySelector(".lnb").setAttribute("aria-expanded", on ? "true" : "false");
  }
  function line(row, host, key, name) {
    if (row.classList.contains("ln")) return;
    row.classList.add("ln");
    var b = el("button", "lnb");
    b.type = "button";
    b.setAttribute("aria-label", name + ", all numbers");
    b.setAttribute("data-key", key);
    host.appendChild(b);
    var next = row.nextElementSibling;
    setOpen(row, !!opened[key] || (row.id && location.hash === "#" + row.id) || !!(next && next.classList.contains("detail")));
  }
  // the side tables and the help list start at 10 rows; the button says how many are left
  function more(box, after, n, word, key) {
    if (n < 13) return;
    var b = el("button", "lnm", "Show " + (n - 10) + " more of " + plural(n, word));
    b.type = "button";
    function all() { box.classList.remove("ln-few"); b.remove(); opened[key] = 1; }
    if (opened[key]) return;
    box.classList.add("ln-few");
    b.addEventListener("click", function () {
      all();
      var next = box.querySelectorAll(".lnb")[10];
      if (next) next.focus({ preventScroll: true });
    });
    after.parentNode.insertBefore(b, after.nextSibling);
  }
  // "Kansas City-Omaha" may break at the space, never at the hyphen
  function whole(r) {
    Array.prototype.forEach.call(r.querySelectorAll(".tmn > a, .tmn > .tn"), function (a) {
      var m = !a.children.length && /^(.* )(\S+-\S+)$/.exec(a.textContent);
      if (!m) return;
      var x = el("span", "", m[2]);
      x.style.whiteSpace = "nowrap";
      a.textContent = m[1];
      a.appendChild(x);
    });
  }
  function plural(n, w) { return n + " " + w + (n === 1 ? "" : "s"); }

  Object.keys(TABLES).forEach(function (cap) {
    var t = document.querySelector('table.tt.sortable[aria-labelledby="' + cap + '"]');
    if (!t || !document.querySelector("section.tl, section.sum")) return;
    var cfg = TABLES[cap], body = t.tBodies[0], count = el("p", "lnc");
    found = true;
    t.classList.add("lnt");
    css += '.lnt[aria-labelledby="' + cap + '"] tr.ln:not(.ln-open),.lnh.' + cap + "{grid-template-columns:" + cfg.grid + " 1rem}" +
      cfg.cols.map(function (c, i) {
        return '.lnt[aria-labelledby="' + cap + '"] tr.ln:not(.ln-open) td[data-l="' + c + '"]{display:block;order:' + i + "}";
      }).join("");
    // "Sort by" replaces the wrapped row of heading buttons
    var bar = el("div", "lnsort"), lab = el("label", "", "Sort by "), sel = document.createElement("select"), dir = el("button", "", "");
    var ths = Array.prototype.filter.call(t.tHead.rows[0].cells, function (th) { return th.querySelector("button"); });
    ths.forEach(function (th, i) { var o = el("option", "", txt(th)); o.value = String(i); sel.appendChild(o); });
    dir.type = "button";
    function show() {
      ths.forEach(function (th, i) {
        var a = th.getAttribute("aria-sort");
        if (!a) return;
        sel.value = String(i);
        dir.textContent = a === "ascending" ? "\u2191" : "\u2193";
        dir.setAttribute("aria-label", "Sorted " + a + ", reverse it");
      });
    }
    sel.addEventListener("change", function () { ths[+sel.value].querySelector("button").click(); show(); });
    dir.addEventListener("click", function () { ths[+sel.value].querySelector("button").click(); show(); });
    var s = restoring && restoring.s && restoring.s[cap];
    if (s && ths[s[0]]) window.TS.sortTable(t, ths[s[0]], s[1]);
    show();
    lab.appendChild(sel); bar.appendChild(lab); bar.appendChild(dir);
    var head = el("div", "lnh " + cap);
    head.setAttribute("aria-hidden", "true");
    cfg.head.forEach(function (h) { head.appendChild(el("span", "", h)); });
    var top = t.parentNode;
    top.insertBefore(count, t); top.insertBefore(bar, t); top.insertBefore(head, t);
    function rows() {
      var n = 0;
      Array.prototype.forEach.call(body.rows, function (r) {
        if (r.classList.contains("detail")) { if (r.previousElementSibling && r.previousElementSibling.querySelector(".lnb")) setOpen(r.previousElementSibling, true); return; }
        var by = {};
        Array.prototype.forEach.call(r.cells, function (c) { by[c.getAttribute("data-l")] = c; });
        if (!cfg.cols.every(function (c) { return by[c]; })) return;
        n++;
        var who = cfg.cols.slice(0, 2).map(function (c) {
          return c === "Team" || c === "Opponent" ? txt(by[c].querySelector(".tmn") || by[c]) : (c === "W\u2013L" ? "" : txt(by[c]));
        }).filter(Boolean).join(" ");
        whole(r);
        line(r, r.cells[0], cap + "|" + (r.getAttribute("data-opp") || txt(r.cells[0]) + "|" + who + "|" + txt(by.Season)), who);
      });
      count.textContent = plural(n, cfg.word) + ". Tap one for all its numbers.";
    }
    rows();
    if (cfg.limit) more(t, t, body.rows.length, cfg.word, "all|" + cap);
    new MutationObserver(rows).observe(body, { childList: true });   // opp.js redraws its rows
  });
  if (!found) return;

  var help = document.querySelector("ul.helprows"), hs = help ? help.children : [];
  Array.prototype.forEach.call(hs, function (li) {
    if (!li.classList.contains("slim") && li.querySelector(".hbar")) {
      var n = txt(li.querySelector(".hs-y")) + " " + txt(li.querySelector(".hs-t"));
      line(li, li, "help|" + n, n + ", his teammates");
    }
  });
  if (help) help.parentNode.insertBefore(el("p", "lnc", plural(hs.length, "season") + ", with the help he had in each. Tap one for the teammates."), help);
  if (help) more(help, help, hs.length, "season", "all|help");
  var mates = document.querySelector("#mates ol.mates"), ms = mates ? mates.children : [];
  Array.prototype.forEach.call(ms, function (li) {
    var n = txt(li.querySelector("strong"));
    line(li, li, "mate|" + n, n);
  });
  if (mates) {
    mates.parentNode.insertBefore(el("p", "lnc", plural(ms.length, "teammate") + ": record together, and the gap to his games without them. Tap one for the rest."), mates);
    var g = restoring && restoring.m && document.querySelector('#mates .msort button[data-k="gap"]');
    if (g) addEventListener("DOMContentLoaded", function () { setTimeout(function () { g.click(); }); });
  }
  // long explanations: one closed line, opened in the page
  Array.prototype.forEach.call(document.querySelectorAll("section > p.note"), function (p, i) {
    if (p.textContent.length < 170) return;
    var b = el("button", "lnq", "About these numbers");
    b.type = "button";
    p.classList.add("lnp");
    function set(on) { p.classList.toggle("ln-on", on); b.setAttribute("aria-expanded", on ? "true" : "false"); if (on) notes[i] = 1; else delete notes[i]; }
    b.addEventListener("click", function () { set(!p.classList.contains("ln-on")); });
    set(!!notes[i]);
    p.parentNode.insertBefore(b, p);
  });

  document.addEventListener("click", function (ev) {
    var b = ev.target.closest ? ev.target.closest(".lnb") : null;
    if (!b) return;
    var row = b.closest(".ln"), on = !row.classList.contains("ln-open"), key = b.getAttribute("data-key");
    if (!on) {   // closing an opponent closes its games list too
      var games = row.querySelector('.opp-open[aria-expanded="true"]');
      if (games) games.click();
    }
    setOpen(row, on);
    if (on) opened[key] = 1; else delete opened[key];
  });

  var arrow = "content:'';position:absolute;top:calc(50% - 6px);width:7px;height:7px;border:solid var(--text-secondary);border-width:0 2px 2px 0;transform:rotate(45deg)";
  var st = document.createElement("style");
  st.textContent = ".lnb,.lnh,.lnc,.lnq,.lnm,.lnsort{display:none}@media(max-width:699px){" +
    ".lnt thead{display:none!important}" +
    ".lnc{display:block;font-size:14px;color:var(--text-secondary);margin:.15rem 0 .3rem;line-height:1.35}" +
    ".lnq{all:unset;box-sizing:border-box;display:block;position:relative;width:fit-content;cursor:pointer;min-height:44px;line-height:44px;font-size:14px;font-weight:600;padding-right:1.4rem}" +
    ".lnq::after{right:.3rem;" + arrow + "}.lnb::after{right:.8rem;" + arrow + "}" +
    ".lnq[aria-expanded=true]::after,.lnb[aria-expanded=true]::after{transform:rotate(225deg);margin-top:4px}" +
    ".lnq:focus-visible,.lnb:focus-visible,.lnsort button:focus-visible{outline:2px solid var(--text);outline-offset:-2px}" +
    ".lnp{display:none}.lnp.ln-on{display:block;font-size:14px;margin-top:0}" +
    ".lnt.ln-few tbody tr:nth-child(n+11):not(.ln-open),.helprows.ln-few>li:nth-child(n+11):not(.ln-open){display:none!important}" +
    ".lnm{display:block;width:100%;min-height:44px;margin:.4rem 0;font:inherit;font-size:14px;font-weight:600;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--text)}" +
    ".lnm:focus-visible{outline:2px solid var(--text);outline-offset:2px}" +
    ".filters{display:grid;grid-template-columns:1fr 1fr;gap:.4rem .6rem;font-size:14px}.filters .tabs{grid-column:1/-1}" +
    ".filters :is(select,input){font-size:16px;width:100%}.filters .opp-reset{font-size:14px;line-height:44px}" +
    "section:has(.lnt,.ln)>h2{margin-top:1.1rem;margin-bottom:.4rem}.lnt+.sort-status{margin:0}" +
    ".lnsort{display:flex;gap:.5rem;align-items:center;margin:0 0 .4rem}" +
    ".lnsort label{display:flex;align-items:center;gap:.5rem;font-size:14px;color:var(--text-secondary);flex:1;white-space:nowrap}" +
    ".lnsort select{flex:1;min-width:0;font:inherit;font-size:16px;min-height:44px;color:var(--text);background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:0 .5rem}" +
    ".lnsort button{font:inherit;font-size:16px;width:44px;height:44px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--text)}" +
    ".lnh{display:grid;column-gap:.4rem;padding:0 .6rem .2rem;font-size:14px;color:var(--text-secondary);line-height:1.2;align-items:end}" +
    ".lnh span:nth-child(n+3),.lnh.cap-opp span:nth-child(2){text-align:right}.lnh.cap-arr span:nth-child(3){text-align:left}" +
    // closed line
    ".lnt{background:var(--surface);border:1px solid var(--border);border-radius:12px;overflow:hidden;font-size:14px}" +
    ".lnt tr{border:0;border-radius:0;margin:0;border-bottom:1px solid var(--border)}.lnt tbody tr:last-child{border-bottom:0}" +
    ".ln{position:relative}.ln>*,.ln td{position:static}" +
    ".lnt tr.ln:not(.ln-open){display:grid;column-gap:.4rem;align-items:center;min-height:44px;padding:.2rem .6rem}" +
    ".lnt tr.ln:not(.ln-open) td{display:none;padding:0;border:0;background:none;text-align:right;line-height:1.3;font-weight:500;font-family:'DM Sans',sans-serif}" +
    ".lnt tr.ln:not(.ln-open) td::before{content:none}" +
    ".lnt tr.ln:not(.ln-open) td.up{color:var(--green)}.lnt tr.ln:not(.ln-open) td.down{color:var(--red)}" +
    ".lnt tr.ln:not(.ln-open) td .mono{font-family:inherit}.lnt tr.ln:not(.ln-open) .sub{display:none}.lnt tr.ln:not(.ln-open) .v>.sub:only-child{display:inline;white-space:normal}.lnt[aria-labelledby=cap-arr] tr.ln:not(.ln-open) .lg{display:none}" +
    ".lnt tr.ln:not(.ln-open) td:is([data-l=Season],[data-l=Move],[data-l=Team],[data-l=Opponent]){text-align:left}" +
    ".lnt tr.ln:not(.ln-open) td:is([data-l=Team],[data-l=Opponent]){font-weight:600}" +
    // the whole closed line opens the row; an open row closes with the arrow at its top right
    ".lnb{all:unset;display:block;position:absolute!important;inset:0;cursor:pointer;z-index:1;-webkit-tap-highlight-color:rgba(0,0,0,.06)}" +
    ".ln-open>.lnb,.ln-open>td>.lnb{left:auto;bottom:auto;width:44px;height:44px}" +
    // open card: the page's own label and number rows, at a readable size
    ".lnt tr.ln-open{padding:.2rem .7rem .4rem;background:var(--surface)}.lnt tr.ln-open td{padding:.25rem .4rem}" +
    ".lnt tr.ln-open td:first-child{padding-right:36px;min-height:36px}" +
    ".lnt tr.ln-open td::before{font-size:14px;font-weight:500;text-transform:none;letter-spacing:0}.lnt tr.ln-open .sub{font-size:14px;white-space:normal}" +
    ".lnt tr.ln-open td a{display:inline-block;min-height:24px;line-height:24px}" +
    ".lnt tr.detail{border-bottom:1px solid var(--border)}.lnt tr.detail h4,.lnt tr.detail .glist{font-size:14px}" +
    // help by season
    ".helprows>li.ln:not(.ln-open){display:grid;grid-template-columns:3.5rem minmax(0,1fr) auto 1rem;gap:.4rem;min-height:44px;padding:.2rem .6rem}" +
    ".helprows>li.ln:not(.ln-open) :is(.chipsrow,.more,.hbar i,details){display:none}" +
    ".helprows>li.ln:not(.ln-open) .hbar{min-width:0;grid-column:auto}" +
    ".helprows>li.slim{padding:.4rem .6rem;gap:.1rem .4rem}.helprows>li .hs-y{flex-basis:3.5rem;font-family:'DM Sans',sans-serif;font-weight:500}" +
    ".helprows :is(.hs-y,.hs-t,.hbar,.hnote,.more,.mchip,.mchip .gtog,.mchip .hp),.helprows .aw{font-size:14px;text-transform:none;letter-spacing:0}" +
    ".helprows>li.ln-open .hs-t{padding-right:36px}.helprows .more a{display:inline-block;line-height:24px}.helprows .more{line-height:26px;font-family:'DM Sans',sans-serif}" +
    // teammates
    "ol.mates>li.ln:not(.ln-open){grid-template-columns:minmax(0,1fr) 9.6rem 1rem;gap:.4rem;min-height:48px;padding:.2rem .6rem}" +
    "ol.mates>li.ln:not(.ln-open) :is(.det,.mcmp,.mrec .pc,.mrec div:nth-child(2),dt){display:none}" +
    "ol.mates>li.ln:not(.ln-open) .mrec{grid-template-columns:4.2rem minmax(0,1fr)}" +
    "ol.mates>li.ln:not(.ln-open) .mrec dd{text-align:right;line-height:1.25}ol.mates>li.ln:not(.ln-open) .mrec .mono{font-family:inherit}" +
    "ol.mates :is(.det,dt,dd,.few,strong){font-size:14px!important;text-transform:none}ol.mates>li.ln-open .who{padding-right:36px}" +
    "ol.mates>li.ln-open .mrec{grid-template-columns:6.8rem 6.8rem minmax(0,1fr);column-gap:.4rem}ol.mates>li.ln-open .mrec .mono{font-family:inherit}" +
    css + "}@media(max-width:374px){.lnt tr.ln:not(.ln-open) .lg,ol.mates>li.ln:not(.ln-open) .hs{display:none}ol.mates>li.ln:not(.ln-open) .nm{display:block}}";
  document.head.appendChild(st);

  var phone = matchMedia("(max-width:699px)");
  if (phone.matches) history.scrollRestoration = "manual";
  if (restoring && phone.matches) {
    var put = function () { scrollTo(0, restoring.y); };
    if (document.readyState === "complete") put(); else addEventListener("load", function () { put(); requestAnimationFrame(put); }, { once: true });
  }
  addEventListener("pagehide", function () {
    var sorts = {};
    Object.keys(TABLES).forEach(function (cap) {
      var t = document.querySelector('table.lnt[aria-labelledby="' + cap + '"]');
      if (!t) return;
      Array.prototype.filter.call(t.tHead.rows[0].cells, function (th) { return th.querySelector("button"); }).forEach(function (th, i) {
        if (th.getAttribute("aria-sort")) sorts[cap] = [i, th.getAttribute("aria-sort")];
      });
    });
    var gap = document.querySelector('#mates .msort button[data-k="gap"]');
    history.replaceState(Object.assign({}, history.state, { lines: { o: opened, n: notes, s: sorts, y: Math.round(scrollY),
      m: !!gap && gap.getAttribute("aria-pressed") === "true" } }), "");
  });
})();
