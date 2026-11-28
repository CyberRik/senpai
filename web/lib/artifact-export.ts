// Senpai Workspace — artifact → spreadsheet export.
//
// Export is a SERIALIZER, not a generator. It reformats an already-grounded,
// immutable Artifact into an .xlsx workbook the rep can open in Excel — it adds
// no facts and invents no cells. Every value written here comes straight off the
// Artifact (sections / commentary / evidence) that a deterministic skill
// produced; the LLM never touches a number on this path. Provenance travels
// into the file as a dedicated "Sources" sheet, so the workbook stays auditable
// after it leaves Senpai.
//
// Format: a true multi-sheet .xlsx via `write-excel-file` (browser build, no
// server round-trip). Two sheets: the content brief + a Sources tab. The sheet
// builders below are the only Excel-aware seam.

import type { Artifact } from "./artifacts";

const KIND_LABEL: Record<Artifact["kind"], { ja: string; en: string }> = {
  review: { ja: "レビュー", en: "Review" },
  account_brief: { ja: "アカウント概要", en: "Account Brief" },
  research: { ja: "リサーチ", en: "Research" },
};

const EVIDENCE_LABEL: Record<string, string> = {
  deal: "Deal", spr: "SPR", principle: "Principle", playbook: "Playbook", web: "Web",
};

// Strip the lightweight markdown the cards render (**bold**) and unwrap the
// senior-tip chrome into plain text so cells read cleanly in a spreadsheet.
const SENIOR_RE = /^先輩の知見\(出典 (.+?) \/ 確度(.+?)\): ([\s\S]+)$/;
function plain(s: string): string {
  const m = s.match(SENIOR_RE);
  if (m) return `先輩の知見 (${m[1]} / 確度${m[2]}): ${m[3]}`;
  return s.replace(/\*\*/g, "");
}

// --- write-excel-file cell helpers -----------------------------------------
// A sheet is a 2-D array of cells; `null` is an empty cell. We keep every value
// a String (amounts already live inside formatted text), bolding headings.
type Cell = { value: string; type: StringConstructor; fontWeight?: "bold"; wrap?: boolean } | null;
type SheetData = Cell[][];

const txt = (value: string, o?: { bold?: boolean; wrap?: boolean }): Cell =>
  ({ value, type: String, ...(o?.bold ? { fontWeight: "bold" } : {}), ...(o?.wrap ? { wrap: true } : {}) });

function contentSheet(a: Artifact, lang: "ja" | "en"): SheetData {
  const ja = lang === "ja";
  const kind = KIND_LABEL[a.kind];
  const rows: SheetData = [];

  const heading = (ja ? kind.ja : kind.en) + (a.entity?.name ? ` — ${a.entity.name}` : "");
  rows.push([txt(heading, { bold: true })]);
  rows.push([txt(ja ? "種別" : "Kind", { bold: true }), txt(ja ? kind.ja : kind.en)]);
  if (a.entity?.name) {
    rows.push([txt(ja ? "対象" : "Subject", { bold: true }),
      txt(a.entity.name + (a.entity.type === "deal" ? ` (${a.entity.id})` : ""))]);
  }
  if (a.band) rows.push([txt(ja ? "判定" : "Band", { bold: true }), txt(a.band.toUpperCase())]);
  rows.push([txt(ja ? "生成日時" : "Generated", { bold: true }), txt(new Date(a.createdAt).toISOString())]);
  rows.push([txt(ja ? "生成元" : "Produced by", { bold: true }), txt(a.producedBy)]);
  rows.push([null]);

  for (const s of a.sections) {
    if (!s.body.length) continue;
    rows.push([txt(ja ? s.titleJa : s.titleEn, { bold: true })]);
    for (const line of s.body) rows.push([null, txt(plain(line), { wrap: true })]);
    rows.push([null]);
  }

  if (a.commentary) {
    rows.push([txt(ja ? "先輩の見立て" : "Senior's read", { bold: true })]);
    for (const line of a.commentary.replace(/\r/g, "").split("\n")) {
      if (line.trim()) rows.push([null, txt(plain(line.trim()), { wrap: true })]);
    }
  }

  return rows;
}

function sourcesSheet(a: Artifact, lang: "ja" | "en"): SheetData {
  const ja = lang === "ja";
  const rows: SheetData = [];
  rows.push([txt(ja ? "根拠・出典" : "Evidence / Provenance", { bold: true })]);
  rows.push([null]);
  if (a.evidence.length) {
    rows.push([txt(ja ? "種類" : "Type", { bold: true }), txt("ID", { bold: true }), txt("URL", { bold: true })]);
    for (const e of a.evidence) rows.push([txt(EVIDENCE_LABEL[e.kind] ?? e.kind), txt(e.id), e.url ? txt(e.url) : null]);
  } else {
    rows.push([txt(ja ? "構造化された出典はありません。" : "No structured sources.")]);
  }
  rows.push([null]);
  rows.push([txt(ja
    ? "※ 数値・出典は Senpai の記録に基づきます。記録にない値は空欄です。"
    : "Note: figures and sources are from Senpai's records. Cells with no source are left blank.")]);
  return rows;
}

function safeName(s: string): string {
  return s.replace(/[\\/:*?"<>|]+/g, "_").replace(/\s+/g, "-").slice(0, 60);
}

export function exportFilename(a: Artifact, ext: ".xlsx" | ".docx" = ".xlsx"): string {
  const who = a.entity?.id || a.entity?.name || new Date(a.createdAt).toISOString().slice(0, 10);
  return safeName(`senpai-${a.kind}-${who}`) + ext;
}

export function exportMessageFilename(slug: string, ext: ".xlsx" | ".docx" = ".xlsx"): string {
  const who = slug || new Date().toISOString().slice(0, 10);
  return safeName(`senpai-${who}`) + ext;
}

function textContentSheet(text: string, lang: "ja" | "en", title?: string): SheetData {
  const ja = lang === "ja";
  const rows: SheetData = [];
  rows.push([txt(title ?? (ja ? "回答" : "Answer"), { bold: true })]);
  rows.push([txt(ja ? "生成日時" : "Generated", { bold: true }), txt(new Date().toISOString())]);
  rows.push([null]);
  for (const line of text.replace(/\r/g, "").split("\n")) {
    if (line.trim()) rows.push([txt(plain(line.trim()), { wrap: true })]);
  }
  return rows;
}

function triggerDownload(url: string, filename: string): void {
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

// Trigger a client-side download. No server round-trip: the artifact is already
// a grounded object in the browser, so this works with or without the bridge.
// `write-excel-file` is dynamically imported so it stays out of the SSR path.
export async function downloadArtifact(a: Artifact, lang: "ja" | "en"): Promise<void> {
  const writeXlsxFile = (await import("write-excel-file/browser")).default;
  // Browser build returns { toBlob, toFile }; toFile() triggers the download.
  await writeXlsxFile([
    {
      sheet: lang === "ja" ? "ブリーフ" : "Brief",
      columns: [{ width: 24 }, { width: 90 }],
      data: contentSheet(a, lang),
    },
    {
      sheet: lang === "ja" ? "出典" : "Sources",
      columns: [{ width: 14 }, { width: 18 }, { width: 60 }],
      data: sourcesSheet(a, lang),
    },
  ]).toFile(exportFilename(a, ".xlsx"));
}

export async function downloadArtifactDocx(a: Artifact, lang: "ja" | "en"): Promise<void> {
  const ja = lang === "ja";
  const kind = KIND_LABEL[a.kind];
  let text = `# ${(ja ? kind.ja : kind.en)}` + (a.entity?.name ? ` — ${a.entity.name}` : "") + "\n\n";
  if (a.entity?.name) {
    text += `- **${ja ? "対象" : "Subject"}:** ${a.entity.name} ${a.entity.type === "deal" ? `(${a.entity.id})` : ""}\n`;
  }
  if (a.band) text += `- **${ja ? "判定" : "Band"}:** ${a.band.toUpperCase()}\n`;
  text += `- **${ja ? "生成日時" : "Generated"}:** ${new Date(a.createdAt).toISOString()}\n`;
  text += `- **${ja ? "生成元" : "Produced by"}:** ${a.producedBy}\n\n`;

  for (const s of a.sections) {
    if (!s.body.length) continue;
    text += `## ${ja ? s.titleJa : s.titleEn}\n\n`;
    for (const line of s.body) {
      text += `${line}\n\n`;
    }
  }

  if (a.commentary) {
    text += `## ${ja ? "先輩の見立て" : "Senior's read"}\n\n${a.commentary}\n\n`;
  }

  text += `## ${ja ? "根拠・出典" : "Evidence / Provenance"}\n\n`;
  if (a.evidence.length) {
    for (const e of a.evidence) {
      text += `- **${EVIDENCE_LABEL[e.kind] ?? e.kind}** (${e.id}): ${e.url ?? ""}\n`;
    }
  } else {
    text += `${ja ? "構造化された出典はありません。" : "No structured sources."}\n`;
  }

  const { exportMessageAsDocx, documentUrl } = await import("@/lib/api");
  const doc = await exportMessageAsDocx(text, exportFilename(a, ".docx").replace(".docx", ""));
  triggerDownload(documentUrl(doc.download_url), doc.filename);
}

/** Client-side .xlsx export for any assistant reply (chat, crew, intel, etc.). */
export async function downloadMessageAsXlsx(
  text: string,
  lang: "ja" | "en",
  opts?: { slug?: string; title?: string },
): Promise<void> {
  if (!text.trim()) return;
  const writeXlsxFile = (await import("write-excel-file/browser")).default;
  const slug = opts?.slug ?? new Date().toISOString().slice(0, 10);
  await writeXlsxFile([
    {
      sheet: lang === "ja" ? "回答" : "Answer",
      columns: [{ width: 100 }],
      data: textContentSheet(text, lang, opts?.title),
    },
  ]).toFile(exportMessageFilename(slug, ".xlsx"));
}

/** Server-side .docx export for any assistant reply (verbatim serializer). */
export async function downloadMessageAsDocx(
  text: string,
  lang: "ja" | "en",
  opts?: { slug?: string },
): Promise<void> {
  if (!text.trim()) return;
  const { exportMessageAsDocx, documentUrl } = await import("@/lib/api");
  const slug = opts?.slug ?? new Date().toISOString().slice(0, 10);
  const doc = await exportMessageAsDocx(text, slug);
  triggerDownload(documentUrl(doc.download_url), doc.filename);
}
