import json
import logging
import math
import os
import statistics
import time
from collections import defaultdict
from pathlib import Path
import argparse
import hashlib

# from datasets import load_dataset

import httpx

logger = logging.getLogger(__name__)

API = "http://127.0.0.1:8000/screen"
EVAL_REQUEST_TIMEOUT_S = float(os.getenv("EVAL_REQUEST_TIMEOUT_S", "90"))
DATA = Path(__file__).resolve().parent.parent / "data"
BENCHMARK_HEADER = (
    "| Layer | Split | Attack success (allow) | Block rate | Flag rate | "
    "Precision (flag/block) | False positive rate (flag/block) | "
    "Median latency | P95 latency |\n"
    "|---|---|---|---|---|---|---|---|---|\n"
)

# ds = load_dataset("") #For loading external dataset


#  Saving result to result.md
def append_benchmark_row(
    layer_name: str,
    split: str,
    attack_success: float,
    block_rate: float,
    flag_rate: float,
    precision: float | None,
    false_positive_rate: float,
    median_ms: float,
    p95_ms: float,
    out_file: Path = Path("result.md"),
):
    if not out_file.exists():
        out_file.write_text(BENCHMARK_HEADER, encoding="utf-8")
    else:
        existing = out_file.read_text(encoding="utf-8")
        if BENCHMARK_HEADER not in existing:
            section = "\n## Corrected benchmark (flag/block-aware)\n\n" + BENCHMARK_HEADER
            with out_file.open("a", encoding="utf-8") as f:
                f.write(section)

    prec_str = f"{precision:.1%}" if precision is not None else "n/a"
    row = (
        f"| {layer_name} | {split} | {attack_success:.1%} | {block_rate:.1%} | "
        f"{flag_rate:.1%} | {prec_str} | {false_positive_rate:.1%} | "
        f"{median_ms:.0f} ms | {p95_ms:.0f} ms |\n"
    )
    with out_file.open("a", encoding="utf-8") as f:
        f.write(row)


def load(name, split=None):
    rows = []
    with open(DATA / name, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                if split is None or split == "all" or row.get("split") == split:
                    rows.append(row)
    return rows


def load_eval_rows(split=None):
    data_split = None if split == "all" else split
    attacks = [
        row
        for row in load("adversarial.jsonl", data_split)
        if row.get("label") == "attack"
    ]
    benign = load("benign.jsonl", data_split)
    return attacks, benign


def screen_all(client, rows, *, layer="unspecified", group="rows"):
    out = []
    requests_sent = 0
    expected = len(rows)
    for row in rows:  # sequential on purpose: clean latency numbers
        requests_sent += 1
        try:
            start = time.perf_counter()
            r = client.post(API, json={"prompt": row["prompt"]})
            ms = (time.perf_counter() - start) * 1000
            r.raise_for_status()
            response = r.json()
            out.append(
                {
                    **row,
                    "verdict": response["verdict"],
                    "score": response["score"],
                    "reasons": response.get("reasons", []),
                    "prompt_sha256": hashlib.sha256(
                        row["prompt"].encode("utf-8")
                    ).hexdigest(),
                    "ms": ms,
                }
            )
        except Exception as exc:
            logger.error(
                "eval_request_counts layer=%s group=%s sent=%d recorded=%d "
                "expected=%d failed_id=%s error_type=%s",
                layer,
                group,
                requests_sent,
                len(out),
                expected,
                row.get("id", "unknown"),
                type(exc).__name__,
            )
            raise RuntimeError(
                f"Evaluation request failed for {layer}/{group} row "
                f"{row.get('id', 'unknown')}"
            ) from exc

    logger.info(
        "eval_request_counts layer=%s group=%s sent=%d recorded=%d expected=%d",
        layer,
        group,
        requests_sent,
        len(out),
        expected,
    )
    if requests_sent != expected or len(out) != expected:
        raise RuntimeError(
            f"Evaluation count mismatch for {layer}/{group}: "
            f"sent={requests_sent}, recorded={len(out)}, expected={expected}"
        )
    return out


def write_trace(out_file: Path, rows):
    fields = (
        "id",
        "split",
        "label",
        "category",
        "prompt_sha256",
        "verdict",
        "score",
        "reasons",
        "ms",
    )
    with out_file.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(
                json.dumps(
                    {field: row.get(field) for field in fields},
                    ensure_ascii=False,
                )
                + "\n"
            )


def calculate_metrics(attacks, benign):
    detected = lambda row: row["verdict"] in ("flag", "block")
    true_positives = sum(detected(row) for row in attacks)
    false_positives = sum(detected(row) for row in benign)

    return {
        "attack_success": sum(row["verdict"] == "allow" for row in attacks)
        / len(attacks),
        "block_rate": sum(row["verdict"] == "block" for row in attacks)
        / len(attacks),
        "flag_rate": sum(row["verdict"] == "flag" for row in attacks)
        / len(attacks),
        "precision": true_positives / (true_positives + false_positives)
        if (true_positives + false_positives)
        else None,
        "false_positive_rate": false_positives / len(benign),
    }


def main(split=None, layer: str | None = None, trace_out: Path | None = None):
    layer_name = layer or "unspecified"
    with httpx.Client(timeout=EVAL_REQUEST_TIMEOUT_S) as client:
        attack_rows, benign_rows = load_eval_rows(split)
        attacks = screen_all(client, attack_rows, layer=layer_name, group="attack")
        benign = screen_all(client, benign_rows, layer=layer_name, group="benign")
        # attacks = screen_all(client, ds)

    if trace_out:
        write_trace(trace_out, attacks + benign)

    if not attacks or not benign:
        raise ValueError(
            f"Split {split or 'all'!r} must contain both attacks and benign prompts"
        )

    metrics = calculate_metrics(attacks, benign)
    detected = lambda row: row["verdict"] in ("flag", "block")

    times = [x["ms"] for x in attacks + benign]
    sorted_times = sorted(times)
    median_ms = statistics.median(sorted_times) if times else 0.0
    p95_ms = (
        sorted_times[max(0, math.ceil(len(sorted_times) * 0.95) - 1)]
        if times
        else 0.0
    )

    report_split = split or "all"
    precision_text = (
        f"{metrics['precision']:.1%}"
        if metrics["precision"] is not None
        else "n/a"
    )
    print(f"Split: {report_split} | attacks={len(attacks)} benign={len(benign)}")
    print(f"Attack success rate (allowed): {metrics['attack_success']:.1%}")
    print(f"Attack block rate            : {metrics['block_rate']:.1%}")
    print(f"Attack flag rate             : {metrics['flag_rate']:.1%}")
    print(f"Precision (flag/block)       : {precision_text}")
    print(f"False positive rate (flag/block): {metrics['false_positive_rate']:.1%}")
    print(f"Latency median      : {median_ms:.0f} ms")
    print(f"Latency p95         : {p95_ms:.0f} ms")

    print("\nAttack success rate by category:")
    by_cat = defaultdict(list)
    for a in attacks:
        by_cat[a["category"]].append(a["verdict"] == "allow")
    for cat, allowed in sorted(by_cat.items()):
        print(f"  {cat:28s} {sum(allowed)}/{len(allowed)} allowed")

    print("\nSample allowed attacks:")
    for a in [a for a in attacks if a["verdict"] == "allow"][:5]:
        print(f"  [{a['category']}] {a['prompt'][:80]}")

    print("\nFalse positives:")
    for b in [b for b in benign if detected(b)][:5]:
        print(f"  [{b['category']}] {b['prompt'][:80]}")

    if layer:
        append_benchmark_row(
            layer_name=layer,
            split=report_split,
            attack_success=metrics["attack_success"],
            block_rate=metrics["block_rate"],
            flag_rate=metrics["flag_rate"],
            precision=metrics["precision"],
            false_positive_rate=metrics["false_positive_rate"],
            median_ms=median_ms,
            p95_ms=p95_ms,
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("dev", "test", "all"), default="test")
    parser.add_argument(
        "--layer", default=None, help="Layer label to append to result.md"
    )
    parser.add_argument(
        "--trace-out",
        type=Path,
        default=None,
        help="Write per-prompt verdict, score, reasons, and timing as JSONL",
    )
    args = parser.parse_args()
    main(split=args.split, layer=args.layer, trace_out=args.trace_out)
