# -*- coding: utf-8 -*-
"""Retrieval evaluation over the seeded corpus.

Three conditions are compared on the same judged query set and the same scoped
candidate pool:

  lexical   a TF-IDF cosine ranker over chunk text, standing for keyword search
  semantic  embedding similarity with the production threshold
  semantic+graph  the above, then expansion across links recorded at index time

Reported: Precision@3, Precision@5, Recall@5 and mean reciprocal rank. The same
queries are then re-run as an officer of a neighbouring village to measure the
unauthorised retrieval rate.

Relevance judgements were written by the authors against the chunk inventory.
That provenance is stated in the paper: they are not independent annotations.
"""
import os, sys, json, math, asyncio, tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, r"D:/E-Panchayat/backend")
DB = Path(tempfile.gettempdir()) / "epan_eval.db"

import re
env = Path(r"D:/E-Panchayat/backend/.env").read_text(encoding="utf8")
def _env(k, d=""):
    m = re.search(rf"^{k}=(.*)$", env, re.M)
    return m.group(1).strip() if m else d

os.environ.update(
    DATABASE_URL=f"sqlite:///{DB}", SECRET_KEY="eval-only",
    SEED_DEFAULT_PASSWORD="Eval@12345",
    GEMINI_API_KEY=_env("GEMINI_API_KEY"),
    GEMINI_MODEL=_env("GEMINI_MODEL", "gemini-3.7-flash"),
    GEMINI_EMBED_MODEL=_env("GEMINI_EMBED_MODEL", "gemini-embedding-001"),
)

from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import KnowledgeChunk, User
from app.services import indexer, graph
from app.services.llm import embed, LLMUnavailable

CACHE = Path(__file__).parent / "query_vectors.json"


async def embed_all(queries):
    """Embed every query in one batched call, with backoff on free-tier quota.

    embed() takes a list and returns one vector per element. Passing a bare
    string makes it embed the string character by character, which is both
    wrong and expensive.
    """
    if CACHE.exists():
        cached = json.loads(CACHE.read_text(encoding="utf8"))
        if all(q in cached for q in queries):
            print("  query vectors loaded from cache")
            return cached
    for attempt in range(8):
        try:
            vecs = await embed(list(queries))
            out = dict(zip(queries, vecs))
            CACHE.write_text(json.dumps(out), encoding="utf8")
            return out
        except LLMUnavailable as e:
            if "429" not in str(e):
                raise
            wait = min(20 * (attempt + 1), 70)
            print(f"  quota hit, waiting {wait}s ...")
            await asyncio.sleep(wait)
    raise RuntimeError("could not embed the query set")


# ── Judged query set: query -> set of relevant chunk keys ───────────────────
QUERIES = {
    "the lane to the temple is dark after sunset": {
        "grievance:grv_demo_light_1", "grievance:grv_demo_light_2", "grievance:grv_demo_light_3",
        "grievance:grv_demo_light_4", "grievance:grv_demo_light_5", "project:proj_demo_streetlights"},
    "which development works are waiting for money": {"project:proj_demo_taps"},
    "what help is available for a widow": {
        "scheme:scheme_ignwps", "scheme:scheme_widow_pension", "scheme:scheme_sanjay_gandhi_niradhar"},
    "housing assistance for scheduled caste families": {
        "scheme:scheme_ramai_awas", "scheme:scheme_pmay_g", "scheme:scheme_shabari_awas"},
    "pension for the elderly": {"scheme:scheme_ignoaps", "scheme:scheme_shravanbal_nivruttivetan"},
    "cashless treatment in hospital": {"scheme:scheme_mjpjay", "scheme:scheme_ab_pmjay"},
    "our settlement has no drinking water taps": {
        "grievance:grv_demo_tap_1", "grievance:grv_demo_tap_2", "project:proj_demo_taps"},
    "rubbish is piling up in the ward": {
        "grievance:grv_demo_bin_1", "grievance:grv_demo_bin_2", "grievance:grv_demo_bin_3",
        "grievance:grv_204"},
    "what was decided at the gram sabha": {"sabha_meeting:sabha_401"},
    "where do the children go to school": {"facility:fac_1"},
    "cooking gas connection for poor households": {"scheme:scheme_pmuy"},
    "insurance if the crop fails": {"scheme:scheme_pmfby"},
    "solar pump for irrigation": {"scheme:scheme_saur_krushi_pump"},
    "money for a girl child": {"scheme:scheme_lek_ladki", "scheme:scheme_ssy"},
    "help to build a household toilet": {"scheme:scheme_sbm_g"},
    "how large is Wagholi": {"village:vil_wagholi"},
    "the road broke up after the rain": {"grievance:grv_203"},
    "the health centre has run out of medicine": {"grievance:grv_205", "facility:fac_2"},
    "concrete road work in ward 3": {"project:proj_301"},
    "scholarship for students": {
        "scheme:scheme_nmmss", "scheme:scheme_post_matric_sc", "scheme:scheme_ebc_shikshan_shulk"},
    "guaranteed work for wages": {"scheme:scheme_rural_employment_guarantee"},
    "payment during pregnancy": {"scheme:scheme_pmmvy"},
    "centre that looks after small children": {"facility:fac_4"},
    "digital service centre at the panchayat": {"project:proj_302"},
    "water tank for the colony": {"project:proj_303", "facility:fac_5"},
    "income support for farmers": {"scheme:scheme_pm_kisan", "scheme:scheme_namo_shetkari"},
}


# ── Lexical baseline: TF-IDF cosine over chunk text ─────────────────────────
def tokens(t):
    return [w for w in re.split(r"[^\w\u0900-\u097F]+", (t or "").lower()) if len(w) > 2]


def build_tfidf(chunks):
    docs = {c.id: Counter(tokens(c.content)) for c in chunks}
    df = Counter()
    for d in docs.values():
        df.update(d.keys())
    N = len(docs)
    idf = {w: math.log((N + 1) / (n + 1)) + 1 for w, n in df.items()}
    vecs = {}
    for cid, tf in docs.items():
        v = {w: (1 + math.log(f)) * idf.get(w, 0.0) for w, f in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs[cid] = {w: x / norm for w, x in v.items()}
    return vecs, idf


def lexical_rank(query, chunks, vecs, idf, limit):
    qtf = Counter(tokens(query))
    qv = {w: (1 + math.log(f)) * idf.get(w, 0.0) for w, f in qtf.items()}
    n = math.sqrt(sum(x * x for x in qv.values())) or 1.0
    qv = {w: x / n for w, x in qv.items()}
    scored = []
    for c in chunks:
        v = vecs[c.id]
        s = sum(qv[w] * v.get(w, 0.0) for w in qv)
        if s > 0:
            scored.append((s, c))
    scored.sort(key=lambda p: p[0], reverse=True)
    return [c for _, c in scored[:limit]]


def metrics(ranked_keys, gold):
    """Precision and recall at rank, plus recall over everything returned.

    The last two matter for graph expansion, which adds context beyond the
    top-k rather than reordering it, and so cannot show up in P@5 at all.
    """
    rel = [1 if k in gold else 0 for k in ranked_keys]
    p3 = sum(rel[:3]) / 3 if ranked_keys else 0.0
    p5 = sum(rel[:5]) / 5 if ranked_keys else 0.0
    r5 = (sum(rel[:5]) / len(gold)) if gold else 0.0
    r_all = (len(set(ranked_keys) & gold) / len(gold)) if gold else 0.0
    rr = 0.0
    for i, x in enumerate(rel, 1):
        if x:
            rr = 1.0 / i
            break
    return p3, p5, min(r5, 1.0), rr, min(r_all, 1.0), float(len(ranked_keys))


async def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        already = db.query(KnowledgeChunk).filter(KnowledgeChunk.embedding.isnot(None)).count()
        if already:
            print(f"index already embedded ({already} chunks); skipping reindex")
        else:
            print("indexing (embedding calls to the provider) ...")
            stats = await indexer.reindex(db)
            print("  reindex:", stats)
            db.commit()

    with SessionLocal() as db:
        officer = db.query(User).filter(User.email == "officer@panchayat.gov.in").one()
        neighbour = db.query(User).filter(User.email == "officer.theur@panchayat.gov.in").one()
        pool = [c for c in db.query(KnowledgeChunk).all() if c.embedding]
        print(f"  embedded chunks: {len(pool)}")
        vecs, idf = build_tfidf(pool)

        agg = {k: [0.0] * 6 for k in ("lexical", "semantic", "semantic+graph")}
        leaks = 0
        per_query = {}

        qvecs = await embed_all(list(QUERIES))
        for q, gold in QUERIES.items():
            qv = qvecs[q]

            lex = lexical_rank(q, pool, vecs, idf, 5)
            lex_keys = [f"{c.entity_type}:{c.entity_id}" for c in lex]

            sem = graph.semantic_search(db, qv, officer, officer.village_id, limit=5, expand=False)
            sem_keys = [f"{h.chunk.entity_type}:{h.chunk.entity_id}" for h in sem]

            exp = graph.semantic_search(db, qv, officer, officer.village_id, limit=5, expand=True)
            exp_keys = [f"{h.chunk.entity_type}:{h.chunk.entity_id}" for h in exp]

            # Isolation: the same query as an officer of a village with no records
            other = graph.semantic_search(db, qv, neighbour, neighbour.village_id, limit=5, expand=True)
            for h in other:
                if h.chunk.village_id and h.chunk.village_id != neighbour.village_id:
                    leaks += 1

            row = {}
            for name, keys in (("lexical", lex_keys), ("semantic", sem_keys),
                               ("semantic+graph", exp_keys)):
                m = metrics(keys, gold)
                row[name] = [round(x, 3) for x in m]
                for i in range(6):
                    agg[name][i] += m[i]
            per_query[q] = row

        n = len(QUERIES)
        print(f"\n{'condition':<16}{'P@3':>8}{'P@5':>8}{'R@5':>8}{'MRR':>8}")
        summary = {}
        for name, v in agg.items():
            vals = [x / n for x in v]
            summary[name] = {"P@3": round(vals[0], 3), "P@5": round(vals[1], 3),
                             "R@5": round(vals[2], 3), "MRR": round(vals[3], 3),
                             "R_all": round(vals[4], 3), "returned": round(vals[5], 2)}
            print(f"{name:<16}{vals[0]:>8.3f}{vals[1]:>8.3f}{vals[2]:>8.3f}"
                  f"{vals[3]:>8.3f}{vals[4]:>9.3f}{vals[5]:>10.2f}")

        print(f"\nqueries: {n}   chunks: {len(pool)}")
        print(f"unauthorised chunks returned to a neighbouring officer: {leaks}")

        Path(Path(__file__).parent / "eval_retrieval.json").write_text(json.dumps({
            "queries": n, "chunks": len(pool), "summary": summary,
            "unauthorised_retrievals": leaks, "per_query": per_query,
        }, indent=1), encoding="utf8")
        print("written eval_retrieval.json")


asyncio.run(main())
