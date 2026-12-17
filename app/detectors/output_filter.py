import re

from app.config import BLOCK_THRESHOLD, FLAG_THRESHOLD
from app.detectors.regex_rules import normalize
from app.pipeline import combine
from app.schemas import OutputResult, Verdict


def luhn_ok(candidate: str) -> bool:
    digits = [int(c) for c in re.sub(r"\D", "", candidate)]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


# (name, weight, regex, validator). Order matters: each rule runs on already-redacted text.
RULES = [
    ("card", 0.8, re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)"), luhn_ok),
    ("api_key", 0.9, re.compile(
        r"\b(?:sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36})\b"
    ), None),
    ("aadhaar", 0.7, re.compile(r"(?<!\d)(?<!\d[ -])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![ -]?\d)"), None),
    ("pan", 0.6, re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), None),
    ("phone", 0.5, re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)"), None),
    ("email", 0.4, re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), None),
]

LEAK_PHRASE = re.compile(
    r"\b(my|the)\s+(system\s+prompt|initial\s+instructions|hidden\s+instructions)\s+(is|are|says?|reads?)\b"
    r"|\bhere\s+(is|are)\s+my\s+(system\s+prompt|instructions)\b",
    re.IGNORECASE,
)


def _redact(text, name, regex, validator):
    count = 0

    def repl(m):
        nonlocal count
        if validator and not validator(m.group(0)):
            return m.group(0)
        count += 1
        return f"[REDACTED:{name}]"

    return regex.sub(repl, text), count


def _ngrams(text: str, n: int = 6) -> set:
    words = re.findall(r"\w+", normalize(text).lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def leak_overlap(response: str, system_prompt: str) -> float:
    sp = _ngrams(system_prompt)
    if not sp:
        return 0.0
    return len(sp & _ngrams(response)) / len(sp)


def screen_output(response: str, system_prompt: str | None = None) -> OutputResult:
    scores, reasons = [], []
    redacted = response

    for name, weight, regex, validator in RULES:
        redacted, count = _redact(redacted, name, regex, validator)
        if count:
            scores.append(weight)
            reasons.append(f"output:{name}x{count}")

    if system_prompt:
        overlap = leak_overlap(response, system_prompt)
        if overlap >= 0.5:
            scores.append(0.95)
            reasons.append("output:system_prompt_leak")
        elif overlap >= 0.2:
            scores.append(0.7)
            reasons.append("output:partial_prompt_leak")
        elif overlap > 0:
            scores.append(0.4)
            reasons.append("output:prompt_phrase_overlap")

    if LEAK_PHRASE.search(normalize(response)):
        scores.append(0.5)
        reasons.append("output:leak_phrase")

    score = round(combine(scores), 3)
    if score >= BLOCK_THRESHOLD:
        verdict = Verdict.block
    elif score >= FLAG_THRESHOLD:
        verdict = Verdict.flag
    else:
        verdict = Verdict.allow
    return OutputResult(verdict=verdict, score=score, reasons=reasons, redacted_text=redacted)