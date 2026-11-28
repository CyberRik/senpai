// Senpai portfolio demo: automated, human-paced browser recording.
//
//   cd scripts/demo_recording
//   node record.mjs            # headless, writes out/senpai-demo.webm + out/segments.json
//   HEADED=1 node record.mjs   # watch it run (PowerShell: $env:HEADED=1; node record.mjs)
//
// Needs the Next dev server (web/, :3000) and the FastAPI backend (:8000) up.
// Every beat is wrapped so one broken selector logs a warning and the take
// continues. Check the console output before you publish a take.

import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

// ---------------------------------------------------------------------------
// Config. Edit these.
// ---------------------------------------------------------------------------

/** The ONE copilot prompt the junior sends. Name the deal so the model calls a
 *  deal tool straight away (one or two tool rounds, which keeps it fast). */
const PROMPT = "今週優先すべき案件はどれ？"; // ~23s, fires morning_briefing. Answers stream back in Japanese.

const DEAL_ID = "D005";      // junior's own at-risk deal (rep R05). Ringi crashes it to red, then the intervention recovers it to green
const ACCOUNT_ID = "C28";    // D005's customer (株式会社松田サービス)

const BASE_URL = (process.env.BASE_URL || "http://localhost:3000").replace(/\/$/, "");
const VIEWPORT = { width: 1440, height: 900 };
const HEADED = !!process.env.HEADED;
const PREWARM = process.env.PREWARM !== "0";
const TOGGLE_LANG = process.env.TOGGLE_LANG !== "0"; // start in Japanese, click "English" on camera
const RINGI_RERUN = process.env.RINGI_RERUN !== "0"; // apply the intervention and re-run (adds ~21s)
const CHAT_TIMEOUT_MS = Number(process.env.CHAT_TIMEOUT_MS || 90_000);
const TYPE_DELAY_MS = 110; // per character (Japanese prompt is short)    // per character

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, "out");
const VIDEO_NAME = "senpai-demo.webm";

const CREDS = {
  junior: { username: "itoushou", emp: "R05" },
  manager: { username: "tanakakenta", emp: "R01" },
};

// Routes to compile once before recording, as [path, role].
const WARM_ROUTES = [
  ["/", null],
  ["/login?role=junior", null],
  ["/login?role=manager", null],
  ["/junior", "junior"],
  ["/junior/accounts", "junior"],
  [`/junior/accounts/${ACCOUNT_ID}`, "junior"],
  ["/junior/training/ringi", "junior"],
  ["/manager", "manager"],
  ["/manager/warroom", "manager"],
  ["/admin/visualization", null],
  ["/admin/visualization/network", null],
  ["/admin/visualization/communities", null],
];

// ---------------------------------------------------------------------------
// Visible cursor and click ripple, injected into every document.
// ---------------------------------------------------------------------------
const CURSOR_SCRIPT = `
(() => {
  if (window.__demoCursor) return;
  window.__demoCursor = true;
  const install = () => {
    if (document.getElementById('__demo_cursor')) return;
    const style = document.createElement('style');
    style.textContent = \`
      #__demo_cursor{position:fixed;left:0;top:0;width:22px;height:22px;z-index:2147483647;pointer-events:none;
        transform:translate(-3px,-2px);transition:opacity .2s;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
      .__demo_ripple{position:fixed;z-index:2147483646;pointer-events:none;width:34px;height:34px;margin:-17px 0 0 -17px;
        border-radius:50%;border:3px solid rgba(232,72,85,.9);background:rgba(232,72,85,.18);animation:__demo_rip .55s ease-out forwards}
      @keyframes __demo_rip{from{transform:scale(.35);opacity:1}to{transform:scale(1.6);opacity:0}}
      nextjs-portal{display:none!important}
      #__demo_cursor.down svg{transform:scale(.86);transform-origin:3px 2px}
    \`;
    document.documentElement.appendChild(style);
    const c = document.createElement('div');
    c.id = '__demo_cursor';
    c.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2 L3 18 L7.5 13.8 L10.6 20.4 L13.4 19.1 L10.4 12.6 L16.6 12.6 Z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    const p = window.__demoPos || { x: -40, y: -40 };
    c.style.left = p.x + 'px'; c.style.top = p.y + 'px';
    document.documentElement.appendChild(c);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
  addEventListener('mousemove', (e) => {
    window.__demoPos = { x: e.clientX, y: e.clientY };
    const c = document.getElementById('__demo_cursor'); if (!c) install();
    const el = document.getElementById('__demo_cursor');
    if (el) { el.style.left = e.clientX + 'px'; el.style.top = e.clientY + 'px'; }
  }, true);
  addEventListener('mousedown', (e) => {
    const r = document.createElement('div'); r.className = '__demo_ripple';
    r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
    document.documentElement.appendChild(r); setTimeout(() => r.remove(), 700);
    document.getElementById('__demo_cursor')?.classList.add('down');
  }, true);
  addEventListener('mouseup', () => document.getElementById('__demo_cursor')?.classList.remove('down'), true);
})();
`;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(`[${new Date().toISOString().slice(11, 19)}]`, ...a);

let page;
let t0 = 0;
const mouse = { x: VIEWPORT.width * 0.62, y: VIEWPORT.height * 0.55 };
const segments = [];
const warnings = [];

const now = () => (Date.now() - t0) / 1000;

/** Run one storyline beat. Failures are logged, not fatal. */
async function beat(name, fn, { speed = 1 } = {}) {
  const start = now();
  log(`> ${name}`);
  try {
    await fn();
  } catch (e) {
    const msg = `beat "${name}" failed: ${e.message.split("\n")[0]}`;
    warnings.push(msg);
    log(`  ! ${msg}`);
  }
  segments.push({ name, start: +start.toFixed(2), end: +now().toFixed(2), speed });
}

const easeInOut = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);

/** Glide the real mouse (and the drawn cursor) to (x, y). */
async function glide(x, y, ms) {
  const dist = Math.hypot(x - mouse.x, y - mouse.y);
  const dur = ms ?? Math.min(900, Math.max(280, dist * 0.9));
  const steps = Math.max(8, Math.round(dur / 16));
  const sx = mouse.x, sy = mouse.y;
  for (let i = 1; i <= steps; i++) {
    const k = easeInOut(i / steps);
    await page.mouse.move(sx + (x - sx) * k, sy + (y - sy) * k);
    await sleep(dur / steps);
  }
  mouse.x = x; mouse.y = y;
}

/** Smoothly bring a locator into view inside whatever container scrolls it. */
async function reveal(loc, block = "center") {
  await loc.waitFor({ state: "visible", timeout: 15_000 });
  await loc.evaluate((el, b) => el.scrollIntoView({ behavior: "smooth", block: b, inline: "nearest" }), block);
  await sleep(650);
}

async function hover(loc, { pause = 250 } = {}) {
  await reveal(loc);
  const box = await loc.boundingBox();
  if (!box) throw new Error("no bounding box");
  await glide(box.x + box.width / 2, box.y + box.height / 2);
  await sleep(pause);
}

/** Glide to an element, then click it. */
async function click(loc, { pause = 180, after = 450 } = {}) {
  await hover(loc, { pause });
  await loc.click({ timeout: 10_000 });
  await sleep(after);
}

/** Smooth-scroll the page's main scroll container (app shells scroll <main>, not the window). */
async function scrollBy(dy, ms = 1100, selector = "main") {
  await page.evaluate(async ({ dy, ms, selector }) => {
    const pick = () => {
      const cands = [...document.querySelectorAll(selector)];
      const el = cands.find((e) => e.scrollHeight > e.clientHeight + 4);
      return el || document.scrollingElement;
    };
    const el = pick();
    const from = el.scrollTop;
    const to = Math.max(0, Math.min(el.scrollHeight - el.clientHeight, from + dy));
    const t0 = performance.now();
    await new Promise((done) => {
      const step = (t) => {
        const k = Math.min(1, (t - t0) / ms);
        const e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        el.scrollTop = from + (to - from) * e;
        if (k < 1) requestAnimationFrame(step); else done();
      };
      requestAnimationFrame(step);
    });
  }, { dy, ms, selector });
  await sleep(200);
}

async function scrollTop(selector = "main", ms = 900) {
  await scrollBy(-100_000, ms, selector);
}

function cookiesFor(role, lang = "en") {
  const url = BASE_URL;
  const c = [{ name: "senpai.lang", value: lang, url }];
  if (role) {
    c.push({ name: "senpai.role", value: role, url });
    c.push({ name: "senpai.user", value: CREDS[role].username, url });
    c.push({ name: "senpai.emp", value: CREDS[role].emp, url });
  }
  return c;
}

// ---------------------------------------------------------------------------
// 1. Pre-warm (throwaway context, nothing recorded)
// ---------------------------------------------------------------------------
async function prewarm(browser) {
  log("pre-warming routes (Next dev compiles each on first hit)...");
  for (const [route, role] of WARM_ROUTES) {
    const ctx = await browser.newContext({ viewport: VIEWPORT });
    await ctx.addCookies(cookiesFor(role));
    await ctx.addInitScript(() => { try { localStorage.setItem("senpai.intro.v1", "1"); } catch {} });
    const p = await ctx.newPage();
    const t = Date.now();
    try {
      await p.goto(BASE_URL + route, { waitUntil: "load", timeout: 180_000 });
      await p.waitForLoadState("networkidle", { timeout: 8_000 }).catch(() => {});
      log(`  warm ${route.padEnd(36)} ${Date.now() - t}ms`);
    } catch (e) {
      log(`  warm ${route} FAILED: ${e.message.split("\n")[0]}`);
    }
    await ctx.close();
  }
}

// ---------------------------------------------------------------------------
// 2. The storyline
// ---------------------------------------------------------------------------
async function signIn(role) {
  const cta = role === "manager" ? /Continue as Manager/i : /Continue as Junior/i;
  await page.getByRole("link", { name: cta }).waitFor({ timeout: 15_000 });
  await sleep(700);
  await click(page.getByRole("link", { name: cta }), { after: 300 });
  await page.waitForURL(/\/login/, { timeout: 15_000 });
  await sleep(900);
  await click(page.getByRole("button", { name: /Fill these in/i }), { after: 500 });
  await click(page.getByRole("button", { name: /^Sign in$/i }), { after: 200 });
  await page.waitForURL(new RegExp(`/${role}(\\b|/|$)`), { timeout: 30_000 });
}

async function storyline() {
  // -- Landing + language toggle -------------------------------------------
  await beat("landing", async () => {
    await page.goto(BASE_URL + "/", { waitUntil: "load" });
    await page.mouse.move(mouse.x, mouse.y);
    await sleep(1600);
    if (TOGGLE_LANG) {
      await click(page.getByRole("button", { name: "English", exact: true }).first(), { after: 1300 });
    }
  });

  await beat("login-junior", () => signIn("junior"));

  // -- Command Center + one copilot prompt ----------------------------------
  await beat("command-center", async () => {
    const composer = page.getByPlaceholder(/Type \/ to pick a skill/i);
    await composer.waitFor({ timeout: 30_000 });
    await sleep(1200);
    // A quick look at today's deals in the context pane.
    const deals = page.locator("aside [role=button]");
    if (await deals.count()) await hover(deals.first(), { pause: 700 });
    await click(composer, { after: 300 });
    await composer.pressSequentially(PROMPT, { delay: TYPE_DELAY_MS });
    await sleep(600);
    await page.keyboard.press("Enter");
  });

  await beat("chat-wait", async () => {
    // Done = the export buttons render; they only appear once the turn stops streaming.
    const done = page.locator('button[title="Export to Excel (.xlsx)"]');
    const deadline = Date.now() + CHAT_TIMEOUT_MS;
    // The app only auto-scrolls on new messages, not on streamed tokens. Follow the stream.
    while (Date.now() < deadline) {
      if (await done.count()) break;
      if (await page.locator(".text-destructive").count()) throw new Error("assistant turn errored");
      await page.evaluate(() => {
        const el = document.querySelector("div.overflow-y-auto.space-y-8");
        if (el && el.scrollHeight - el.scrollTop - el.clientHeight > 40) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
      });
      await sleep(1200);
    }
    if (!(await done.count())) throw new Error(`no answer within ${CHAT_TIMEOUT_MS / 1000}s`);
  }, { speed: 4 }); // make_gif.mjs fast-forwards this segment in the -fast cut

  await beat("chat-answer", async () => {
    await sleep(1200);
    // Expand the execution timeline, then the first tool card (args + result).
    const summary = page.locator("summary").filter({ hasText: /Investigation complete/i }).last();
    if (await summary.count()) {
      await click(summary, { after: 700 });
      const tool = summary.locator("xpath=..").locator("div.cursor-pointer").first();
      if (await tool.count()) {
        await click(tool, { after: 900 });
        await reveal(tool, "start");
      }
    } else {
      warnings.push("chat-answer: no tool-call timeline found (model answered without tools?)");
    }
    await sleep(2200);
    // Read back through the answer.
    await page.evaluate(() => {
      const el = document.querySelector("div.overflow-y-auto.space-y-8");
      el?.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    });
    await sleep(2000);
  });

  // -- Account page -> deal drawer -> Ringi ---------------------------------
  // speed: fast-forward factor applied by make_gif.mjs in the -fast cut only.
  await beat("account", async () => {
    await click(page.getByRole("link", { name: /^Accounts$/ }).first(), { after: 300 });
    await page.waitForURL(/\/junior\/accounts$/, { timeout: 20_000 });
    const card = page.locator(`a[href="/junior/accounts/${ACCOUNT_ID}"]`);
    await card.waitFor({ timeout: 20_000 });
    await sleep(800);
    await click(card, { after: 300 });
    await page.waitForURL(new RegExp(`/junior/accounts/${ACCOUNT_ID}$`), { timeout: 20_000 });
    await page.getByRole("heading", { level: 1 }).waitFor({ timeout: 20_000 });
    await sleep(1800);
    await scrollBy(380, 1200);
    await sleep(1400);
    await scrollBy(420, 1200);
    await sleep(1200);
    const dealRow = page.getByRole("button").filter({ hasText: DEAL_ID }).first();
    await click(dealRow, { after: 1400 });
  }, { speed: 1.3 });

  await beat("ringi-run", async () => {
    const rehearse = page.locator(`a[href="/junior/training/ringi?deal=${DEAL_ID}"]`);
    if (await rehearse.count()) {
      await click(rehearse, { after: 200 });
    } else {
      // Fallback: open the simulator directly (auto-runs with ?deal=).
      warnings.push("ringi: deal drawer link not found, navigated directly");
      await page.goto(`${BASE_URL}/junior/training/ringi?deal=${DEAL_ID}`);
    }
    await page.waitForURL(/\/junior\/training\/ringi/, { timeout: 20_000 });
    await glide(VIEWPORT.width * 0.45, VIEWPORT.height * 0.5, 600);
    // Completion = the intervention sandbox renders (only after "done").
    await page.getByText("Simulate an intervention").waitFor({ timeout: 90_000 });
    await sleep(1500);
  }, { speed: 1.5 });

  if (RINGI_RERUN) {
    await beat("ringi-intervene", async () => {
      await reveal(page.getByText("Simulate an intervention"), "center");
      const dm = page.locator("select").filter({ has: page.locator('option[value=""]', { hasText: /pick a decision-maker/i }) });
      await hover(dm, { pause: 300 });
      await dm.selectOption({ index: 1 });
      await sleep(900);
      await click(page.getByRole("button", { name: /Apply & re-run audit/i }), { after: 400 });
      await scrollTop("main", 900);
      await page.getByText(/Reached likely-approval/i).waitFor({ timeout: 90_000 });
      await sleep(800);
      await reveal(page.getByText(/Reached likely-approval/i), "center");
      await sleep(2200);
    }, { speed: 1.5 });
  }

  // -- Switch persona: manager -> War Room ----------------------------------
  await beat("switch-to-manager", async () => {
    await click(page.locator("aside").getByRole("button", { name: /Sign out/i }), { after: 300 });
    await page.waitForURL((u) => new URL(u).pathname === "/", { timeout: 20_000 });
    await signIn("manager");
    await sleep(2200);
    await scrollBy(320, 1100);
    await sleep(1200);
  });

  await beat("warroom", async () => {
    await click(page.getByRole("link", { name: /^War Room$/ }).first(), { after: 300 });
    await page.waitForURL(/\/manager\/warroom/, { timeout: 20_000 });
    const play = page.getByRole("button", { name: /^(Replay|Play)$/ });
    await play.waitFor({ timeout: 20_000 });
    await sleep(1500);
    await click(play, { after: 300 });
    await glide(VIEWPORT.width * 0.55, VIEWPORT.height * 0.62, 900);
    // ~26 weekly frames x 680ms. Wait for the replay to end (button flips back to "Replay").
    await page.getByRole("button", { name: /^Replay$/ }).waitFor({ timeout: 30_000 });
    await sleep(1500);
  }, { speed: 1.5 });

  // -- Admin: GraphRAG visualization ----------------------------------------
  await beat("graphrag", async () => {
    await page.goto(BASE_URL + "/admin/visualization", { waitUntil: "load" });
    await page.mouse.move(mouse.x, mouse.y);
    await page.getByText("Graph-RAG Showcase").waitFor({ timeout: 20_000 });
    await sleep(1800);
    await click(page.locator('main a[href="/admin/visualization/network"]'), { after: 300 });
    await page.locator("canvas").first().waitFor({ timeout: 30_000 });
    const box = await page.locator("canvas").first().boundingBox();
    if (box) {
      // Drift across the force graph while it settles.
      await glide(box.x + box.width * 0.35, box.y + box.height * 0.4, 1200);
      await sleep(1500);
      await glide(box.x + box.width * 0.62, box.y + box.height * 0.55, 1600);
    }
    await sleep(3000);
  });

  await beat("communities", async () => {
    await page.goto(BASE_URL + "/admin/visualization/communities", { waitUntil: "load" });
    await page.mouse.move(mouse.x, mouse.y);
    await page.getByText("Community Map").first().waitFor({ timeout: 20_000 });
    const tile = page.locator("button[title*='deals']").first();
    await tile.waitFor({ timeout: 20_000 });
    await sleep(1500);
    await click(tile, { after: 2500 });
    await scrollBy(300, 1200);
    await sleep(2200);
  });
}

// ---------------------------------------------------------------------------
async function main() {
  fs.mkdirSync(OUT, { recursive: true });

  // Fail fast if the frontend is not up.
  try {
    const r = await fetch(BASE_URL + "/login", { signal: AbortSignal.timeout(180_000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
  } catch (e) {
    console.error(`Frontend not reachable at ${BASE_URL} (${e.message}). Start it: cd web; npm run dev`);
    process.exit(1);
  }
  try {
    await fetch((process.env.API_BASE || "http://127.0.0.1:8000") + "/docs", { signal: AbortSignal.timeout(4000) });
  } catch {
    log("WARNING: backend :8000 not reachable. Pages will show fallback/empty data and the chat will fail.");
  }

  const browser = await chromium.launch({ headless: !HEADED });
  if (PREWARM) await prewarm(browser);

  const tmpVideoDir = path.join(OUT, "raw");
  fs.rmSync(tmpVideoDir, { recursive: true, force: true });
  const ctx = await browser.newContext({
    viewport: VIEWPORT,
    deviceScaleFactor: 1,
    recordVideo: { dir: tmpVideoDir, size: VIEWPORT },
    locale: "en-US",
  });
  await ctx.addCookies(cookiesFor(null, TOGGLE_LANG ? "ja" : "en"));
  await ctx.addInitScript(() => { try { localStorage.setItem("senpai.intro.v1", "1"); } catch {} });
  await ctx.addInitScript(CURSOR_SCRIPT);

  page = await ctx.newPage();
  t0 = Date.now();
  page.setDefaultTimeout(20_000);

  try {
    await storyline();
  } finally {
    await sleep(800);
    const video = page.video();
    await ctx.close(); // flushes the video
    const src = await video.path();
    const dst = path.join(OUT, VIDEO_NAME);
    fs.copyFileSync(src, dst);
    fs.rmSync(tmpVideoDir, { recursive: true, force: true });
    fs.writeFileSync(
      path.join(OUT, "segments.json"),
      JSON.stringify({ video: VIDEO_NAME, total: +now().toFixed(2), segments, warnings }, null, 2),
    );
    await browser.close();
    log(`video:    ${dst}`);
    log(`segments: ${path.join(OUT, "segments.json")}`);
    for (const s of segments) log(`  ${s.name.padEnd(20)} ${s.start.toFixed(1).padStart(6)}s -> ${s.end.toFixed(1).padStart(6)}s  (${(s.end - s.start).toFixed(1)}s)`);
    if (warnings.length) {
      log(`${warnings.length} warning(s):`);
      for (const w of warnings) log("  - " + w);
    }
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
