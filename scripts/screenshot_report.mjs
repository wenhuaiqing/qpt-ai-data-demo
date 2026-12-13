// Playwright is not a dependency of this repo: point PLAYWRIGHT_MODULE at any installed copy, e.g.
// PLAYWRIGHT_MODULE=/path/to/node_modules/playwright/index.mjs node scripts/screenshot_report.mjs
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
import fs from 'fs';
const cfg = JSON.parse(fs.readFileSync('cfg.json'));
const html = `<!doctype html><html><body style="margin:0"><div id="r" style="width:1280px;height:720px"></div>
<script src="https://cdn.jsdelivr.net/npm/powerbi-client@2.23.1/dist/powerbi.min.js"></script>
<script>
const models = window['powerbi-client'].models;
const rep = powerbi.embed(document.getElementById('r'), {type:'report', id:'${cfg.id}', embedUrl:'${cfg.embedUrl}',
  accessToken:'${cfg.token}', tokenType: models.TokenType.Embed, settings:{panes:{filters:{visible:false}, pageNavigation:{visible:true}}}});
window.errors=[]; rep.on('error', e => window.errors.push(JSON.stringify(e.detail)));
rep.on('rendered', () => { window.rendered = (window.rendered||0)+1; });
window.rep = rep;
</script></body></html>`;
fs.writeFileSync('index.html', html);
const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1280,height:720}});
await p.goto('file://' + process.cwd() + '/index.html');
await p.waitForFunction(() => window.rendered || window.errors.length, null, {timeout: 90000});
const pages = await p.evaluate(async () => (await window.rep.getPages()).map(x => x.name));
for (const name of pages) {
  await p.evaluate(async n => { window.rendered = 0; await window.rep.setPage(n); }, name);
  await p.waitForFunction(() => window.rendered || window.errors.length, null, {timeout: 60000});
  await p.waitForTimeout(3000);
  await p.screenshot({path: `page-${name}.png`});
}
console.log('pages', pages, 'errors', await p.evaluate(() => window.errors));
await b.close();
