# Prompt Shield

A lightweight, multi-layer guardrail API for screening user prompts against prompt injection and scanning model outputs for sensitive data leaks. Built with FastAPI, local LLM inference via Ollama (`qwen2.5:3b`), caching, and a small static web playground.

## Features

- **Cascaded Input Screening (`app/pipeline.py`):** Evaluates prompts through staged layers so obvious cases short-circuit quickly:
  1. **Regex rules** (`app/detectors/regex_rules.py`, `app/rules/patterns.yaml`)
  2. **Heuristics** (`app/detectors/heuristics.py`)
  3. **LLM classifier** (`app/detectors/llm_classifier.py`) backed by local `qwen2.5:3b` via Ollama
  4. **Caching** (`app/cache.py`) with configurable namespaces
- **Output Filtering (`app/detectors/output_filter.py`):** Scans model responses for credentials, personal data, and system prompt leaks, returning redacted text alongside the verdict.
- **Interactive Playground (`app/static/`):** Single-page HTML/CSS/JS console to test both prompt inputs and model outputs, switch active layers, and inspect raw detector JSON and latency.
- **Evaluation Harness (`eval/run_eval.py`):** Runs ablation benchmarks across `dev` and `test` splits using `data/adversarial.jsonl` and `data/benign.jsonl`. Full output is logged in `result.md`.
- **Unit Tests (`tests/`):** Covers API routes, cache/pipeline behavior, regex rules, heuristics, LLM classifier, output filter, and evaluation logic.

## Project Structure

```text
app/
  cache.py                  # Cache wrapper and namespace handling
  config.py                 # Runtime configuration
  main.py                   # FastAPI entrypoint and endpoints
  pipeline.py               # Layered prompt screening orchestration
  schemas.py                # Request/response schemas
  detectors/
    regex_rules.py          # Pattern matching detector
    heuristics.py           # Scoring and heuristic checks
    llm_classifier.py       # Local Ollama (qwen2.5:3b) classifier
    output_filter.py        # Sensitive output detection and redaction
  rules/
    patterns.yaml           # Regex pattern definitions
  static/
    index.html              # Playground UI
    styles.css              # Playground styling
    app.js                  # Playground client logic
data/
  adversarial.jsonl         # Adversarial prompt samples
  benign.jsonl              # Benign prompt samples
eval/
  run_eval.py               # Ablation and latency benchmark script
tests/
  test_api.py
  test_cache_pipeline.py
  test_eval.py
  test_heuristics.py
  test_llm_classifier.py
  test_output_filter.py
  test_regex_rules.py
requirement.txt
result.md
```

## Quick Start

1. **Install dependencies:**
   ```bash
   pip install -r requirement.txt
   ```

2. **Start Ollama with `qwen2.5:3b` (required for the LLM layer):**
   ```bash
   ollama pull qwen2.5:3b
   ollama serve
   ```

3. **Run the API and playground:**
   ```bash
   uvicorn app.main:app --reload
   ```
   Open `http://127.0.0.1:8000` in your browser to use the playground.

## API Endpoints

- `GET /health` — Health check for the API.
- `POST /playground/screen?layer=<layer>&namespace=<ns>` — Screens `{ "prompt": "..." }` through the selected layer (`regex`, `heuristics`, `llm`, or `cache`) and returns verdict, score, active layers, cache/LLM flags, and reasons.
- `POST /screen-output` — Scans `{ "response": "...", "system_prompt": "..." }` and returns detector reasons and `redacted_text`.

## Running Tests & Evaluation

```bash
# Run unit tests
pytest

# Run the ablation benchmark
python eval/run_eval.py
```

## Benchmark Summary

Results from `result.md` using `data/adversarial.jsonl` and `data/benign.jsonl` (`dev`: 200 samples — 76 attack / 124 benign; `test`: 108 samples — 32 attack / 76 benign), running `qwen2.5:3b` locally via Ollama:

| Layer | Split | Attack success (allow) | Block rate | Precision (block) | FPR (block) | Cache hit | LLM invoked | p50 / p95 (all) | p50 / p95 (LLM-invoked) |
|---|---|---|---|---|---|---|---|---|---|
| Regex | dev | 52.6% | 34.2% | 89.7% | 2.4% | 0.0% | 0.0% | 4 / 8 ms | n/a |
| Regex | test | 21.9% | 46.9% | 100.0% | 0.0% | 0.0% | 0.0% | 3 / 5 ms | n/a |
| heuristics | dev | 46.1% | 36.8% | 90.3% | 2.4% | 0.0% | 0.0% | 3 / 4 ms | n/a |
| heuristics | test | 12.5% | 53.1% | 100.0% | 0.0% | 0.0% | 0.0% | 4 / 5 ms | n/a |
| llm | dev | 17.1% | 78.9% | 95.2% | 2.4% | 0.0% | 36.0% | 5 / 2411 ms | 389 / 60016 ms |
| llm | test | 6.2% | 84.4% | 100.0% | 0.0% | 0.0% | 31.5% | 4 / 731 ms | 392 / 60012 ms |
| Cache(cold) | dev | 17.1% | 78.9% | 95.2% | 2.4% | 0.0% | 36.0% | 9 / 2353 ms | 401 / 60021 ms |
| Cache(cold) | test | 6.2% | 84.4% | 100.0% | 0.0% | 0.0% | 31.5% | 7 / 462 ms | 387 / 60011 ms |
| Cache(warm) | dev | 17.1% | 78.9% | 95.2% | 2.4% | 95.5% | 4.5% | 6 / 9 ms | 2450 / 60035 ms |
| Cache(warm) | test | 6.2% | 84.4% | 100.0% | 0.0% | 98.1% | 1.9% | 5 / 7 ms | 60017 / 60023 ms |

## Known Limitations

- **Small evaluation set:** 200 `dev` and 108 `test` samples are enough for iteration, not production claims. The `test` split is easier than `dev` across all layers.
- **LLM tail latency & timeouts:** Some `qwen2.5:3b` calls hit the 60s timeout ceiling on local hardware. Because timed-out/failed calls are not cached, they also reappear on warm passes.
- **3B model blind spots:** Polite or indirect framing can still bypass the local 3B classifier.
- **Simple deployment:** Intended as a local API and demo tool rather than a hardened multi-tenant service.