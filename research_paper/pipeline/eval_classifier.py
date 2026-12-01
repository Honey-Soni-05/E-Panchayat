# -*- coding: utf-8 -*-
"""Measures the rule-based grievance classifier against the labelled benchmark.

Reports category accuracy, per-class precision, recall and F1, macro-F1, the
confusion matrix, and separately the accuracy of the service/development
distinction and of quantity extraction. Nothing is estimated.
"""
import sys, json
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, r"D:/E-Panchayat/backend")
sys.path.insert(0, str(Path(__file__).parent))

import os
os.environ.setdefault("DATABASE_URL", "sqlite:///./_eval_tmp.db")
os.environ.setdefault("SECRET_KEY", "eval-only")
os.environ.setdefault("GEMINI_API_KEY", "")

from app.services.classifier import classify
from bench_grievances import CORPUS

CATS = ["Water", "Sanitation", "Roads", "Electricity", "Health", "Other"]

tp = Counter(); fp = Counter(); fn = Counter()
conf = defaultdict(Counter)
cat_ok = rt_ok = qty_ok = qty_cases = 0
errors = []

for title, desc, gold_cat, gold_rt, gold_qty in CORPUS:
    r = classify(title, desc)
    conf[gold_cat][r.category] += 1
    if r.category == gold_cat:
        cat_ok += 1; tp[gold_cat] += 1
    else:
        fp[r.category] += 1; fn[gold_cat] += 1
        errors.append((title[:58], gold_cat, r.category))
    if r.request_type == gold_rt:
        rt_ok += 1
    else:
        errors.append((title[:58], f"rt:{gold_rt}", f"rt:{r.request_type}"))
    if gold_qty is not None:
        qty_cases += 1
        if r.requested_quantity == gold_qty:
            qty_ok += 1
        else:
            errors.append((title[:58], f"qty:{gold_qty}", f"qty:{r.requested_quantity}"))

n = len(CORPUS)
print(f"corpus size: {n}")
print(f"category accuracy      : {cat_ok}/{n} = {cat_ok/n:.3f}")
print(f"request-type accuracy  : {rt_ok}/{n} = {rt_ok/n:.3f}")
print(f"quantity accuracy      : {qty_ok}/{qty_cases} = {qty_ok/qty_cases:.3f}")
print()

print(f"{'class':<13}{'support':>8}{'prec':>8}{'rec':>8}{'F1':>8}")
f1s = []
for c in CATS:
    support = sum(conf[c].values())
    p = tp[c] / (tp[c] + fp[c]) if (tp[c] + fp[c]) else 0.0
    r_ = tp[c] / (tp[c] + fn[c]) if (tp[c] + fn[c]) else 0.0
    f1 = 2 * p * r_ / (p + r_) if (p + r_) else 0.0
    if support:
        f1s.append(f1)
    print(f"{c:<13}{support:>8}{p:>8.3f}{r_:>8.3f}{f1:>8.3f}")
macro = sum(f1s) / len(f1s)
print(f"\nmacro-F1 (classes present): {macro:.3f}")

print("\nconfusion matrix (rows = gold, cols = predicted)")
present = [c for c in CATS if sum(conf[c].values())]
print(f"{'':<13}" + "".join(f"{c[:5]:>7}" for c in present))
for g in present:
    print(f"{g:<13}" + "".join(f"{conf[g][p]:>7}" for p in present))

print("\nmisclassifications:")
for t, gold, got in errors:
    print(f"  {t:<60} gold={gold:<16} got={got}")

Path(Path(__file__).parent / "eval_classifier.json").write_text(json.dumps({
    "corpus": n,
    "category_accuracy": round(cat_ok / n, 4),
    "request_type_accuracy": round(rt_ok / n, 4),
    "quantity_accuracy": round(qty_ok / qty_cases, 4),
    "quantity_cases": qty_cases,
    "macro_f1": round(macro, 4),
    "per_class": {c: {
        "support": sum(conf[c].values()),
        "precision": round(tp[c] / (tp[c] + fp[c]), 4) if (tp[c] + fp[c]) else 0.0,
        "recall": round(tp[c] / (tp[c] + fn[c]), 4) if (tp[c] + fn[c]) else 0.0,
    } for c in CATS},
    "confusion": {g: dict(conf[g]) for g in present},
    "errors": errors,
}, indent=1), encoding="utf8")
print("\nwritten eval_classifier.json")
