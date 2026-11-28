// Convert the recorded webm into shareable formats.
//
//   node make_gif.mjs [path/to/video.webm]
//
// Reads out/segments.json (written by record.mjs) and produces, in out/:
//   senpai-demo.mp4        full take, h264 yuv420p crf 20
//   senpai-demo-fast.mp4   same take with slow waits (chat streaming) fast-forwarded
//   senpai-demo.gif        GIF of the fast cut, 960px wide, 12 fps, palettegen/paletteuse
//   senpai-chat.gif        highlight GIF of just the copilot chat beat
//
// Uses ffmpeg from PATH, falling back to the ffmpeg-static npm package if installed.

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, "out");
const GIF_WIDTH = Number(process.env.GIF_WIDTH || 960);
const GIF_FPS = Number(process.env.GIF_FPS || 12);
const LEAD_TRIM = Number(process.env.LEAD_TRIM || 0.8); // blank frames before the first page paints

async function findFfmpeg() {
  const probe = spawnSync("ffmpeg", ["-version"], { encoding: "utf8" });
  if (probe.status === 0) return "ffmpeg";
  try {
    const mod = await import("ffmpeg-static");
    if (mod.default) return mod.default;
  } catch {}
  console.error("ffmpeg not found. Install it (winget install --id Gyan.FFmpeg -e) or: npm i -D ffmpeg-static");
  process.exit(1);
}

function run(ff, args, label) {
  console.log(`\n== ${label}`);
  const r = spawnSync(ff, ["-hide_banner", "-loglevel", "error", "-stats", "-y", ...args], { stdio: "inherit" });
  if (r.status !== 0) {
    console.error(`ffmpeg failed: ${label}`);
    process.exit(r.status ?? 1);
  }
}

const size = (f) => `${(fs.statSync(f).size / 1024 / 1024).toFixed(1)} MB`;

const ff = await findFfmpeg();
const metaPath = path.join(OUT, "segments.json");
const meta = fs.existsSync(metaPath) ? JSON.parse(fs.readFileSync(metaPath, "utf8")) : { segments: [] };
const input = process.argv[2] ? path.resolve(process.argv[2]) : path.join(OUT, meta.video || "senpai-demo.webm");
if (!fs.existsSync(input)) {
  console.error(`No video at ${input}. Run: node record.mjs`);
  process.exit(1);
}
const o = (n) => path.join(OUT, n);
const H264 = ["-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an"];
const gifFilter = (pre) =>
  `${pre}fps=${GIF_FPS},scale=${GIF_WIDTH}:-1:flags=lanczos,split[a][b];` +
  `[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle`;

// 1. Full mp4 (drop the blank lead-in).
run(ff, ["-ss", String(LEAD_TRIM), "-i", input, ...H264, o("senpai-demo.mp4")], "full mp4");

// 2. Fast cut: every segment with speed > 1 is fast-forwarded; gaps play at 1x.
const segs = (meta.segments || []).filter((s) => s.end > s.start).sort((a, b) => a.start - b.start);
const pieces = [];
let cursor = LEAD_TRIM;
for (const s of segs) {
  const st = Math.max(s.start, cursor);
  if (s.end <= st) continue;
  if ((s.speed || 1) > 1) {
    if (st > cursor + 0.05) pieces.push({ start: cursor, end: st, speed: 1 });
    pieces.push({ start: st, end: s.end, speed: s.speed });
    cursor = s.end;
  }
}
pieces.push({ start: cursor, end: null, speed: 1 });
let fastSrc = o("senpai-demo.mp4");
if (pieces.length > 1) {
  const parts = pieces.map((p, i) =>
    `[0:v]trim=start=${p.start.toFixed(3)}${p.end != null ? `:end=${p.end.toFixed(3)}` : ""},setpts=(PTS-STARTPTS)/${p.speed}[v${i}]`);
  const filter = `${parts.join(";")};${pieces.map((_, i) => `[v${i}]`).join("")}concat=n=${pieces.length}:v=1:a=0[out]`;
  run(ff, ["-i", input, "-filter_complex", filter, "-map", "[out]", ...H264, o("senpai-demo-fast.mp4")], "fast-cut mp4");
  fastSrc = o("senpai-demo-fast.mp4");
} else {
  console.log("\n(no speed>1 segments in segments.json; fast cut = full mp4)");
}

// 3. GIF of the fast cut.
run(ff, ["-i", fastSrc, "-filter_complex", gifFilter("[0:v]"), "-loop", "0", o("senpai-demo.gif")], "full gif");

// 4. Chat highlight GIF (typing the prompt -> streamed answer -> expanded tool card).
const pick = (n) => segs.find((s) => s.name === n);
const cStart = pick("command-center"), cEnd = pick("chat-answer") || pick("chat-wait");
if (cStart && cEnd) {
  const wait = pick("chat-wait");
  const ss = cStart.start, to = cEnd.end;
  // Same fast-forward of the waiting stretch, so the GIF stays short.
  let filter;
  if (wait && (wait.speed || 1) > 1) {
    filter =
      `[0:v]trim=start=${ss}:end=${wait.start},setpts=PTS-STARTPTS[c0];` +
      `[0:v]trim=start=${wait.start}:end=${wait.end},setpts=(PTS-STARTPTS)/${wait.speed}[c1];` +
      `[0:v]trim=start=${wait.end}:end=${to},setpts=PTS-STARTPTS[c2];` +
      `[c0][c1][c2]concat=n=3:v=1:a=0,` + gifFilter("");
  } else {
    filter = `[0:v]trim=start=${ss}:end=${to},setpts=PTS-STARTPTS,` + gifFilter("");
  }
  run(ff, ["-i", input, "-filter_complex", filter, "-loop", "0", o("senpai-chat.gif")], "chat highlight gif");
} else {
  console.log("\n(chat segments missing from segments.json; skipped senpai-chat.gif)");
}

console.log("\nDone:");
for (const f of ["senpai-demo.mp4", "senpai-demo-fast.mp4", "senpai-demo.gif", "senpai-chat.gif"]) {
  if (fs.existsSync(o(f))) console.log(`  ${o(f)}  ${size(o(f))}`);
}
