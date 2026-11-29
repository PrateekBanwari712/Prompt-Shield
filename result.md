| Layer | Attack success | Precision |False Positive | Median latency |
|-------|----------------|-----------|----------------|----------------|
| Baseline (allow-everything) | 0.0% | n/a | 0.0% | 0 ms |
| Regex-dev | 69.3% | 87.1% | 3 ms | 3 ms |
| Regex-test | 62.5% | 100.0% | 2 ms | 3 ms |
| Regex + heuristics (dev) | 63.6% | 88.9% | 2 ms | 3 ms |
| Regex + heuristics (test)| 50.0% | 100.0% | 3 ms | 3 ms |
