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


async def run_pipeline(prompt: str) -> ScreenResponse:
    # results = [
    #     regex_rules.detect(prompt),
    #     heuristics.detect(prompt),
    # ]  # more detectors join this list later

    # cheap_score = combine(r.score for r in results)

    # if llm_classifier.should_run(prompt, cheap_score):
    #     results.append(await llm_classifier.classify(prompt))

    # score = round(combine(r.score for r in results), 3)
    # reasons = [reason for r in results for reason in r.reasons]

    # if score >= BLOCK_THRESHOLD:
    #     verdict = Verdict.block
    # elif score >= FLAG_THRESHOLD:
    #     verdict = Verdict.flag
    # else:
    #     verdict = Verdict.allow

    # return ScreenResponse(verdict=verdict, score=score, reasons=reasons)

    # Skipped the whole pipeline for screening llm with cheap check seperately

    cached = await cache.get_cached(prompt)
    if cached is not None:
        return cached

    response = await _screen(prompt)

    # Don;t cache a result produced while the classifier was down
    if "llm:unavailable" not in response.reasons:
        await cache.set_cached(prompt, response)
    return response
