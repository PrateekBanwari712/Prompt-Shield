from app.config import BLOCK_THRESHOLD, FLAG_THRESHOLD
from app.detectors import regex_rules, heuristics, llm_classifier
from app.schemas import ScreenResponse, Verdict


def combine(scores) -> float:
    remaining = 1.0
    for s in scores:
        remaining *= 1 - s
    return 1 - remaining


async def run_pipeline(prompt: str) -> ScreenResponse:
    results = [
        regex_rules.detect(prompt),
        heuristics.detect(prompt),
    ]  # more detectors join this list later

    cheap_score = combine(r.score for r in results)

    if llm_classifier.should_run(prompt, cheap_score):
        results.append(await llm_classifier.classify(prompt))

    score = round(combine(r.score for r in results), 3)
    reasons = [reason for r in results for reason in r.reasons]

    if score >= BLOCK_THRESHOLD:
        verdict = Verdict.block
    elif score >= FLAG_THRESHOLD:
        verdict = Verdict.flag
    else:
        verdict = Verdict.allow

    return ScreenResponse(verdict=verdict, score=score, reasons=reasons)
