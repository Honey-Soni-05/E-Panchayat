# -*- coding: utf-8 -*-
"""Build the paper, refusing to build a paper that is wrong.

The order matters and each step gates the next:

  check.py    house style: no em-dashes, abstract length and form, keywords,
              every reference cited
  verify.py   truth: every figure in the paper is compared against the eval
              JSONs and the live database, and every internal reference is
              resolved
  renumber.py references into order of first appearance in reading order
  build.js    the DOCX
  export.ps1  the PDF, via Word

Nothing here is optional. Three rounds of review found drift that a human
reading could not catch reliably, so the build is gated rather than trusted.

    python make.py                 check, verify, renumber, build, export
    python make.py --no-export     stop before Word
    python make.py --tests         also collect the pytest suite in verify
    python make.py --pdf NAME.pdf  name the output
"""
from __future__ import annotations

import subprocess
import sys
import pathlib

HERE = pathlib.Path(__file__).parent
PY = sys.executable


def run(label: str, cmd: list[str], **kw) -> None:
    print("\n== %s ==" % label)
    out = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                         encoding="utf8", errors="replace", **kw)
    tail = (out.stdout or "").strip().splitlines()
    for line in tail[-12:]:
        print("   " + line)
    if out.returncode:
        err = (out.stderr or "").strip().splitlines()
        for line in err[-12:]:
            print("   " + line)
        sys.exit("\n%s FAILED. The paper was not rebuilt." % label)


def main() -> None:
    env_utf8 = {"PYTHONIOENCODING": "utf-8"}
    import os
    env = dict(os.environ, **env_utf8)

    pdf = "E-Panchayat-Research-Paper.pdf"
    if "--pdf" in sys.argv:
        pdf = sys.argv[sys.argv.index("--pdf") + 1]

    run("style (check.py)", [PY, "check.py"], env=env)
    verify = [PY, "verify.py"] + (["--tests"] if "--tests" in sys.argv else [])
    run("truth (verify.py)", verify, env=env)
    run("references (renumber.py)", [PY, "renumber.py"], env=env)
    run("document (build.js)", ["node", "build.js"])

    if "--no-export" in sys.argv:
        print("\nstopped before export, as asked")
        return
    run("pdf (export.ps1)",
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(HERE / "export.ps1"), "-Pdf", pdf])
    print("\nall gates passed")


if __name__ == "__main__":
    main()
