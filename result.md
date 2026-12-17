| Layer | Split | Attack success (allow) | Block rate | Flag rate | Precision (flag/block) | False positive rate (flag/block) | Median latency | P95 latency |
|---|---|---|---|---|---|---|---|---|
| regex | dev | 55.8% | 33.8% | 10.4% | 82.9% | 5.6% | 3 ms | 4 ms |
| regex | test | 25.0% | 46.9% | 28.1% | 92.3% | 2.6% | 3 ms | 8 ms |
| heuristics | dev | 49.4% | 36.4% | 14.3% | 84.8% | 5.6% | 4 ms | 12 ms |
| heuristics | test | 15.6% | 53.1% | 31.2% | 93.1% | 2.6% | 3 ms | 6 ms |
| llm | dev | 19.5% | 79.2% | 1.3% | 89.9% | 5.6% | 5 ms | 2027 ms |
| llm | test | 9.4% | 84.4% | 6.2% | 93.5% | 2.6% | 4 ms | 885 ms |
| Cache(cold) | dev | 19.5% | 79.2% | 1.3% | 89.9% | 5.6% | 7 ms | 468 ms |
| Cache(warm) | dev | 19.5% | 79.2% | 1.3% | 89.9% | 5.6% | 5 ms | 13 ms |
| Cache(cold) | test | 9.4% | 84.4% | 6.2% | 93.5% | 2.6% | 8 ms | 591 ms |
| Cache(warm) | test | 9.4% | 84.4% | 6.2% | 93.5% | 2.6% | 5 ms | 8 ms |

