# -*- coding: utf-8 -*-
"""Baseline: classify the same 71 labelled complaints with the language model,
given no Panchayat context, and compare against the rule-based classifier.

This answers whether the transparent rule set is paying a real accuracy price,
and in particular whether the model recovers the inflected Marathi the keyword
lists miss. Results are cached so a rerun does not spend quota again.
"""
import os, sys, re, json, asyncio
from pathlib import Path
from collections import Counter

sys.path.insert(0, r"D:/E-Panchayat/backend")
sys.path.insert(0, str(Path(__file__).parent))
env = Path(r"D:/E-Panchayat/backend/.env").read_text(encoding="utf8")
def _env(k, d=""):
    m = re.search(rf"^{k}=(.*)$", env, re.M); return m.group(1).strip() if m else d

os.environ.update(DATABASE_URL="sqlite:///./_llm_tmp.db", SECRET_KEY="eval-only",
                  GEMINI_API_KEY=_env("GEMINI_API_KEY"),
                  GEMINI_MODEL=_env("GEMINI_MODEL", "gemini-3.7-flash"))

from app.services.llm import generate_json, LLMUnavailable
from bench_grievances import CORPUS

# Free-tier generation quota makes all 71 impractical, and the corpus is ordered
# by category, so a prefix would not be representative. Take a stratified sample
# instead: every category, both request types, and the hard cases retained.
def _sample(corpus, per_cat=4):
    from collections import defaultdict
    buckets = defaultdict(list)
    for item in corpus:
        buckets[(item[2], item[3])].append(item)
    out = []
    for key in sorted(buckets):
        out.extend(buckets[key][:per_cat])
    # always include the inflected-Marathi and keyword-trap cases
    import re as _re
    for item in corpus:
        if item not in out and (_re.search(r"[ऀ-ॿ]", item[0]) or
                                "holds water" in item[0] or "Fallen pole" in item[0]):
            out.append(item)
    return out

CORPUS = _sample(CORPUS)
print(f"stratified sample: {len(CORPUS)} complaints")

CATS = ["Water", "Sanitation", "Roads", "Electricity", "Health", "Other"]
CACHE = Path(__file__).parent / "llm_baseline_cache.json"
cache = json.loads(CACHE.read_text(encoding="utf8")) if CACHE.exists() else {}

SYSTEM = (
    "You classify complaints received at a Gram Panchayat office in Maharashtra. "
    "Complaints may be in English or Marathi. Reply only with the JSON requested."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": CATS},
        "request_type": {"type": "string", "enum": ["service", "development"]},
        "requested_quantity": {"type": "integer"},
    },
    "required": ["category", "request_type"],
}


async def classify_one(title, desc):
    key = f"{title}||{desc}"
    if key in cache:
        return cache[key]
    prompt = (
        f"Complaint title: {title}\nComplaint text: {desc}\n\n"
        "Give the category, whether it is a 'service' request (something that exists "
        "has stopped working and a repair closes it) or a 'development' request (something "
        "that does not exist yet and must be built), and any quantity of items requested."
    )
    for attempt in range(6):
        try:
            out = await generate_json(prompt, SCHEMA, SYSTEM)
            cache[key] = out
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf8")
            await asyncio.sleep(1.2)
            return out
        except LLMUnavailable as e:
            if "429" not in str(e):
                print("   error:", str(e)[:120]); return None
            wait = min(15 * (attempt + 1), 60)
            print(f"   quota, waiting {wait}s")
            await asyncio.sleep(wait)
    return None


async def main():
    tp, fp, fn = Counter(), Counter(), Counter()
    conf = Counter()
    cat_ok = rt_ok = qty_ok = qty_cases = done = 0
    marathi_total = marathi_ok = 0

    for i, (title, desc, gold_cat, gold_rt, gold_qty) in enumerate(CORPUS, 1):
        r = await classify_one(title, desc)
        if r is None:
            continue
        done += 1
        pred = r.get("category", "Other")
        conf[(gold_cat, pred)] += 1
        if pred == gold_cat:
            cat_ok += 1; tp[gold_cat] += 1
        else:
            fp[pred] += 1; fn[gold_cat] += 1
        if r.get("request_type") == gold_rt:
            rt_ok += 1
        if gold_qty is not None:
            qty_cases += 1
            if r.get("requested_quantity") == gold_qty:
                qty_ok += 1
        if re.search(r"[\u0900-\u097F]", title + desc):
            marathi_total += 1
            if pred == gold_cat:
                marathi_ok += 1
        if i % 10 == 0:
            print(f"  {i}/{len(CORPUS)} ...")

    f1s = []
    per_class = {}
    for c in CATS:
        support = sum(v for (g, _), v in conf.items() if g == c)
        p = tp[c] / (tp[c] + fp[c]) if (tp[c] + fp[c]) else 0.0
        rc = tp[c] / (tp[c] + fn[c]) if (tp[c] + fn[c]) else 0.0
        f1 = 2 * p * rc / (p + rc) if (p + rc) else 0.0
        if support:
            f1s.append(f1)
        per_class[c] = {"support": support, "precision": round(p, 3),
                        "recall": round(rc, 3), "f1": round(f1, 3)}

    out = {
        "classified": done,
        "category_accuracy": round(cat_ok / done, 4) if done else 0,
        "request_type_accuracy": round(rt_ok / done, 4) if done else 0,
        "quantity_accuracy": round(qty_ok / qty_cases, 4) if qty_cases else 0,
        "quantity_cases": qty_cases,
        "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else 0,
        "marathi": {"n": marathi_total, "correct": marathi_ok},
        "per_class": per_class,
    }
    print("\nLLM baseline (no Panchayat context):")
    print(json.dumps(out, indent=1))
    Path(Path(__file__).parent / "eval_llm_baseline.json").write_text(
        json.dumps(out, indent=1), encoding="utf8")
    print("written eval_llm_baseline.json")


asyncio.run(main())
