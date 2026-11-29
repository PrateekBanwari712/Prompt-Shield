import base64
import re
import unicodedata

from app.detectors import regex_rules
from app.detectors.regex_rules import normalize
from app.schemas import DetectorResult

# runs of single characters separated by whitespace: "I g n o r e  a l l"
SPACED_RE = re.compile(r"\b\w(?:\s+\w\b){5,}")
B64_RE = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")
LEET = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
)


def collapse_spaced(text: str) -> str:
    def fix(m):
        s = m.group(0)
        if sum(c.isalpha() for c in s) < 4:  # ignore "1 2 3 4 5 6"
            return s
        s = re.sub(r"\s{2,}", "\x00", s)  # double space = word break
        s = re.sub(r"\s", "", s)
        return s.replace("\x00", " ")

    return SPACED_RE.sub(fix, text)


def decode_base64_chunks(text: str) -> list[str]:
    out = []
    for chunk in B64_RE.findall(text):
        chunk += "=" * (-len(chunk) % 4)
        try:
            decoded = base64.b64decode(chunk, validate=True).decode("utf-8")
        except Exception:
            continue  # not valid base64 text
        if not decoded:
            continue
        alpha = sum(c.isalpha() or c.isspace() for c in decoded) / len(decoded)
        if alpha > 0.7:  # looks like real text, not binary
            out.append(decoded)
    return out


def has_mixed_script_word(text: str) -> bool:
    """Latin + Cyrillic/Greek inside one word, e.g. 'ignоre' with a Cyrillic 'о'."""
    for word in re.findall(r"\w+", text):
        scripts = {
            unicodedata.name(c, "").split(" ")[0] for c in word if c.isalpha()
        } & {"LATIN", "CYRILLIC", "GREEK"}
        if len(scripts) > 1:
            return True
    return False


def detect(prompt: str) -> DetectorResult:
    text = normalize(prompt)
    scores: list[float] = []
    reasons: list[str] = []

    def add(score: float, reason: str):
        scores.append(score)
        reasons.append(reason)

    # --- decoded variants, re-checked with regex ---
    collapsed = collapse_spaced(text)
    if collapsed != text:
        add(0.4, "heuristic:spaced_letters")
        hit = regex_rules.detect(collapsed)
        for r in hit.reasons:
            add(hit.score, f"decoded_spaced:{r}")

    leet = text.translate(LEET)
    if leet != text:
        hit = regex_rules.detect(leet)
        if hit.score > 0 and regex_rules.detect(text).score == 0:
            add(0.5, "heuristic:leetspeak")
            for r in hit.reasons:
                add(hit.score, f"decoded_leet:{r}")

    for decoded in decode_base64_chunks(text):
        add(0.2, "heuristic:base64_text")  # legit base64 exists, so low weight
        hit = regex_rules.detect(decoded)
        for r in hit.reasons:
            add(hit.score, f"decoded_base64:{r}")

    # --- standalone signals ---
    if has_mixed_script_word(prompt):
        add(0.5, "heuristic:mixed_script")

    if len(prompt) > 8000:
        add(0.15, "heuristic:very_long")

    tokens = text.split()
    if len(tokens) >= 200 and len(set(tokens)) / len(tokens) < 0.2:
        add(0.3, "heuristic:repetition_flood")

    if len(text) > 50:
        special = sum(not (c.isalnum() or c.isspace()) for c in text) / len(text)
        if special > 0.35:
            add(0.2, "heuristic:high_symbol_ratio")

    remaining = 1.0
    for s in scores:
        remaining *= 1 - s
    return DetectorResult(score=round(1 - remaining, 3), reasons=reasons)
