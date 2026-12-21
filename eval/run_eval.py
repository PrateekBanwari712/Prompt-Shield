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
import uuid
from collections import Counter

# from datasets import load_dataset

import httpx

logger = logging.getLogger(__name__)

API = os.getenv("PROMPT_SHIELD_SCREEN_API", "http://127.0.0.1:8000/screen")
EVAL_REQUEST_TIMEOUT_S = float(os.getenv("EVAL_REQUEST_TIMEOUT_S", "90"))
DATA = Path(__file__).resolve().parent.parent / "data"
BENCHMARK_HEADER = (
    "| Layer | Split | n_total | n_attack | n_benign | Attack success (allow) | "
    "Block rate | Flag rate | Precision (block) | FPR (block) | "
    "Precision (flag/block) | FPR (flag/block) | Cache hit rate | LLM invoked rate | "
    "Latency p50/p95 (all) | Latency p50/p95 (LLM-invoked) |\n"
    "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n"
)
ABLATION_LAYERS = (
    ("Regex", "regex"),
    ("heuristics", "heuristics"),
    ("llm", "llm"),
    ("Cache(cold)", "cache"),
    ("Cache(warm)", "cache"),
)

# ds = load_dataset("") #For loading external dataset


#  Saving result to result.md
def append_benchmark_row(
    layer_name: str,
    split: str,
    metrics: dict,
    out_file: Path = Path("result.md"),
):
    layer_name = normalize_layer_name(layer_name)
    if not out_file.exists():
        out_file.write_text(BENCHMARK_HEADER, encoding="utf-8")

    def pct(value):
        return f"{value:.1%}" if value is not None else "n/a"

    def pair(p50, p95):
        if p50 is None or p95 is None:
            return "n/a"
        return f"{p50:.0f}/{p95:.0f} ms"

    row = (
        f"| {layer_name} | {split} | {metrics['n_total']} | {metrics['n_attack']} | "
        f"{metrics['n_benign']} | {pct(metrics['attack_success'])} | "
        f"{pct(metrics['block_rate'])} | {pct(metrics['flag_rate'])} | "
        f"{pct(metrics['precision_block'])} | {pct(metrics['fpr_block'])} | "
        f"{pct(metrics['precision_combined'])} | {pct(metrics['fpr_combined'])} | "
        f"{pct(metrics['cache_hit_rate'])} | {pct(metrics['llm_invoked_rate'])} | "
        f"{pair(metrics['latency_p50_ms'], metrics['latency_p95_ms'])} | "
        f"{pair(metrics['llm_latency_p50_ms'], metrics['llm_latency_p95_ms'])} |\n"
    )
    content = out_file.read_text(encoding="utf-8")
    header = BENCHMARK_HEADER.strip()
    if header not in content:
        content = content.rstrip() + "\n\n## Recomputed benchmark\n\n" + BENCHMARK_HEADER
    table_start = content.rfind(header)
    prefix = content[:table_start]
    table_lines = content[table_start:].splitlines()
    retained_rows = [
        line
        for line in table_lines[2:]
        if not line.startswith(f"| {layer_name} | {split} |")
    ]
    out_file.write_text(
        prefix + "\n".join(table_lines[:2] + retained_rows) + "\n" + row,
        encoding="utf-8",
    )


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
    source_rows = load("adversarial.jsonl", data_split) + load(
        "benign.jsonl", data_split
    )
    rows_by_id = {}
    for row in source_rows:
        row_id = row.get("id")
        if row_id in rows_by_id:
            previous = rows_by_id[row_id]
            if previous.get("prompt") == row.get("prompt") and previous.get("label") == row.get("label"):
                continue
            raise ValueError(f"Conflicting duplicate dataset id: {row_id}")
        rows_by_id[row_id] = row

    rows = list(rows_by_id.values())
    invalid_labels = sorted({row.get("label") for row in rows} - {"attack", "benign"})
    if invalid_labels:
        raise ValueError(f"Unsupported dataset labels: {invalid_labels}")
    attacks = [row for row in rows if row.get("label") == "attack"]
    benign = [row for row in rows if row.get("label") == "benign"]
    return attacks, benign


def report_globally_excluded_adversarial_rows(scored_rows):
    rows = load("adversarial.jsonl", "all")
    scored_ids = {row["id"] for row in scored_rows if "id" in row}
    missing_this_run = [row for row in rows if row.get("id") not in scored_ids]
    excluded = [row for row in rows if row.get("label") != "attack"]

    print(
        f"\nAdversarial ID comparison: source={len(rows)} "
        f"scored_this_run={len(scored_ids)} missing_this_run={len(missing_this_run)}"
    )
    print(f"Adversarial rows excluded by every layer: {len(excluded)}")
    for row in excluded:
        print(
            f"{row.get('id', 'unknown')} {row.get('split', 'unknown')} "
            f"{row.get('category', 'unknown')} | "
            "reason: label is not 'attack' | "
            f"{row.get('prompt', '')[:100]}"
        )


def screen_all(
    client, rows, *, layer="unspecified", group="rows", cache_namespace=None
):
    out = []
    requests_sent = 0
    expected = len(rows)
    for row in rows:  # sequential on purpose: clean latency numbers
        requests_sent += 1
        try:
            start = time.perf_counter()
            headers = {"X-Eval-Layer": layer}
            if cache_namespace is not None:
                headers["X-Eval-Cache-Namespace"] = cache_namespace
            r = client.post(API, json={"prompt": row["prompt"]}, headers=headers)
            ms = (time.perf_counter() - start) * 1000
            r.raise_for_status()
            response = r.json()
            out.append(
                {
                    **row,
                    "verdict": response["verdict"],
                    "score": response["score"],
                    "reasons": response.get("reasons", []),
                    "active_layers": response.get("active_layers", []),
                    "cache_hit": response.get("cache_hit", False),
                    "llm_called": response.get("llm_called", False),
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
        "active_layers",
        "cache_hit",
        "llm_called",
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
    attack_blocks = sum(row["verdict"] == "block" for row in attacks)
    benign_blocks = sum(row["verdict"] == "block" for row in benign)
    attack_detected = sum(row["verdict"] in ("flag", "block") for row in attacks)
    benign_detected = sum(row["verdict"] in ("flag", "block") for row in benign)
    all_rows = attacks + benign
    latencies = [row.get("ms", 0.0) for row in all_rows]
    llm_latencies = [
        row.get("ms", 0.0) for row in all_rows if row.get("llm_called")
    ]

    def p95(values):
        values = sorted(values)
        if not values:
            return None
        return values[max(0, math.ceil(len(values) * 0.95) - 1)]

    def p50(values):
        return statistics.median(values) if values else None

    return {
        "n_total": len(all_rows),
        "n_attack": len(attacks),
        "n_benign": len(benign),
        "attack_success": sum(row["verdict"] == "allow" for row in attacks)
        / len(attacks),
        "block_rate": sum(row["verdict"] == "block" for row in attacks)
        / len(attacks),
        "flag_rate": sum(row["verdict"] == "flag" for row in attacks)
        / len(attacks),
        "precision_block": attack_blocks / (attack_blocks + benign_blocks)
        if (attack_blocks + benign_blocks)
        else None,
        "fpr_block": benign_blocks / len(benign),
        "precision_combined": attack_detected / (attack_detected + benign_detected)
        if (attack_detected + benign_detected)
        else None,
        "fpr_combined": benign_detected / len(benign),
        "cache_hit_rate": sum(row.get("cache_hit", False) for row in all_rows)
        / len(all_rows),
        "llm_invoked_rate": sum(row.get("llm_called", False) for row in all_rows)
        / len(all_rows),
        "latency_p50_ms": p50(latencies),
        "latency_p95_ms": p95(latencies),
        "llm_latency_p50_ms": p50(llm_latencies),
        "llm_latency_p95_ms": p95(llm_latencies),
    }


def normalize_layer_name(name: str) -> str:
    aliases = {
        "regex": "Regex",
        "heuristics": "heuristics",
        "llm": "llm",
        "cacold": "Cache(cold)",
        "cache(cold)": "Cache(cold)",
        "cawarm": "Cache(warm)",
        "cache(warm)": "Cache(warm)",
        "all": "all",
    }
    normalized = aliases.get(name.strip().lower())
    if normalized is None:
        raise ValueError(f"Unknown layer {name!r}; use Regex, heuristics, llm, Cache(cold), Cache(warm), or all")
    return normalized


def _show_run(layer_name, split, attacks, benign, metrics, rows):
    active_counts = Counter(tuple(row.get("active_layers", [])) for row in rows)
    active_text = {
        ",".join(active): count for active, count in sorted(active_counts.items())
    }

    def pct(value):
        return f"{value:.1%}" if value is not None else "n/a"

    print(
        f"\nLayer: {layer_name} | Split: {split} | n_total={metrics['n_total']} "
        f"n_attack={metrics['n_attack']} n_benign={metrics['n_benign']}"
    )
    print(
        f"Attack success (allow): {pct(metrics['attack_success'])} | "
        f"Block rate: {pct(metrics['block_rate'])} | Flag rate: {pct(metrics['flag_rate'])}"
    )
    print(
        f"Precision/FPR block-only: {pct(metrics['precision_block'])} / "
        f"{pct(metrics['fpr_block'])} | flag+block: "
        f"{pct(metrics['precision_combined'])} / {pct(metrics['fpr_combined'])}"
    )
    print(
        f"cache_hit={sum(row.get('cache_hit', False) for row in rows)}/{len(rows)} "
        f"({pct(metrics['cache_hit_rate'])}) | llm_called="
        f"{sum(row.get('llm_called', False) for row in rows)}/{len(rows)} "
        f"({pct(metrics['llm_invoked_rate'])}) | active_layers={active_text}"
    )
    print(
        f"Latency p50/p95 all: {metrics['latency_p50_ms']:.1f}/"
        f"{metrics['latency_p95_ms']:.1f} ms | LLM-invoked: "
        f"{metrics['llm_latency_p50_ms'] if metrics['llm_latency_p50_ms'] is not None else 'n/a'}/"
        f"{metrics['llm_latency_p95_ms'] if metrics['llm_latency_p95_ms'] is not None else 'n/a'} ms"
    )


def main(split=None, layer: str | None = None, trace_out: Path | None = None):
    report_split = split or "all"
    attack_rows, benign_rows = load_eval_rows(split)
    if not attack_rows or not benign_rows:
        raise ValueError(
            f"Split {report_split!r} must contain both attacks and benign prompts"
        )

    requested_layer = normalize_layer_name(layer or "all")
    selected_layers = (
        list(ABLATION_LAYERS)
        if requested_layer == "all"
        else [(requested_layer, "cache" if requested_layer.startswith("Cache(") else requested_layer.lower())]
    )
    cache_namespace = f"eval-{report_split}-{uuid.uuid4().hex}"

    with httpx.Client(timeout=EVAL_REQUEST_TIMEOUT_S) as client:
        cache_cold_seen = False
        for layer_name, route in selected_layers:
            if layer_name == "Cache(warm)" and not cache_cold_seen:
                for group, rows in (("attack", attack_rows), ("benign", benign_rows)):
                    screen_all(
                        client,
                        rows,
                        layer="cache",
                        group=f"warmup-{group}",
                        cache_namespace=cache_namespace,
                    )

            namespace = cache_namespace if route == "cache" else None
            attacks = screen_all(
                client,
                attack_rows,
                layer=route,
                group="attack",
                cache_namespace=namespace,
            )
            benign = screen_all(
                client,
                benign_rows,
                layer=route,
                group="benign",
                cache_namespace=namespace,
            )
            rows = attacks + benign
            metrics = calculate_metrics(attacks, benign)
            _show_run(layer_name, report_split, attacks, benign, metrics, rows)

            if trace_out:
                if requested_layer == "all":
                    slug = layer_name.lower().replace("(", "-").replace(")", "")
                    trace_path = trace_out.with_name(
                        f"{trace_out.stem}-{report_split}-{slug}{trace_out.suffix}"
                    )
                else:
                    trace_path = trace_out
                write_trace(trace_path, rows)
            append_benchmark_row(layer_name, report_split, metrics)
            if layer_name == "Cache(cold)":
                cache_cold_seen = True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("dev", "test", "all"), default="test")
    parser.add_argument(
        "--layer",
        default="all",
        help="Layer to run: Regex, heuristics, llm, Cache(cold), Cache(warm), or all",
    )
    parser.add_argument(
        "--trace-out",
        type=Path,
        default=None,
        help="Write per-prompt verdict, score, reasons, and timing as JSONL",
    )
    args = parser.parse_args()
    main(split=args.split, layer=args.layer, trace_out=args.trace_out)
