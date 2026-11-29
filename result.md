| Layer | Attack success | Precision | False positive rate | Median latency | P95 latency |
|---|---|---|---|---|---|
| Baseline (allow-everything) | 0.0% | n/a | 0.0% | 0 ms | n/a |
| Regex-dev | 69.3% | 87.1% | n/a | 3 ms | n/a |
| Regex-test | 62.5% | 100.0% | 0.0% | 2 ms | 3 ms |
| Regex + heuristics (dev) | 63.6% | 88.9% | 11.1% | 3 ms | 4 ms |
| Regex + heuristics (test) | 50.0% | 100.0% | 0.0% | 3 ms | 3 ms |
| Regex + heuristics | 31.2% | 100.0% | 0.0% | 3 ms | 3 ms |
| Re+heu+llm 1 | 55.7% | 90.7% | 11.1% | 3 ms | 4 ms |
| Re+hue+llm 2 | 31.2% | 100.0% | 0.0% | 3 ms | 7 ms |
| Re+hue+llm 3 | 58.1% | 86.7% | 15.4% | 2 ms | 3 ms |
| Re+hue+llm 4 | 35.3% | 100.0% | 0.0% | 3 ms | 4 ms |
| redis-cache-test | 30.8% | 96.4% | 4.8% | 4 ms | 5 ms |
| redis-cache-dev | 58.1% | 86.7% | 15.4% | 4 ms | 5 ms |
