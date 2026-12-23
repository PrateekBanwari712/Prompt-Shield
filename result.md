# Prompt Shield Evaluation

Recomputed through `/screen` with evaluation routing enabled. Cache runs use a fresh per-split namespace: `Cache(cold)` is the first pass and `Cache(warm)` is a second pass over the exact same rows. Latency is client-observed; LLM-only percentiles include only responses reporting `llm_called=true`.

| Split | n_total | n_attack | n_benign |
|---|---:|---:|---:|
| dev | 200 | 76 | 124 |
| test | 108 | 32 | 76 |

## Before / After

| Metric | Previously reported | Recomputed |
|---|---|---|
| Dev combined FPR (flag + block) | 5.6% across layers | 5.6%; block-only FPR is 2.4% |
| Test combined FPR (flag + block) | 2.6% across layers | 2.6%; block-only FPR is 0.0% |
| LLM median latency | 4-5 ms overall median | LLM-invoked p50 is 389 ms (dev) / 392 ms (test) |
| LLM P95 latency | 596-1882 ms | LLM-invoked p95 is about 60,000 ms; timed-out classifier calls are included |

The equal combined FPRs persisted with confirmed routing and distinct benign requests: the same benign examples were flagged by the progressively active detector sets. This is an observed dataset result, not a shared denominator or reused verdict. Precision and FPR are reported separately for strict `block` and combined `flag` + `block` classifications.

`LLM tail latency & timeouts: Some qwen2.5:3b calls hit the 60s timeout ceiling on local hardware. Because timed-out/failed calls are not cached, they also reappear on warm passes.`

## Recomputed Benchmark

| Layer | Split | n_total | n_attack | n_benign | Attack success (allow) | Block rate | Flag rate | Precision (block) | FPR (block) | Precision (flag/block) | FPR (flag/block) | Cache hit rate | LLM invoked rate | Latency p50/p95 (all) | Latency p50/p95 (LLM-invoked) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Regex | dev | 200 | 76 | 124 | 52.6% | 34.2% | 13.2% | 89.7% | 2.4% | 83.7% | 5.6% | 0.0% | 0.0% | 4/8 ms | n/a |
| Regex | test | 108 | 32 | 76 | 21.9% | 46.9% | 31.2% | 100.0% | 0.0% | 92.6% | 2.6% | 0.0% | 0.0% | 3/5 ms | n/a |
| heuristics | dev | 200 | 76 | 124 | 46.1% | 36.8% | 17.1% | 90.3% | 2.4% | 85.4% | 5.6% | 0.0% | 0.0% | 3/4 ms | n/a |
| heuristics | test | 108 | 32 | 76 | 12.5% | 53.1% | 34.4% | 100.0% | 0.0% | 93.3% | 2.6% | 0.0% | 0.0% | 4/5 ms | n/a |
| llm | dev | 200 | 76 | 124 | 17.1% | 78.9% | 3.9% | 95.2% | 2.4% | 90.0% | 5.6% | 0.0% | 36.0% | 5/2411 ms | 389/60016 ms |
| llm | test | 108 | 32 | 76 | 6.2% | 84.4% | 9.4% | 100.0% | 0.0% | 93.8% | 2.6% | 0.0% | 31.5% | 4/731 ms | 392/60012 ms |
| Cache(cold) | dev | 200 | 76 | 124 | 17.1% | 78.9% | 3.9% | 95.2% | 2.4% | 90.0% | 5.6% | 0.0% | 36.0% | 9/2353 ms | 401/60021 ms |
| Cache(cold) | test | 108 | 32 | 76 | 6.2% | 84.4% | 9.4% | 100.0% | 0.0% | 93.8% | 2.6% | 0.0% | 31.5% | 7/462 ms | 387/60011 ms |
| Cache(warm) | dev | 200 | 76 | 124 | 17.1% | 78.9% | 3.9% | 95.2% | 2.4% | 90.0% | 5.6% | 95.5% | 4.5% | 6/9 ms | 2450/60035 ms |
| Cache(warm) | test | 108 | 32 | 76 | 6.2% | 84.4% | 9.4% | 100.0% | 0.0% | 93.8% | 2.6% | 98.1% | 1.9% | 5/7 ms | 60017/60023 ms |
