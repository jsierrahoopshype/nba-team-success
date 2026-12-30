// (c) 2026 HoopsMatic. All rights reserved.
// Player pages on phones: one line per season, opponent and teammate (assets/ts.js, part 5).
//   node tests/lines.js            (needs Playwright + Chromium, like tests/layout.js)
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const ROOT = path.resolve(__dirname, '..');
let failed = 0;
const ok = (name, pass, detail) => { console.log((pass ? 'ok    ' : 'FAIL  ') + name + (pass ? '' : '  ' + JSON.stringify(detail))); if (!pass) failed++; };
(async () => {
  const server = http.createServer((req, res) => {
    const f = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]).replace(/^\/team-success/, ''));
    if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
    const type = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }[path.extname(f)];
    res.writeHead(200, type ? { 'Content-Type': type } : {});
    res.end(fs.readFileSync(f));
  });
  await new Promise((r) => server.listen(0, r));
  const base = `http://localhost:${server.address().port}/team-success/player/`;
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await page.route(/^https:/, (r) => r.abort());
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const file = fs.readFileSync(path.join(ROOT, 'player/lebron-james.html'), 'utf8');
  const rowsIn = (cap) => (file.split(`aria-labelledby="${cap}"`)[1].split('</table>')[0].match(/<tr/g) || []).length - 1;
  await page.goto(base + 'lebron-james.html');
  for (const cap of ['cap-seasons', 'cap-lineup', 'cap-opp', 'cap-po', 'cap-arr']) {
    const r = await page.evaluate((c) => {
      const t = [...document.querySelectorAll(`table[aria-labelledby="${c}"] tbody tr`)], v = t.filter((x) => x.offsetParent);
      return { rows: t.length, shown: v.length, tall: Math.max(...v.map((x) => x.offsetHeight)), low: Math.min(...v.map((x) => x.offsetHeight)) };
    }, cap);
    ok(`${cap}: every row in the page, one line each (44 to 60px)`, r.rows === rowsIn(cap) && r.low >= 44 && r.tall <= 60, [r, rowsIn(cap)]);
  }
  ok('no sideways scrolling', await page.evaluate(() => document.documentElement.scrollWidth) === 390);
  // sorting works on the whole list: the lowest finish comes first although it may start hidden
  await page.locator('.lnsort select').nth(1).selectOption({ label: 'On court per 100' });
  const top = await page.evaluate(() => { const v = [...document.querySelectorAll('table[aria-labelledby="cap-lineup"] td[data-l="On court per 100"]')].map((c) => +c.dataset.value); return v[0] === Math.max(...v.filter((x) => !isNaN(x))); });
  ok('sorting uses the hidden rows too', top);
  const season = page.locator('table[aria-labelledby="cap-seasons"] tbody tr').nth(5);
  await season.locator('.lnb').click();
  ok('one tap opens a season with every number', await season.locator('td:visible').count() === 9);
  await page.locator('ul.helprows .lnb').nth(3).click();
  await page.locator('#mates .lnb').nth(2).click();
  const link = page.locator('#mates li.ln-open strong a');
  await link.scrollIntoViewIfNeeded();
  const y = await page.evaluate(() => Math.round(scrollY));
  await link.click();
  await page.waitForFunction(() => !/lebron-james/.test(location.pathname));
  await page.goBack(); await page.waitForTimeout(800);
  const back = await page.evaluate(() => ({ y: Math.round(scrollY), open: document.querySelectorAll('.ln-open').length }));
  ok('Back: same rows open, same place', back.open === 3 && Math.abs(back.y - y) < 5, [y, back]);
  await page.goto('about:blank');
  await page.goto(base + 'lebron-james.html?vs=BOS#vs-BOS');
  await page.waitForSelector('#games-BOS');
  ok('a link to one opponent opens its line and games', await page.locator('#vs-BOS.ln-open').count() === 1);
  await page.locator('#vs-BOS .lnb').click();
  ok('closing the line closes the games', await page.locator('#games-BOS').count() === 0);
  await page.locator('#opp-form [data-k="4"]').click();
  await page.waitForFunction(() => document.querySelector('table.opp').dataset.k === '4');
  ok('playoffs tab: lines again', await page.evaluate(() => [...document.querySelectorAll('table.opp tbody tr')].every((r) => r.classList.contains('ln'))));
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('about:blank'); await page.goto(base + 'lebron-james.html');
  ok('desktop keeps its tables', await page.evaluate(() => [...document.querySelectorAll('.tt.sortable tbody tr')].every((r) => r.offsetParent) && ![...document.querySelectorAll('.lnb,.lnh,.lnc,.lnq,.lnm,.lnsort')].some((x) => x.offsetParent)));
  ok('no script errors', !errors.length, errors);
  await browser.close(); server.close();
  process.exit(failed ? 1 : 0);
})();
