// (c) 2026 HoopsMatic. All rights reserved.
// No horizontal scroll on any page template, 320 to 1920 px. Run after scripts/build_site.py:
//   node tests/layout.js            (needs Playwright + Chromium; CI installs them)
// Serves the repo root itself (no network) and fails if any page is wider than the viewport.
// At 390 and 1366 px it also fails if a table or card renders a lone ":" "," or "·" on its own line,
// and (both widths) if a team name wraps inside a word or its logo sits on a different line.
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const ROOT = path.resolve(__dirname, '..');
const PAGES = [
  'index.html', 'how-we-count.html', 'players/a.html', 'players/s.html',
  'player/michael-jordan.html', 'player/michael-jordan.html?vs=DET&k=4', 'player/james-harden.html', 'player/george-mikan.html',
  'player/bill-russell.html', 'player/lebron-james.html', 'player/aaron-gordon.html',
  'lists/worst-team.html', 'lists/bad-luck.html', 'lists/franchise-winningest.html',
  'lists/winning-without-him.html', 'lists/on-off-movers.html',
  'lists/career-wins.html', 'lists/wins-minus-losses.html?hl=michael-jordan&sort=pct',
  'lists/winning-seasons.html', 'lists/playoff-trips.html', 'lists/deepest-run.html', 'lists/titles.html',
  'lists/average-finish.html?sort=adj', 'lists/gap-career.html?from=1990&ts=20',
  'seasons/index.html', 'seasons/2026-27.html', 'lists/no-allstar-teammate.html?sort=pct&self=no', 'player/kawhi-leonard.html', 'player/nikola-jokic.html', 'stories/index.html', 'stories/2026-11-18.html', 'lists/winning-without-him.html?mp=8&mm=8', 'comparison-rules.html', 'lists/low-help-all-stars.html', 'lists/same-help-different-results.html', 'compare/charles-barkley--michael-jordan.html', 'player/michael-jordan.html?peer=kobe-bryant', 'seasons/1946-47.html', 'seasons/1997-98.html#t-CHI', 'seasons/2025-26.html',
  // round 3 components
  'compare/karl-malone--michael-jordan.html', 'lists/sixty-win-pace.html', 'lists/best-team.html',
  'lists/average-finish.html', 'player/chris-paul.html', 'player/tiny-archibald.html', 'player/kevin-durant.html',
  'seasons/1976-77.html', 'seasons/1974-75.html',
  // round 4: compare any two players, the compare block on player pages
  'compare/index.html', 'compare/?a=lebron-james&b=michael-jordan', 'compare/?a=cooper-flagg&b=luka-doncic',
  'player/cooper-flagg.html',
  // with and without his teammates, As teammates, Biggest teammate swings
  'player/draymond-green.html', 'compare/?a=draymond-green&b=stephen-curry', 'lists/teammate-swings.html', 'lists/teammate-swings.html?f=both',
];
const TEXT_CHECK = ['player/michael-jordan.html', 'player/lebron-james.html', 'player/chris-paul.html',
  'player/tiny-archibald.html', 'compare/karl-malone--michael-jordan.html', 'lists/sixty-win-pace.html',
  'lists/average-finish.html', 'seasons/1976-77.html', 'seasons/1974-75.html', 'index.html'];
// runs in the page: returns a list of problems
function textProblems(checkWrap) {
  const bad = [];
  const SCOPE = 'table, .card, .latest, .helprows, .lst, .rows, .cmpcards, .sbt, .h2hrow, .takes, .feat';
  const visible = el => !!(el.offsetParent || el.getClientRects().length);
  const lineOf = r => [r.top, r.bottom];
  const same = (a, b) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]) > 2;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const t = n.textContent.trim();
    if (!/^[:,\u00b7]$/.test(t)) continue;
    const p = n.parentElement;
    if (!p || !p.closest(SCOPE) || !visible(p)) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const rr = r.getBoundingClientRect();
    if (!rr.width) continue;
    const box = p.closest('td, th, li, .card, .cc, div') || p;
    const w2 = document.createTreeWalker(box, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let ok = false, m;
    while ((m = w2.nextNode()) && !ok) {
      if (m === n) continue;
      if (m.nodeType === 3 && !m.textContent.trim()) continue;
      if (m.nodeType === 1 && m.tagName !== 'IMG') continue;
      const q = document.createRange(); q.selectNodeContents(m);
      for (const x of (m.nodeType === 1 ? [m.getBoundingClientRect()] : q.getClientRects()))
        if (x.width && same(lineOf(x), lineOf(rr))) { ok = true; break; }
    }
    if (!ok) bad.push(`lone "${t}" in ${box.className || box.tagName}: ${box.textContent.trim().slice(0, 60)}`);
  }
  if (checkWrap) {
    document.querySelectorAll('.tmn').forEach(tm => {
      if (!visible(tm)) return;
      const a = tm.querySelector(':scope > a, :scope > .tn');
      if (!a || !a.firstChild || a.firstChild.nodeType !== 3) return;
      const tn = a.firstChild, text = tn.textContent;
      let i = 0;
      for (const part of text.split(/(\s+)/)) {
        if (part.trim()) {
          const r = document.createRange(); r.setStart(tn, i); r.setEnd(tn, i + part.length);
          const tops = new Set([...r.getClientRects()].filter(x => x.width).map(x => Math.round(x.top)));
          if (tops.size > 1) bad.push(`team name wraps inside "${part}" (${text})`);
        }
        i += part.length;
      }
      const lg = tm.querySelector(':scope > img.lg');
      if (lg) {
        const r = document.createRange(); r.selectNodeContents(tn);
        const first = [...r.getClientRects()].filter(x => x.width)[0];
        const L = lg.getBoundingClientRect();   // no box: the closed phone line leaves the logo out
        if (first && L.width && !same([L.top, L.bottom], [first.top, first.bottom])) bad.push(`logo not on the name's line (${text})`);
      }
    });
  }
  return bad;
}
const extra = (process.env.TS_LAYOUT_EXTRA || '').split(',').filter(Boolean);
const WIDTHS = [320, 375, 414, 768, 1024, 1280, 1440, 1920];
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json',
  '.webp': 'image/webp', '.png': 'image/png', '.woff2': 'font/woff2', '.svg': 'image/svg+xml' };
const server = http.createServer((req, res) => {
  let p = path.join(ROOT, decodeURIComponent(req.url.split('?')[0].split('#')[0]));
  if (p.startsWith(ROOT) && fs.existsSync(p) && fs.statSync(p).isDirectory()) p = path.join(p, 'index.html');
  if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
});
server.listen(0, async () => {
  const port = server.address().port;
  const browser = await chromium.launch();
  const bad = [];
  let n = 0;
  for (const rel of PAGES.concat(extra)) {
    let file = path.join(ROOT, rel.split('?')[0].split('#')[0]);
    if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
    if (!fs.existsSync(file)) { bad.push(`${rel}: missing`); continue; }
    for (const w of WIDTHS) {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/${rel}`, { waitUntil: rel.includes('?') ? 'networkidle' : 'load' });
      await page.waitForTimeout(rel.includes('?') ? 400 : 50);
      const sw = await page.evaluate(() => document.documentElement.scrollWidth);
      if (sw > w) bad.push(`${rel} at ${w}px: page is ${sw}px wide`);
      n++;
      await page.close();
    }
  }
  for (const rel of TEXT_CHECK) {
    for (const w of [390, 1366]) {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/${rel}`, { waitUntil: 'load' });
      const probs = await page.evaluate(textProblems, true);
      probs.slice(0, 8).forEach(p => bad.push(`${rel} at ${w}px: ${p}`));
      n++;
      await page.close();
    }
  }
  // the compare page (and old ?peer= links, which redirect to it) draws the same scoreboard and
  // season table as the static page
  {
    const text = async (u, w) => {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/${u}`, { waitUntil: 'networkidle' });
      if (u.includes('?')) await page.waitForSelector('#cmp .sbt');
      const out = await page.evaluate(() => {
        const root = document.querySelector('#cmp') || document;
        const t = s => [...root.querySelectorAll(s)].map(x => x.innerText.replace(/\s+/g, ' ').trim()).join(' | ');
        return { sb: t('.sbt'), tally: t('.tally'), tint: t('.sbt td.la, .sbt td.lb'), wide: t('.cmpt tbody'), cards: t('.cmpcards') };
      });
      await page.close();
      return out;
    };
    for (const w of [390, 1366]) {
      const a = await text('compare/karl-malone--michael-jordan.html', w);
      for (const u of ['player/karl-malone.html?peer=michael-jordan', 'compare/?a=karl-malone&b=michael-jordan']) {
        const b = await text(u, w);
        for (const k of Object.keys(a)) if (a[k] !== b[k]) bad.push(`${u} differs from the static page at ${w}px: ${k}`);
      }
      n++;
    }
  }
  // teammate help by season: no text block narrower than 120 px, and on desktop the chips wrap in
  // rows (never one chip per line while the row has room)
  for (const slug of ['keldon-johnson', 'michael-jordan', 'jordan-poole', 'lebron-james']) {
    for (const w of [390, 768, 1024, 1366, 1920]) {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/player/${slug}.html`, { waitUntil: 'load' });
      const probs = await page.evaluate(() => {
        const out = [], ul = document.querySelector('ul.helprows');
        if (!ul) return ['no help table'];
        ul.querySelectorAll('details').forEach(d => { d.open = true; });
        const tw = document.createTreeWalker(ul, NodeFilter.SHOW_TEXT);
        while (tw.nextNode()) {
          const n = tw.currentNode, t = n.textContent.trim();
          if (t.length < 12 || !n.parentElement.getClientRects().length) continue;
          const blk = n.parentElement.closest('p, .hnote, .chipsrow, .hbar, summary, li');
          const bw = blk.getBoundingClientRect().width;
          if (bw < 120) out.push(`text "${t.slice(0, 24)}" in a ${Math.round(bw)} px block`);
        }
        if (innerWidth >= 1024) ul.querySelectorAll('.chipsrow').forEach(c => {
          const ch = [...c.children];
          if (ch.length < 2) return;
          const need = ch.reduce((a, x) => a + x.getBoundingClientRect().width, 0);
          const tops = new Set(ch.map(x => Math.round(x.getBoundingClientRect().top)));
          if (tops.size === ch.length && c.getBoundingClientRect().width > need) out.push('chips stack one per line');
        });
        return out;
      });
      probs.slice(0, 4).forEach(x => bad.push(`player/${slug}.html help table at ${w}px: ${x}`));
      n++;
      await page.close();
    }
  }
  // leaderboards: no cell content wider than its column; at 1280 px every name on one line and every
  // season of a list column shown inside its cell; at 390 px the season list sits right under the name
  const boards = fs.readdirSync(path.join(ROOT, 'lists')).filter(f => f.endsWith('.html') &&
    fs.readFileSync(path.join(ROOT, 'lists', f), 'utf8').includes('class="tt board"'));
  for (const f of boards) {
    for (const w of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/lists/${f}`, { waitUntil: 'load' });
      const probs = await page.evaluate(() => {
        const out = [], wide = innerWidth >= 1100;
        document.querySelectorAll('table.board tbody tr').forEach(tr => {
          if (!tr.getClientRects().length) return;
          tr.querySelectorAll('td').forEach(td => {
            if (td.scrollWidth > td.clientWidth + 1) out.push(`${td.dataset.l} cell overflows (${td.scrollWidth} > ${td.clientWidth})`);
            const r = td.getBoundingClientRect();
            td.querySelectorAll('.ys, .tmn a').forEach(x => {
              const q = x.getBoundingClientRect();
              if (q.right > r.right + 1 || q.left < r.left - 1) out.push(`${td.dataset.l}: "${x.textContent}" outside its cell`);
            });
          });
          const a = tr.querySelector('td[data-l="Player"] .tmn a');
          if (wide && a) {
            const rg = document.createRange(); rg.selectNodeContents(a);
            const tops = new Set([...rg.getClientRects()].map(x => Math.round(x.top)));
            if (tops.size > 1 && a.textContent.length < 26) out.push(`name "${a.textContent}" on ${tops.size} lines`);
          }
          const lst = tr.querySelector('td.ylist'), pl = tr.querySelector('td[data-l="Player"]');
          if (!wide && lst && pl) {
            const tds = [...tr.querySelectorAll('td')].sort((x, y) => x.getBoundingClientRect().top - y.getBoundingClientRect().top);
            if (tds.indexOf(lst) !== tds.indexOf(pl) + 1) out.push(`season list not under "${pl.innerText.trim()}"`);
            if (getComputedStyle(lst).textAlign !== 'left') out.push('season list not left-aligned');
          }
        });
        return out;
      });
      [...new Set(probs)].slice(0, 6).forEach(x => bad.push(`lists/${f} at ${w}px: ${x}`));
      n++;
      await page.close();
    }
  }
  // With and without his teammates (both sort tabs): every row on one grid, photo or not. Names start
  // at one x, the Together / Without him / Gap columns line up, Compare buttons share one x on desktop
  // and the gap is one line there. Same name rule for "Most of it came from" and the swings list.
  for (const rel of ['player/bill-russell.html', 'player/draymond-green.html', 'player/michael-jordan.html',
                     'player/lebron-james.html', 'lists/teammate-swings.html?f=all']) {
    for (const w of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/${rel}`, { waitUntil: rel.includes('?') ? 'networkidle' : 'load' });
      for (const tab of ['g', 'gap']) {
        const btn = await page.$(`#mates .msort button[data-k="${tab}"]`);
        if (btn) await btn.click();
        const probs = await page.evaluate(() => {
          const out = [], wide = innerWidth >= 900;
          const xs = (rows, sel) => new Set(rows.map(r => r.querySelector(sel)).filter(Boolean)
            .map(x => Math.round(x.getBoundingClientRect().left)));
          const lis = [...document.querySelectorAll('#mates ol.mates > li')];
          if (lis.length) {
            if (xs(lis, '.who').size > 1) out.push('teammate names start at different x');
            for (const k of [1, 2, 3]) if (xs(lis, `.mrec > div:nth-child(${k})`).size > 1) out.push(`teammate column ${k} not aligned`);
            if (wide && xs(lis, '.more-btn').size > 1) out.push(`Compare buttons at ${[...xs(lis, '.more-btn')].join(', ')}`);
            if (wide) lis.forEach(li => {
              const dd = li.querySelector('.mrec > div:nth-child(3) dd'), rg = document.createRange();
              rg.selectNodeContents(dd);
              if (new Set([...rg.getClientRects()].map(x => Math.round(x.top))).size > 1) out.push(`gap on two lines: ${dd.textContent}`);
            });
          }
          const came = [...document.querySelectorAll('.rows.came > li')];
          if (xs(came, '.who').size > 1) out.push('"Most of it came from" names start at different x');
          const sw = [...document.querySelectorAll('ol.swl > li')].filter(li => li.getClientRects().length);
          if (xs(sw, '.pr').size > 1) out.push('swing names start at different x');
          return [...new Set(out)];
        });
        probs.slice(0, 4).forEach(x => bad.push(`${rel} (${tab}) at ${w}px: ${x}`));
        n++;
      }
      await page.close();
    }
  }
  // season pages on phones: the first row of every card ("#1 of 11", or the rank to date) stays on one line
  for (const f of fs.readdirSync(path.join(ROOT, 'seasons')).filter(x => /^\d{4}-\d{2}\.html$/.test(x))) {
    const page = await browser.newPage({ viewport: { width: 360, height: 900 } });
    await page.goto(`http://localhost:${port}/seasons/${f}`, { waitUntil: 'load' });
    for (const w of [360, 390]) {
      await page.setViewportSize({ width: w, height: 900 });
      const probs = await page.evaluate(() => {
        const vs = [...document.querySelectorAll('table.board tbody td:first-child .v')];
        if (!vs.length) return ['no ranks found'];
        return vs.filter(v => {
          const tw = document.createTreeWalker(v, NodeFilter.SHOW_TEXT), tops = new Set();
          while (tw.nextNode()) {
            const r = document.createRange(); r.selectNodeContents(tw.currentNode);
            [...r.getClientRects()].filter(x => x.width).forEach(x => tops.add(Math.round(x.top)));
          }
          return tops.size > 1;
        }).map(v => `"${v.textContent}" splits across lines`);
      });
      probs.slice(0, 2).forEach(x => bad.push(`seasons/${f} at ${w}px: ${x}`));
      n++;
    }
    await page.close();
  }
  // phones (360 and 390): in the teammate section and the swings list no value splits across lines: every number
  // (record, percentage, season, rank, gap) on one line, and a record and its percentage on the same line.
  // In "Playoffs, with and without him" every series and game record ("2–4", "12–6") stays on one line too
  // (only the records: other text in that table may still wrap at hyphens)
  for (const rel of ['player/bill-russell.html', 'player/draymond-green.html', 'player/john-stockton.html',
                     'player/lebron-james.html', 'player/jabari-smith.html', 'lists/teammate-swings.html', 'lists/teammate-swings.html?f=all']) {
    for (const w of [360, 390]) {
      const page = await browser.newPage({ viewport: { width: w, height: 900 } });
      await page.goto(`http://localhost:${port}/${rel}`, { waitUntil: rel.includes('?') ? 'networkidle' : 'load' });
      for (const tab of ['g', 'gap']) {
        const btn = await page.$(`#mates .msort button[data-k="${tab}"]`);
        if (btn) await btn.click();
        // phones show one line per teammate: open every one, so all its numbers are on screen
        await page.evaluate(() => document.querySelectorAll('#mates .lnb[aria-expanded="false"]').forEach(b => b.click()));
        const probs = await page.evaluate(() => {
          const out = [], lines = rs => new Set([...rs].filter(x => x.width > 0).map(x => Math.round(x.top))).size;
          const roots = [...document.querySelectorAll('#mates, ol.swl, table[aria-labelledby="cap-po"] span.mono')];
          roots.forEach(root => {
            const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), re = /[+\-−]?\$?\d[\d,.–:-]*%?/g;
            let t;
            while ((t = tw.nextNode())) {
              if (!t.parentElement.getClientRects().length) continue;
              let m; re.lastIndex = 0;
              while ((m = re.exec(t.data))) {
                const rg = document.createRange(); rg.setStart(t, m.index); rg.setEnd(t, m.index + m[0].length);
                if (lines(rg.getClientRects()) > 1) out.push(`"${m[0]}" split across lines`);
              }
            }
          });
          document.querySelectorAll('#mates .mrec .mono + .pc').forEach(pc => {
            const a = pc.previousElementSibling.getBoundingClientRect(), c = pc.getBoundingClientRect();
            if (Math.abs(a.top - c.top) > 2) out.push(`"${pc.previousElementSibling.textContent} ${pc.textContent}" on two lines`);
          });
          return [...new Set(out)];
        });
        probs.slice(0, 4).forEach(x => bad.push(`${rel} (${tab}) at ${w}px: ${x}`));
        n++;
        if (!(await page.$('#mates'))) break;
      }
      await page.close();
    }
  }
  await browser.close();
  server.close();
  console.log(`${n} page/width checks, ${bad.length} problems`);
  if (bad.length) { console.log(bad.join('\n')); process.exit(1); }
});
