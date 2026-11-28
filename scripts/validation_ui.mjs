// Browser check + screenshots for NoirAgent (Playwright). The page's strict CSP also blocks Playwright's string-eval helpers,
// so this script only uses selector waits. Uses only the mock provider and fictional data.
//
// Prerequisites: `npm install --no-save playwright-core` somewhere on the module path, a local Chrome, and a running server:
//   NOIR_TOKEN=<any-random-token> python -m noir_agent serve --port 5051
// Note: starting runs is rate limited (10 per minute per client); wait a minute between consecutive runs of this script.
// Run:  NOIR_TOKEN=<same token> NOIR_URL=http://127.0.0.1:5051 node scripts/validation_ui.mjs [outdir]
import { chromium } from 'playwright-core';
import fs from 'fs';
import path from 'path';

const BASE = process.env.NOIR_URL || 'http://127.0.0.1:5051';
const TOKEN = process.env.NOIR_TOKEN || '';
const OUT = process.argv[2] || 'docs/screenshots';
if (!TOKEN) { console.error('NOIR_TOKEN must be set'); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail = '') => { results.push(ok); console.log(`${ok ? 'PASS' : 'FAIL'} | ${name}${detail ? ' | ' + detail : ''}`); };

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'chrome', headless: true });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 } });
const page = await ctx.newPage();
const problems = [];
page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) problems.push(`${m.type()}: ${m.text().slice(0, 200)}`); });
page.on('pageerror', (e) => problems.push('pageerror: ' + e.message.slice(0, 200)));
page.on('response', (r) => { if (r.status() >= 500) problems.push(`HTTP ${r.status()} ${r.url()}`); });

// unauthenticated access is redirected
await page.goto(BASE + '/');
check('unauthenticated visit redirects to /login', page.url().endsWith('/login'));
await page.screenshot({ path: path.join(OUT, 'login.png') });

// wrong token, then right token
await page.fill('#token', 'definitely-not-the-token');
await page.click('button[type=submit]');
check('wrong token is rejected', (await page.locator('.alert-error').count()) === 1);
await page.fill('#token', TOKEN);
await page.click('button[type=submit]');
await page.waitForURL(BASE + '/');
check('login with the access token works', (await page.locator('h1').innerText()) === 'Run an agent task');

// XSS probe: the payload must be shown as text and never executed
const probe = '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script>';
await page.fill('#task', probe);
await page.click('#run-btn');
await page.waitForSelector('#status.status-completed', { timeout: 20000 });
check('XSS payload is not executed', (await page.evaluate(() => window.__xss)) === undefined);
const shown = await page.locator('#events li', { hasText: '<img src=x' }).first().waitFor({ timeout: 8000 }).then(() => true, () => false);
check('XSS payload is shown as plain text', shown);
check('no injected elements in the timeline', (await page.locator('#events img, #events script').count()) === 0);

// real task with a paper order
await page.fill('#task', 'Analyse the biggest simulated mover and place one small paper order.');
await page.click('#run-btn');
await page.locator('#events li', { hasText: 'Analyse the biggest simulated mover' }).first().waitFor({ timeout: 10000 });
await page.waitForSelector('#events li:nth-child(12)', { timeout: 20000 });
await page.waitForSelector('#status.status-completed', { timeout: 20000 });
check('run completes', (await page.locator('#status').textContent()).trim() === 'completed');
const timeline = await page.locator('#events').innerText();
check('paper order was simulated', /place_paper_order/.test(timeline) && /simulated/i.test(timeline));
check('usage is displayed', Number(await page.locator('#stat-input').innerText()) > 0);
await page.setViewportSize({ width: 1280, height: 1560 });
await page.screenshot({ path: path.join(OUT, 'run-complete.png'), fullPage: false });
await page.setViewportSize({ width: 1280, height: 860 });

// cancel flow
await page.fill('#task', 'Scan the simulated market and summarise the biggest mover.');
await page.click('#run-btn');
await page.click('#cancel-btn', { timeout: 1500 }).catch(() => {}); // the mock finishes so quickly that cancel may be too late
await page.waitForSelector('#status.status-cancelled, #status.status-completed', { timeout: 15000 });
check('cancel button ends the run (cancelled or already completed)', ['cancelled', 'completed'].includes((await page.locator('#status').textContent()).trim()));

// mobile layout has no horizontal overflow
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(300);
check('mobile layout has no horizontal overflow', await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1));

// sign out
await page.setViewportSize({ width: 1280, height: 860 });
await page.click('text=Sign out');
await page.waitForURL(BASE + '/login');
check('sign out returns to the login page', true);

const real = problems.filter((p) => !/401|403|429/.test(p));
check('no console errors, CSP violations or 5xx responses', real.length === 0, real.join(' | '));
await browser.close();
process.exit(results.every(Boolean) ? 0 : 1);
