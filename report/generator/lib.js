// Helpers for building the report with docx-js.
const fs = require("fs");
const path = require("path");
const d = require("docx");

const UML = path.join(__dirname, "..", "..", "docs", "uml", "png");
const FONT = "Arial";
const MONO = "Courier New";
const CONTENT_W = 9071; // A4 with 2.5 cm margins, in DXA
const PX_PER_DXA = 96 / 1440;
const BORDER = { style: d.BorderStyle.SINGLE, size: 4, color: "A6A6A6" };
const BORDERS = { top: BORDER, bottom: BORDER, left: BORDER, right: BORDER };
const NONE = { style: d.BorderStyle.NONE, size: 0, color: "FFFFFF" };
const NO_BORDERS = { top: NONE, bottom: NONE, left: NONE, right: NONE };

let figureNo = 0;
let tableNo = 0;

/** Inline markup: **bold**, `code`, _italic_. */
function runs(text, base = {}) {
  const out = [];
  for (const part of text.split(/(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/)) {
    if (!part) continue;
    if (part.startsWith("**")) out.push(new d.TextRun({ ...base, text: part.slice(2, -2), bold: true }));
    else if (part.startsWith("`"))
      out.push(new d.TextRun({ ...base, text: part.slice(1, -1), font: MONO, size: (base.size || 22) - 2 }));
    else if (part.startsWith("_") && part.length > 2)
      out.push(new d.TextRun({ ...base, text: part.slice(1, -1), italics: true }));
    else out.push(new d.TextRun({ ...base, text: part }));
  }
  return out;
}

const p = (text, opts = {}) =>
  new d.Paragraph({
    children: runs(text, opts.run || {}),
    alignment: opts.align || d.AlignmentType.JUSTIFIED,
    spacing: { after: 120, line: 276, ...(opts.spacing || {}) },
    ...(opts.keepNext ? { keepNext: true } : {}),
  });

const h1 = (text, pageBreak = true) =>
  new d.Paragraph({ heading: d.HeadingLevel.HEADING_1, children: [new d.TextRun(text)], pageBreakBefore: pageBreak });
const h2 = (text) => new d.Paragraph({ heading: d.HeadingLevel.HEADING_2, children: [new d.TextRun(text)] });
const h3 = (text) => new d.Paragraph({ heading: d.HeadingLevel.HEADING_3, children: [new d.TextRun(text)] });

const bullets = (items, level = 0) =>
  items.map(
    (t) =>
      new d.Paragraph({
        children: runs(t),
        numbering: { reference: "bullets", level },
        alignment: d.AlignmentType.LEFT,
        spacing: { after: 60, line: 264 },
      }),
  );

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}

/** Image scaled to fit maxW x maxH (in px at 96 dpi). */
function imageRun(name, maxW, maxH) {
  const file = path.join(UML, `${name}.png`);
  const { w, h } = pngSize(file);
  const scale = Math.min(maxW / w, maxH / h);
  return new d.ImageRun({
    type: "png",
    data: fs.readFileSync(file),
    transformation: { width: Math.round(w * scale), height: Math.round(h * scale) },
    altText: { title: name, description: name, name },
  });
}

function caption(text, kind = "Şekil") {
  const n = kind === "Şekil" ? ++figureNo : ++tableNo;
  return new d.Paragraph({
    alignment: d.AlignmentType.CENTER,
    spacing: { before: kind === "Şekil" ? 60 : 160, after: kind === "Şekil" ? 200 : 80 },
    keepNext: kind !== "Şekil",
    children: [
      new d.TextRun({ text: `${kind} ${n}. `, bold: true, size: 18 }),
      ...runs(text, { size: 18, italics: true }),
    ],
  });
}

/** Figure: image + caption. widthCm limits the width; maxHcm the height. */
function figure(name, text, widthCm = 16, maxHcm = 21) {
  const pxPerCm = 96 / 2.54;
  return [
    new d.Paragraph({
      alignment: d.AlignmentType.CENTER,
      keepNext: true,
      spacing: { before: 120, after: 0 },
      children: [imageRun(name, widthCm * pxPerCm, maxHcm * pxPerCm)],
    }),
    caption(text),
  ];
}

/** Two images side by side in a borderless table, one caption. */
function figurePair(a, b, text, maxHcm = 13) {
  const pxPerCm = 96 / 2.54;
  const half = Math.floor(CONTENT_W / 2);
  const cell = (name) =>
    new d.TableCell({
      borders: NO_BORDERS,
      width: { size: half, type: d.WidthType.DXA },
      verticalAlign: d.VerticalAlign.CENTER,
      children: [
        new d.Paragraph({
          alignment: d.AlignmentType.CENTER,
          children: [imageRun(name, 7.8 * pxPerCm, maxHcm * pxPerCm)],
        }),
      ],
    });
  return [
    new d.Table({
      width: { size: half * 2, type: d.WidthType.DXA },
      columnWidths: [half, half],
      borders: { ...NO_BORDERS, insideHorizontal: NONE, insideVertical: NONE },
      rows: [new d.TableRow({ cantSplit: true, children: [cell(a), cell(b)] })],
    }),
    caption(text),
  ];
}

/** Data table. widths are relative weights; header row is repeated. */
function table(title, headers, rows, weights) {
  const total = weights.reduce((a, b) => a + b, 0);
  const widths = weights.map((w) => Math.floor((w / total) * CONTENT_W));
  widths[widths.length - 1] += CONTENT_W - widths.reduce((a, b) => a + b, 0);
  const mkCell = (text, i, header) =>
    new d.TableCell({
      borders: BORDERS,
      width: { size: widths[i], type: d.WidthType.DXA },
      shading: header ? { fill: "DCE6F2", type: d.ShadingType.CLEAR, color: "auto" } : undefined,
      margins: { top: 50, bottom: 50, left: 90, right: 90 },
      children: String(text)
        .split("\n")
        .map(
          (line) =>
            new d.Paragraph({
              spacing: { after: 0, line: 240 },
              children: runs(line, { size: 18, bold: header || undefined }),
            }),
        ),
    });
  const out = [];
  if (title) out.push(caption(title, "Tablo"));
  out.push(
    new d.Table({
      width: { size: CONTENT_W, type: d.WidthType.DXA },
      columnWidths: widths,
      rows: [
        new d.TableRow({ tableHeader: true, cantSplit: true, children: headers.map((h, i) => mkCell(h, i, true)) }),
        ...rows.map((r) => new d.TableRow({ cantSplit: true, children: r.map((c, i) => mkCell(c, i, false)) })),
      ],
    }),
  );
  out.push(new d.Paragraph({ spacing: { after: 120 }, children: [] }));
  return out;
}

module.exports = { d, FONT, MONO, p, h1, h2, h3, bullets, figure, figurePair, table, runs, CONTENT_W };
