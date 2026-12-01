# Research paper build pipeline

The paper is generated, not hand-edited. `content.js` holds every word, table
and reference; everything else turns that into a DOCX and a PDF, and refuses
to do so if the paper disagrees with the system it describes.

## First run

`build.js` needs the `docx` package. Once, in this directory:

```bash
npm install
```

That creates `node_modules/` here, which the repository's root `.gitignore`
already excludes.

## Build it

```bash
python make.py
```

That runs five gated steps, each of which stops the build on failure:

| Step | What it enforces |
|---|---|
| `check.py` | House style. No em-dashes or en-dashes in prose, abstract at most 250 words with no first person, citations or results, four to six keywords, every reference cited. |
| `verify.py` | Truth. Every figure in the paper is compared against the evaluation JSONs and the live database, and every internal cross-reference is resolved. |
| `renumber.py` | References renumbered into order of first appearance in *reading* order, splicing table text in at the point its table appears. |
| `build.js` | The DOCX, via the `docx` package. Tables are numbered automatically by document order. |
| `export.ps1` | The PDF, by driving Word over COM. |

## Two formats, one source

Both layouts read the same `content.js`, so they cannot disagree about a
figure:

| Build | Layout | Pages |
|---|---|---|
| `build.js` | A4, one column, 12pt, LNCS/ICTCS style | 17 |
| `build_ieee.js` | US Letter, two columns, 10pt, IEEE conference style | 11 |

`make.py` runs the one-column build. For the IEEE version, run the gates and
then the IEEE build:

```bash
python make.py --no-export
node build_ieee.js
powershell -File export.ps1 -Docx E-Panchayat-Paper-IEEE.docx -Pdf Paper-IEEE.pdf
```

Two-column layout needs the document split into sections: the title block
spans the page, prose runs in two columns, and anything too wide for a 3.5in
column breaks out into a full-width section and returns. Every table spans;
figures wider than 3.4in are scaled to fit a column, except the two
screenshots, which are too detailed to shrink and span instead.

Note that `build_ieee.js` writes `Abstract—` and `Index Terms—` with em-dashes.
That is the IEEE convention for those two labels, not prose, which is why
`check.py` does not object. Change them to colons in `build_ieee.js` if you
would rather have none in the document at all.

Useful flags:

```bash
python make.py --no-export          # stop before Word
python make.py --tests              # also collect the pytest suite and check the stated count
python make.py --pdf Paper-v13.pdf  # name the output
```

## Checking citations

`verify.py` cannot tell whether a reference establishes the sentence it sits
in. It does two things short of that. It warns when three or more references
are cited together in prose, which is the shape that let a general
technology-acceptance study stand as a study of rural e-government in India
through three rounds of review, and it prints each reference beside its
claim so a human pass takes minutes:

```bash
python verify.py --citations
```

Read each pair and ask whether the reference establishes *that sentence*, not
merely the topic. Three misalignments were found this way after a reviewer
caught the first one.

## Why the build is gated

Three rounds of review found errors that reading could not catch reliably:

- a measurement changed because the backend changed, and a table kept the old figure;
- a section was inserted and cross-references were not renumbered;
- the introduction stated a count that a later section enumerated differently;
- a figure caption described behaviour the code no longer had.

`verify.py` has one class of check for each. It currently runs 133 checks
(135 with `--tests`). If it fails, the number in the paper is wrong, or the
check is; fix whichever it is rather than skipping the step.

## Regenerating the measurements

`verify.py` compares the paper against `eval_*.json`. Those are produced by:

```bash
python eval_classifier.py     # complaint classification over the 71 labelled complaints
python eval_retrieval.py      # the three retrieval conditions over 26 judged questions
python eval_extra.py          # routing, per-role access control, latency, progress
```

`eval_retrieval.py` calls the embedding provider and needs a working API key.
The relevance judgements live in its `QUERIES` dict as literal data, fixed
before any run, and all three conditions are scored by the same `metrics()`
function against the same judgements. Do not derive judgements from results.

`bench_grievances.py` holds the 71 labelled complaints. They were written by
the authors, not collected from a counter, and the paper says so wherever a
figure derived from them appears.

## Figures

```bash
python make_diagrams.py   # Fig. 1 (architecture) and Fig. 3 (answering a query)
python make_fig3.py       # Fig. 2 (the life of a development work)
```

Figures 4 and 5 are screenshots of the running app and are checked in as JPGs.
If the assistant's behaviour changes, retake them: a caption that describes
behaviour the code no longer has is the hardest error to notice.

## Editing

Edit `content.js`. The body is a flat list of blocks:

```js
["p", "a paragraph"]
["h1", "IV.  IMPLEMENTATION"]
["h2", "B. Access Control and Scoping"]
["table", "TABLE4"]
["image", { file: "fig1_architecture.png", widthIn: 3.85, heightIn: 3.70, caption: "Fig. 1. ..." }]
```

House rules worth knowing before you type:

- No em-dashes or en-dashes anywhere in prose. `check.py` will reject them.
- `\n\n` inside a `"p"` string starts a new paragraph without a new block.
- Table numbers are assigned by document order, so inserting a table renumbers
  every later one. Prose references are plain text, so update them, and
  `verify.py` will tell you if you missed one.
- Every number that comes from the system belongs in `verify.py` as a check.
  If you add a figure to the paper and do not add a check, it will go stale.
