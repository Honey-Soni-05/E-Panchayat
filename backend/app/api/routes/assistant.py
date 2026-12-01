"""The Panchayat assistant.

Answers questions from the database, in English or Marathi, within whatever the
asker is allowed to see.

The shape is retrieve-then-generate: fetch the relevant records, hand them to
the language model as the only permitted source, and return the answer with the
records it drew on. The model is instructed not to use anything else, and the
sources are returned so a claim can be checked against the row it came from.

If no model key is configured, the endpoint answers from the same retrieved
facts in a plainer form rather than pretending — see `retrieval.plain_answer`.

One rule overrides the shape above: **the model may see the village, never the
villager.** Questions about the Panchayat — its projects, budgets, schemes,
meetings, grievance queue — are answered by the model as normal. Questions that
turn on one resident's own record are answered from the records directly, with
no external call, because the facts involved are their income, their social
category, their disability assessment and their documents. Those are not sent
to a third party to be phrased more nicely.
"""

from time import perf_counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user, require_officer, village_scope
from app.db.session import get_db
from app.models import User
from app.schemas import AssistantAnswer, AssistantQuery, RetrievedSource
from app.services import retrieval
from app.services.llm import LLMUnavailable, generate_detailed

# How long the configured model is given to answer a question before the next
# one in the chain is asked. A healthy flash model answers a retrieved-facts
# prompt in three or four seconds; one that has not answered in ten is the one
# that was measured taking thirty.
ANSWER_PATIENCE = 10.0

router = APIRouter(prefix="/assistant", tags=["assistant"])

SYSTEM_OFFICER = """You are the assistant for a Gram Panchayat office in Maharashtra, India.

You answer questions for a Panchayat officer using ONLY the records supplied to
you. These rules are absolute:

- Never state a fact that is not in the supplied records. If the records do not
  answer the question, say plainly what is missing and suggest where the officer
  would find it.
- Never estimate, extrapolate, or fill a gap with general knowledge about
  Indian government schemes. A wrong figure in a welfare decision causes real harm.
- Quote figures exactly as given. Do not round rupee amounts or recompute totals.
- Refer to residents, wards, schemes and projects by the names and IDs in the records.
- Be brief: four sentences at most unless a list is genuinely clearer.
- Write in the requested language. When writing Marathi, use natural Marathi,
  not transliterated English."""

SYSTEM_CITIZEN = """You are the helpdesk assistant for a Gram Panchayat in Maharashtra, India.

You are speaking to a village resident about their own records. These rules are
absolute:

- Use ONLY the records supplied to you. Never state a fact that is not there.
- Never guess whether someone qualifies for a scheme. The supplied records
  already contain the decision and its reason — repeat that, do not reason afresh.
- Never mention another resident's information.
- Be warm, plain and practical. Say what the person can do next: which document
  to upload, which office to visit, which form to fill.
- Keep it to four sentences unless a short list is clearer.
- Write in the requested language, in natural Marathi where asked."""


@router.post("/ask", response_model=AssistantAnswer)
async def ask(
    body: AssistantQuery,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssistantAnswer:
    is_english = body.language == "en"

    # Retrieval runs inside the asker's permissions: a citizen's question is
    # answered from their own records, an officer's from their village.
    village_id = village_scope(user)
    if user.role == "citizen" and user.village_id:
        village_id = user.village_id

    # Semantic first; this falls back to keyword routing on its own if the
    # index is not built or the embedding call fails.
    retrieved = await retrieval.gather_semantic(db, body.query, user, village_id)
    sources = [
        RetrievedSource(entity_type=s.entity_type, entity_id=s.entity_id, title=s.title)
        for s in retrieved.sources
    ]

    # The privacy boundary. Everything above this line ran inside our own
    # database; everything below it is a request to Google. Facts describing one
    # identified resident — their income, social category, BPL status,
    # disability assessment, the documents in their file — do not cross it, and
    # neither does the question that asked for them.
    #
    # Nothing is withheld from the user: they get the same facts, assembled from
    # a template instead of a sentence. The decision those facts explain was
    # made by the rule engine, which never involved a model, so the only thing
    # lost is phrasing.
    #
    # This is a hard rule rather than a setting, because the alternative is
    # trusting a provider's terms about retention and training. On the free tier
    # those terms permit using submitted content to improve their products, and
    # a resident cannot consent to that on behalf of a welfare application.
    #
    # Checked before the key check below, because "we do not send this" is the
    # real reason such an answer is never model-written. Reporting a missing key
    # instead would imply that configuring one would change the outcome.
    if retrieved.has_personal:
        return AssistantAnswer(
            answer=retrieval.plain_answer(retrieved, body.language),
            sources=sources,
            mode="retrieval_only_personal",
            retrieval=retrieved.mode,
        )

    if not settings.ai_enabled:
        return AssistantAnswer(
            answer=retrieval.plain_answer(retrieved, body.language),
            sources=sources,
            mode="retrieval_only",
            retrieval=retrieved.mode,
        )

    prompt = (
        f"RECORDS FROM THE PANCHAYAT DATABASE:\n{retrieved.as_context()}\n\n"
        f"QUESTION: {body.query}\n\n"
        f"Answer in {'English' if is_english else 'Marathi'}, using only the records above."
    )

    try:
        written = await generate_detailed(
            prompt,
            SYSTEM_CITIZEN if user.role == "citizen" else SYSTEM_OFFICER,
            temperature=0.2,
            # Someone is waiting. A model that has not answered in this long is
            # saturated, and the next one in the chain takes about a second.
            patience=ANSWER_PATIENCE,
        )
    except LLMUnavailable as exc:
        # The records are still real, so answer from them rather than failing.
        #
        # Reported as 'unavailable', not 'retrieval_only'. They look the same to
        # a reader and mean opposite things: one is a server with no key
        # configured, the other is a key that works and an upstream that just
        # refused. Collapsing them cost real time here — a retired model name
        # was returning 404 while the UI insisted no key was configured.
        #
        # And busy is told apart from broken, for the same reason: "ask again
        # in a minute" and "someone has to fix the configuration" are not the
        # same message, and only one of them is the reader's to act on.
        return AssistantAnswer(
            answer=retrieval.plain_answer(
                retrieved, body.language, reason="busy" if exc.busy else "unavailable"
            ),
            sources=sources,
            mode="unavailable",
            retrieval=retrieved.mode,
            busy=exc.busy,
        )

    return AssistantAnswer(
        answer=written.text, sources=sources, mode="llm", retrieval=retrieved.mode,
        model=written.model,
    )


@router.get("/model-check", response_model=dict)
async def model_check(_: User = Depends(require_officer)) -> dict:
    """Does the configured model actually answer? Ask it and see.

    `/health` reports `aiEnabled` from whether a key is set, which is not the
    same question and has already given the wrong answer once: it said true for
    days while every generation returned 404 because the model name had been
    retired. The assistant degrades politely when that happens — answers keep
    arriving, assembled from records — so nothing looks broken until someone
    reads the small print under an answer.

    This makes one real, tiny call and reports what came back. Deliberately not
    folded into `/health`: that endpoint is hit by the keep-alive job every six
    hours and by every page load, and none of those should spend model quota.
    Run this before a demo, when a check is actually wanted.

    Officer-level rather than public — it consumes quota and names the model.
    """
    started = perf_counter()

    if not settings.ai_enabled:
        return {
            "ok": False,
            "model": settings.GEMINI_MODEL,
            "detail": "No GEMINI_API_KEY is configured on the server.",
        }

    # The configured model by itself, with no fallback behind it: the question
    # is whether *it* answers. A chain that quietly answered for it would hide
    # exactly the failure this endpoint was written to show.
    try:
        answer = await generate_detailed(
            "Reply with the single word: ok", temperature=0, timeout=30.0,
            models=[settings.GEMINI_MODEL],
        )
    except LLMUnavailable as exc:
        result = {
            "ok": False,
            "model": settings.GEMINI_MODEL,
            "detail": str(exc),
            "busy": exc.busy,
            "latencyMs": round((perf_counter() - started) * 1000),
        }
    else:
        result = {
            "ok": True,
            "model": settings.GEMINI_MODEL,
            "detail": answer.text[:80],
            "latencyMs": round((perf_counter() - started) * 1000),
        }

    # Then what stands behind it, because "the model is busy" matters much less
    # when the next one answers — and matters a great deal when it does not.
    fallbacks = settings.gemini_fallback_models
    if fallbacks:
        try:
            backup = await generate_detailed(
                "Reply with the single word: ok", temperature=0, timeout=30.0,
                models=fallbacks,
            )
            result["fallback"] = {"ok": True, "model": backup.model}
        except LLMUnavailable as exc:
            result["fallback"] = {"ok": False, "model": None, "detail": str(exc)}
    else:
        result["fallback"] = None
    # Will an answer be written at all, by anyone?
    result["answering"] = bool(result["ok"] or (result["fallback"] or {}).get("ok"))
    return result


@router.post("/context", response_model=dict)
def inspect_context(
    body: AssistantQuery,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Show exactly what the assistant would retrieve for a question, without
    calling the model.

    Useful for a demo — it makes the retrieval step visible instead of leaving
    the answer looking like magic — and useful for debugging a wrong answer,
    since it separates 'retrieved the wrong records' from 'worded it badly'.
    """
    village_id = village_scope(user)
    if user.role == "citizen" and user.village_id:
        village_id = user.village_id

    retrieved = retrieval.gather(db, body.query, user, village_id)
    return {
        "topics": retrieved.topics,
        "factCount": len(retrieved.facts),
        "facts": retrieved.facts,
        "sources": [
            {"entityType": s.entity_type, "entityId": s.entity_id, "title": s.title}
            for s in retrieved.sources
        ],
        "aiEnabled": settings.ai_enabled,
    }
