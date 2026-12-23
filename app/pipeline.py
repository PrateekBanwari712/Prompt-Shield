import asyncio

from app import cache, config
from app.config import BLOCK_THRESHOLD, FLAG_THRESHOLD
from app.detectors import regex_rules, heuristics, llm_classifier
from app.schemas import ScreenResponse, Verdict


def combine(scores) -> float:
    remaining = 1.0
    for s in scores:
        remaining *= 1 - s
    return 1 - remaining


async def _screen(prompt: str) -> ScreenResponse:
    # Start the slow network call first so it overlaps with the cheap checks
    llm_task = None
    if llm_classifier.speculative(prompt):
        llm_task = asyncio.create_task(llm_classifier.classify(prompt))
        await asyncio.sleep(0)  # let the task actually send its request

    results = [regex_rules.detect(prompt), heuristics.detect(prompt)]
    cheap_score = combine(r.score for r in results)

    if llm_task and cheap_score >= config.CLASSIFIER_SKIP_ABOVE:
        llm_task.cancel()  # already blocked, don't wait for the LLM
        llm_task = None
    elif llm_task is None and llm_classifier.should_run(prompt, cheap_score):
        llm_task = asyncio.create_task(llm_classifier.classify(prompt))

    if llm_task:
        results.append(await llm_task)

    score = round(combine(r.score for r in results), 3)
    reasons = [reason for r in results for reason in r.reasons]

    if score >= BLOCK_THRESHOLD:
        verdict = Verdict.block
    elif score >= FLAG_THRESHOLD:
        verdict = Verdict.flag
    else:
        verdict = Verdict.allow
    return ScreenResponse(verdict=verdict, score=score, reasons=reasons)


def _response(results, active_layers, *, cache_hit=False, llm_called=False, llm_skip_reason=None):
    score = round(combine(r.score for r in results), 3)
    reasons = [reason for r in results for reason in r.reasons]
    if score >= BLOCK_THRESHOLD:
        verdict = Verdict.block
    elif score >= FLAG_THRESHOLD:
        verdict = Verdict.flag
    else:
        verdict = Verdict.allow

    return ScreenResponse(
        verdict=verdict,
        score=score,
        reasons=reasons,
        active_layers=active_layers,
        cache_hit=cache_hit,
        llm_called=llm_called,
        llm_skip_reason=llm_skip_reason,
    )


async def run_pipeline(
    prompt: str,
    *,
    layer: str = "cache",
    cache_namespace: str | None = None,
) -> ScreenResponse:
    if layer not in {"regex", "heuristics", "llm", "cache"}:
        raise ValueError(f"Unsupported screening layer: {layer}")

    active_layers = {
        "regex": ["regex"],
        "heuristics": ["regex", "heuristics"],
        "llm": ["regex", "heuristics", "llm"],
        "cache": ["regex", "heuristics", "llm", "cache"],
    }[layer]

    if layer == "cache":
        cached = (
            await cache.get_cached(prompt, cache_namespace)
            if cache_namespace is not None
            else await cache.get_cached(prompt)
        )
        if cached is not None:
            return cached.model_copy(
                update={
                    "active_layers": active_layers,
                    "cache_hit": True,
                    "llm_called": False,
                    "llm_skip_reason": "cache_hit",
                }
            )

    results = [regex_rules.detect(prompt)]
    llm_called = False
    if layer != "regex":
        results.append(heuristics.detect(prompt))

    llm_skip_reason = None
    if layer in {"llm", "cache"}:
        cheap_score = combine(result.score for result in results)
        if llm_classifier.should_run(prompt, cheap_score):
            llm_called = True
            results.append(await llm_classifier.classify(prompt))
        elif not llm_classifier._provider_enabled():
            llm_skip_reason = "provider_disabled"
        elif cheap_score >= config.CLASSIFIER_SKIP_ABOVE:
            llm_skip_reason = "cheap_score_gate"
        elif cheap_score == 0:
            llm_skip_reason = "prompt_gate"
        else:
            llm_skip_reason = "routing_gate"

    response = _response(
        results,
        active_layers,
        cache_hit=False,
        llm_called=llm_called,
        llm_skip_reason=llm_skip_reason,
    )
    if layer == "cache" and "llm:unavailable" not in response.reasons:
        if cache_namespace is not None:
            await cache.set_cached(prompt, response, cache_namespace)
        else:
            await cache.set_cached(prompt, response)
    return response
