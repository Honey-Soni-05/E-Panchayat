// IEEE conference build: US Letter, two columns, 10pt body, centred Roman
// headings, 8pt references. Same content.js as the single-column build, so
// the two can never disagree about a figure.
//
// Two-column layout needs the document split into sections. The title block
// spans the page, the prose runs in two columns, and anything too wide for a
// 3.5in column (every table, and the two screenshots) breaks out into its own
// full-width section and then returns to two columns. Each of those sections
// is CONTINUOUS so none of it starts a new page.

const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, AlignmentType, HeadingLevel,
  Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  PageNumber, Footer, ImageRun, SectionType,
} = require("docx");

const C = require("./content.js");
const DIR = __dirname;

// US Letter, IEEE conference margins.
const PAGE_W = 12240, PAGE_H = 15840;
const M_TOP = 1080, M_BOT = 1440, M_SIDE = 900;
const FULL_W = PAGE_W - 2 * M_SIDE;        // 10440 twips = 7.25in
const GUTTER = 360;                        // 0.25in
const COL_W = (FULL_W - GUTTER) / 2;       // 5040 twips = 3.5in

const FONT = "Times New Roman";
const MONO = "Consolas";
const BODY = 20;      // 10pt
const TBL = 16;       // 8pt
const CAP = 16;       // 8pt
const MONOSZ = 16;
const REFSZ = 16;

const WEIGHTS = {
  TABLE1: [1.55, 0.42, 1.75, 1.75, 1.75],
  TABLE2: [2.6, 0.8, 2.2],
  TABLEELIG: [1.25, 0.5, 0.5, 2.6],
  TABLE3: [1.9, 0.75, 0.9, 0.75, 0.75],
  TABLE4: [1.95, 0.85, 0.85, 0.8, 0.95, 0.8, 0.85],
  TABLE5: [2.0, 0.7, 1.2, 1.0, 1.0],
  TABLE6: [2.2, 3.2],
  TABLE7: [2.4, 0.85, 0.9, 0.85],
};

// Figures wider than a column are scaled to fit it; the two screenshots are
// too detailed to shrink, so they span instead.
const MAX_IN_COLUMN_IN = 3.4;
const SPAN = new Set(["shot_traceability.jpg", "shot_privacy.jpg"]);

const body = (text) =>
  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 0, line: 228 },
    indent: { firstLine: 200 },
    children: [new TextRun({ text, font: FONT, size: BODY })],
  });

const h1 = (text) =>
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 200, after: 90 },
    keepNext: true,
    heading: HeadingLevel.HEADING_1,
    children: [new TextRun({ text, font: FONT, size: BODY, allCaps: true })],
  });

const h2 = (text) =>
  new Paragraph({
    alignment: AlignmentType.LEFT,
    spacing: { before: 140, after: 60 },
    keepNext: true,
    heading: HeadingLevel.HEADING_2,
    children: [new TextRun({ text, font: FONT, size: BODY, italics: true })],
  });

const monoBlock = (text) =>
  text.split("\n").map((line, i, all) =>
    new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { after: i === all.length - 1 ? 90 : 14, line: 228 },
      indent: { left: 200 },
      children: [new TextRun({ text: line, font: MONO, size: MONOSZ })],
    })
  );

const algoBlock = (spec, width) => {
  const cellPara = (text, opts = {}) =>
    new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { after: opts.after ?? 20, line: 220 },
      children: [new TextRun({
        text, font: opts.mono ? MONO : FONT,
        size: opts.mono ? MONOSZ : TBL, bold: !!opts.bold,
      })],
    });
  const edge = { style: BorderStyle.SINGLE, size: 6, color: "999999" };
  return [
    new Table({
      width: { size: width, type: WidthType.DXA },
      columnWidths: [width],
      rows: [new TableRow({
        children: [new TableCell({
          width: { size: width, type: WidthType.DXA },
          shading: { type: ShadingType.CLEAR, fill: "F4F4F4", color: "auto" },
          margins: { top: 110, bottom: 110, left: 140, right: 140 },
          borders: { top: edge, bottom: edge, left: edge, right: edge },
          children: [
            cellPara(spec.title, { bold: true, after: 70 }),
            ...spec.lines.map((l) => cellPara(l, { mono: true })),
          ],
        })],
      })],
    }),
    new Paragraph({ spacing: { after: 90 }, children: [new TextRun({ text: "", size: 6 })] }),
  ];
};

let figNo = 0;
const imageBlock = (spec) => {
  figNo += 1;
  let w = spec.widthIn, h = spec.heightIn;
  if (!SPAN.has(spec.file) && w > MAX_IN_COLUMN_IN) {
    h = (h * MAX_IN_COLUMN_IN) / w;
    w = MAX_IN_COLUMN_IN;
  }
  return [
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 100, after: 50 },
      children: [new ImageRun({
        data: fs.readFileSync(path.join(DIR, spec.file)),
        type: spec.file.toLowerCase().endsWith(".jpg") ? "jpg" : "png",
        transformation: { width: Math.round(w * 96), height: Math.round(h * 96) },
      })],
    }),
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { after: 110 },
      children: [new TextRun({ text: spec.caption, font: FONT, size: CAP, italics: true })],
    }),
  ];
};

const NO_BORDER = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const LINE = (sz) => ({ style: BorderStyle.SINGLE, size: sz, color: "000000" });

function cell(text, { width, header = false, last = false }) {
  return new TableCell({
    width: { size: width, type: WidthType.DXA },
    margins: { top: 40, bottom: 40, left: 80, right: 80 },
    shading: header ? { type: ShadingType.CLEAR, fill: "EDEDED", color: "auto" } : undefined,
    borders: {
      top: header ? LINE(8) : NO_BORDER,
      bottom: header ? LINE(4) : last ? LINE(8) : NO_BORDER,
      left: NO_BORDER, right: NO_BORDER,
    },
    children: [new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { after: 0, line: 220 },
      children: [new TextRun({ text, font: FONT, size: TBL, bold: header })],
    })],
  });
}

let tableNo = 0;
function makeTable(spec, key, width) {
  tableNo += 1;
  const w = WEIGHTS[key];
  const n = spec.head.length;
  const sum = w.reduce((a, b) => a + b, 0);
  const widths = w.map((x) => Math.floor((width * x) / sum));
  widths[n - 1] = width - widths.slice(0, n - 1).reduce((a, b) => a + b, 0);

  return [
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 170, after: 70 },
      keepNext: true,
      children: [
        new TextRun({ text: `TABLE ${tableNo}. `, font: FONT, size: CAP, allCaps: true }),
        new TextRun({ text: spec.caption, font: FONT, size: CAP }),
      ],
    }),
    new Table({
      columnWidths: widths,
      width: { size: width, type: WidthType.DXA },
      rows: [
        new TableRow({
          tableHeader: true,
          children: spec.head.map((h, i) => cell(h, { width: widths[i], header: true })),
        }),
        ...spec.rows.map((r, ri) => new TableRow({
          children: r.map((c, i) =>
            cell(c, { width: widths[i], last: ri === spec.rows.length - 1 })),
        })),
      ],
    }),
    new Paragraph({ spacing: { after: 90 }, children: [new TextRun({ text: "", size: 6 })] }),
  ];
}

// ── Split the body into runs of two-column prose and full-width floats ──────

function chunk(blocks) {
  const chunks = [];
  let flow = [];
  const flush = () => { if (flow.length) { chunks.push({ cols: 2, children: flow }); flow = []; } };

  for (const b of blocks) {
    if (b[0] === "table") {
      flush();
      chunks.push({ cols: 1, children: makeTable(C[b[1]], b[1], FULL_W) });
    } else if (b[0] === "image" && SPAN.has(b[1].file)) {
      flush();
      chunks.push({ cols: 1, children: imageBlock(b[1]) });
    } else if (b[0] === "image") {
      flow.push(...imageBlock(b[1]));
    } else if (b[0] === "p") flow.push(body(b[1]));
    else if (b[0] === "h1") flow.push(h1(b[1]));
    else if (b[0] === "h2") flow.push(h2(b[1]));
    else if (b[0] === "mono") flow.push(...monoBlock(b[1]));
    else if (b[0] === "algo") flow.push(...algoBlock(b[1], COL_W));
    else throw new Error("unknown block: " + b[0]);
  }
  flush();
  return chunks;
}

const centered = (text, size, opts = {}) =>
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: opts.after ?? 100 },
    children: [new TextRun({ text, font: FONT, size, bold: opts.bold, italics: opts.italics })],
  });

const titleBlock = [
  centered(C.TITLE, 44, { bold: true, after: 220 }),
  centered(C.AUTHORS, 22, { after: 80 }),
  centered(C.AFFIL, 20, { italics: true, after: 60 }),
  centered(C.CORRESPONDING, 18, { after: 180 }),
];

const abstractBlock = [
  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 110, line: 220 },
    children: [
      new TextRun({ text: "Abstract—", font: FONT, size: 18, bold: true }),
      new TextRun({ text: C.ABSTRACT, font: FONT, size: 18, bold: true }),
    ],
  }),
  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 180, line: 220 },
    children: [
      new TextRun({ text: "Index Terms—", font: FONT, size: 18, bold: true, italics: true }),
      new TextRun({ text: C.KEYWORDS, font: FONT, size: 18, italics: true }),
    ],
  }),
];

const tailBlock = [
  h1("ACKNOWLEDGEMENT"),
  ...C.ACK.map(body),
  h1("REFERENCES"),
  ...C.REFERENCES.map((r, i) =>
    new Paragraph({
      alignment: AlignmentType.JUSTIFIED,
      spacing: { after: 10, line: 196 },
      indent: { left: 360, hanging: 360 },
      children: [new TextRun({ text: `[${i + 1}]\t${r}`, font: FONT, size: REFSZ })],
    })
  ),
];

const pageProps = {
  size: { width: PAGE_W, height: PAGE_H },
  margin: { top: M_TOP, bottom: M_BOT, left: M_SIDE, right: M_SIDE },
};

const footer = {
  default: new Footer({
    children: [new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18 })],
    })],
  }),
};

const chunks = chunk(C.BODY);
const sections = [
  // Title block spans the page.
  { properties: { page: pageProps }, footers: footer, children: titleBlock },
  // Abstract and keywords open the two-column flow.
  {
    properties: { type: SectionType.CONTINUOUS, page: pageProps,
                  column: { count: 2, space: GUTTER, equalWidth: true } },
    footers: footer,
    children: abstractBlock,
  },
  ...chunks.map((c) => ({
    properties: {
      type: SectionType.CONTINUOUS,
      page: pageProps,
      column: c.cols === 2
        ? { count: 2, space: GUTTER, equalWidth: true }
        : { count: 1, space: GUTTER },
    },
    footers: footer,
    children: c.children,
  })),
  {
    properties: { type: SectionType.CONTINUOUS, page: pageProps,
                  column: { count: 2, space: GUTTER, equalWidth: true } },
    footers: footer,
    children: tailBlock,
  },
];

const doc = new Document({
  creator: "MIT ADT University, Pune",
  title: C.TITLE,
  description: "IEEE conference format",
  styles: {
    default: {
      document: { run: { font: FONT, size: BODY } },
      heading1: { run: { font: FONT, size: BODY, bold: false, color: "000000" } },
      heading2: { run: { font: FONT, size: BODY, italics: true, color: "000000" } },
    },
  },
  sections,
});

Packer.toBuffer(doc).then((buf) => {
  const out = process.argv[2] || path.join(DIR, "E-Panchayat-Paper-IEEE.docx");
  fs.writeFileSync(out, buf);
  console.log("written:", out, buf.length, "bytes;", tableNo, "tables,", figNo,
              "figures,", sections.length, "sections");
});
