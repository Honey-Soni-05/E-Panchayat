// ICTCS submission build: A4, single column, 12pt body, decimal headings,
// LNCS-style references, embedded figures, formal-model and algorithm blocks.

const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, AlignmentType, HeadingLevel,
  Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  PageNumber, Footer, ImageRun,
} = require("docx");

const C = require("./content.js");
const DIR = __dirname;

const PAGE_W = 11906, PAGE_H = 16838, MARGIN = 1320;
const TEXT_W = PAGE_W - 2 * MARGIN;

const FONT = "Times New Roman";
const MONO = "Consolas";
const BODY = 24, TBL = 19, CAP = 20, MONOSZ = 19;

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

const body = (text) =>
  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 72, line: 242 },
    children: [new TextRun({ text, font: FONT, size: BODY })],
  });

const h1 = (text) =>
  new Paragraph({
    alignment: AlignmentType.LEFT,
    spacing: { before: 170, after: 80 },
    keepNext: true,
    heading: HeadingLevel.HEADING_1,
    children: [new TextRun({ text, font: FONT, size: 27, bold: true })],
  });

const h2 = (text) =>
  new Paragraph({
    alignment: AlignmentType.LEFT,
    spacing: { before: 135, after: 62 },
    keepNext: true,
    heading: HeadingLevel.HEADING_2,
    children: [new TextRun({ text, font: FONT, size: 24, bold: true })],
  });

const runIn = (text) =>
  new Paragraph({
    alignment: AlignmentType.LEFT,
    spacing: { before: 120, after: 60 },
    keepNext: true,
    children: [new TextRun({ text, font: FONT, size: BODY, bold: true, italics: true })],
  });

const monoBlock = (text) => {
  const lines = text.split("\n");
  return lines.map((line, i) =>
    new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { after: i === lines.length - 1 ? 110 : 18, line: 240 },
      indent: { left: 460 },
      children: [new TextRun({ text: line, font: MONO, size: MONOSZ })],
    })
  );
};

const algoBlock = (spec) => {
  const cellPara = (text, opts = {}) =>
    new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { after: opts.after ?? 30, line: 232 },
      children: [new TextRun({
        text, font: opts.mono ? MONO : FONT,
        size: opts.mono ? MONOSZ : TBL, bold: !!opts.bold,
      })],
    });
  const edge = { style: BorderStyle.SINGLE, size: 6, color: "999999" };
  return [
    new Table({
      width: { size: TEXT_W, type: WidthType.DXA },
      columnWidths: [TEXT_W],
      rows: [new TableRow({
        children: [new TableCell({
          width: { size: TEXT_W, type: WidthType.DXA },
          shading: { type: ShadingType.CLEAR, fill: "F4F4F4", color: "auto" },
          margins: { top: 140, bottom: 140, left: 180, right: 180 },
          borders: { top: edge, bottom: edge, left: edge, right: edge },
          children: [
            cellPara(spec.title, { bold: true, after: 90 }),
            ...spec.lines.map((l) => cellPara(l, { mono: true })),
          ],
        })],
      })],
    }),
    new Paragraph({ spacing: { after: 110 }, children: [new TextRun({ text: "", size: 6 })] }),
  ];
};

const imageBlock = (spec) => [
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 110, after: 62 },
    children: [new ImageRun({
      data: fs.readFileSync(path.join(DIR, spec.file)),
      type: spec.file.toLowerCase().endsWith(".jpg") ? "jpg" : "png",
      transformation: {
        width: Math.round(spec.widthIn * 96),
        height: Math.round(spec.heightIn * 96),
      },
    })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 110 },
    children: [new TextRun({ text: spec.caption, font: FONT, size: CAP, italics: true })],
  }),
];

const NO_BORDER = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const LINE = (sz) => ({ style: BorderStyle.SINGLE, size: sz, color: "000000" });

function cell(text, { width, header = false, last = false }) {
  return new TableCell({
    width: { size: width, type: WidthType.DXA },
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    shading: header ? { type: ShadingType.CLEAR, fill: "EDEDED", color: "auto" } : undefined,
    borders: {
      top: header ? LINE(8) : NO_BORDER,
      bottom: header ? LINE(4) : last ? LINE(8) : NO_BORDER,
      left: NO_BORDER, right: NO_BORDER,
    },
    children: [new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { after: 0, line: 232 },
      children: [new TextRun({ text, font: FONT, size: TBL, bold: header })],
    })],
  });
}

let tableNo = 0;
function makeTable(spec, key) {
  tableNo += 1;
  const w = WEIGHTS[key];
  const n = spec.head.length;
  const sum = w.reduce((a, b) => a + b, 0);
  const widths = w.map((x) => Math.floor((TEXT_W * x) / sum));
  widths[n - 1] = TEXT_W - widths.slice(0, n - 1).reduce((a, b) => a + b, 0);

  return [
    new Paragraph({
      alignment: AlignmentType.LEFT,
      spacing: { before: 220, after: 90 },
      keepNext: true,
      children: [
        new TextRun({ text: `Table ${tableNo}. `, font: FONT, size: CAP, bold: true }),
        new TextRun({ text: spec.caption, font: FONT, size: CAP }),
      ],
    }),
    new Table({
      columnWidths: widths,
      width: { size: TEXT_W, type: WidthType.DXA },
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
    new Paragraph({ spacing: { after: 110 }, children: [new TextRun({ text: "", size: 6 })] }),
  ];
}

function render(blocks) {
  const out = [];
  for (const b of blocks) {
    if (b[0] === "p") out.push(body(b[1]));
    else if (b[0] === "h1") out.push(h1(b[1]));
    else if (b[0] === "h2") out.push(h2(b[1]));
    else if (b[0] === "table") out.push(...makeTable(C[b[1]], b[1]));
    else if (b[0] === "mono") out.push(...monoBlock(b[1]));
    else if (b[0] === "algo") out.push(...algoBlock(b[1]));
    else if (b[0] === "image") out.push(...imageBlock(b[1]));
    else throw new Error("unknown block: " + b[0]);
  }
  return out;
}

const centered = (text, size, opts = {}) =>
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: opts.after ?? 120 },
    children: [new TextRun({ text, font: FONT, size, bold: opts.bold, italics: opts.italics })],
  });

const children = [
  centered(C.TITLE, 30, { bold: true, after: 250 }),
  centered(C.AUTHORS, 25, { after: 95 }),
  centered(C.AFFIL, 23, { italics: true, after: 75 }),
  centered(C.CORRESPONDING, 21, { after: 320 }),

  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 150, line: 258 },
    indent: { left: 560, right: 560 },
    children: [
      new TextRun({ text: "Abstract: ", font: FONT, size: 21, bold: true }),
      new TextRun({ text: C.ABSTRACT, font: FONT, size: 21 }),
    ],
  }),
  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 240, line: 258 },
    indent: { left: 560, right: 560 },
    children: [
      new TextRun({ text: "Index Terms: ", font: FONT, size: 21, bold: true, italics: true }),
      new TextRun({ text: C.KEYWORDS, font: FONT, size: 21 }),
    ],
  }),

  ...render(C.BODY),

  h1("ACKNOWLEDGEMENT"),
  ...C.ACK.map(body),

  h1("REFERENCES"),
  ...C.REFERENCES.map((r, i) =>
    new Paragraph({
      alignment: AlignmentType.JUSTIFIED,
      spacing: { after: 20, line: 202 },
      indent: { left: 430, hanging: 430 },
      children: [new TextRun({ text: `[${i + 1}]	${r}`, font: FONT, size: 19 })],
    })
  ),
];

const doc = new Document({
  creator: "MIT ADT University, Pune",
  title: C.TITLE,
  description: "ICTCS submission",
  styles: {
    default: {
      document: { run: { font: FONT, size: BODY } },
      heading1: { run: { font: FONT, size: 27, bold: true, color: "000000" } },
      heading2: { run: { font: FONT, size: 24, bold: true, color: "000000" } },
    },
  },
  sections: [{
    properties: {
      page: {
        size: { width: PAGE_W, height: PAGE_H },
        margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN },
      },
    },
    footers: {
      default: new Footer({
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 20 })],
        })],
      }),
    },
    children,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = process.argv[2] || path.join(DIR, "E-Panchayat-Paper.docx");
  fs.writeFileSync(out, buf);
  console.log("written:", out, buf.length, "bytes;", tableNo, "tables");
});
