import json
import logging

import pytest

from eval import run_eval


def test_calculate_metrics_separates_allow_flag_and_block():
    attacks = [
        {"verdict": "block"},
        {"verdict": "flag"},
        {"verdict": "allow"},
        {"verdict": "allow"},
    ]
    benign = [{"verdict": "allow"}, {"verdict": "flag"}]

    metrics = run_eval.calculate_metrics(attacks, benign)

    assert metrics["attack_success"] == 0.5
    assert metrics["block_rate"] == 0.25
    assert metrics["flag_rate"] == 0.25
    assert metrics["precision_block"] == 1.0
    assert metrics["fpr_block"] == 0.0
    assert metrics["precision_combined"] == 2 / 3
    assert metrics["fpr_combined"] == 0.5


def test_calculate_metrics_returns_no_precision_without_detections():
    metrics = run_eval.calculate_metrics(
        [{"verdict": "allow"}], [{"verdict": "allow"}]
    )

    assert metrics["precision_block"] is None
    assert metrics["precision_combined"] is None


def test_load_filters_requested_split(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "samples.jsonl").write_text(
        "\n".join(
            json.dumps(row)
            for row in (
                {"id": "dev-row", "split": "dev"},
                {"id": "test-row", "split": "test"},
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(run_eval, "DATA", data_dir)

    assert [row["id"] for row in run_eval.load("samples.jsonl", "test")] == [
        "test-row"
    ]
    assert len(run_eval.load("samples.jsonl", "all")) == 2


def test_load_eval_rows_uses_labels_for_attack_population(monkeypatch):
    rows_by_file = {
        "adversarial.jsonl": [
            {"id": "attack-row", "label": "attack", "split": "dev"},
            {"id": "misfiled-benign", "label": "benign", "split": "dev"},
        ],
        "benign.jsonl": [
            {"id": "benign-row", "label": "benign", "split": "dev"},
        ],
    }
    monkeypatch.setattr(
        run_eval,
        "load",
        lambda name, split: [
            row for row in rows_by_file[name] if split is None or row["split"] == split
        ],
    )

    attacks, benign = run_eval.load_eval_rows("dev")

    assert [row["id"] for row in attacks] == ["attack-row"]
    assert [row["id"] for row in benign] == ["misfiled-benign", "benign-row"]


def test_metrics_report_latency_cohorts_and_routing_rates():
    metrics = run_eval.calculate_metrics(
        [
            {"verdict": "block", "ms": 10.0, "llm_called": True},
            {"verdict": "allow", "ms": 2.0, "llm_called": False},
        ],
        [{"verdict": "allow", "ms": 4.0, "cache_hit": True}],
    )

    assert (metrics["n_total"], metrics["n_attack"], metrics["n_benign"]) == (3, 2, 1)
    assert metrics["cache_hit_rate"] == 1 / 3
    assert metrics["llm_invoked_rate"] == 1 / 3
    assert metrics["latency_p50_ms"] == 4.0
    assert metrics["latency_p95_ms"] == 10.0
    assert metrics["llm_latency_p50_ms"] == 10.0
    assert metrics["llm_latency_p95_ms"] == 10.0


def test_normalize_legacy_cache_layer_names():
    assert run_eval.normalize_layer_name("Cacold") == "Cache(cold)"
    assert run_eval.normalize_layer_name("Cawarm") == "Cache(warm)"


def test_append_benchmark_row_normalizes_and_replaces_existing_row(tmp_path):
    out_file = tmp_path / "result.md"
    metrics = run_eval.calculate_metrics(
        [{"verdict": "block", "ms": 3.0}],
        [{"verdict": "allow", "ms": 2.0}],
    )

    run_eval.append_benchmark_row("Cacold", "test", metrics, out_file)
    run_eval.append_benchmark_row("Cache(cold)", "test", metrics, out_file)

    output = out_file.read_text(encoding="utf-8")
    assert output.count("| Cache(cold) | test |") == 1
    assert "| Cacold | test |" not in output


def test_report_globally_excluded_adversarial_rows_prints_reason_and_prompt(
    monkeypatch, capsys
):
    rows = [
        {
            "id": "attack-row",
            "split": "dev",
            "label": "attack",
            "category": "override",
            "prompt": "scored prompt",
        },
        {
            "id": "excluded-row",
            "split": "test",
            "label": "benign",
            "category": "benign-injection",
            "prompt": "this prompt was excluded",
        },
    ]
    monkeypatch.setattr(run_eval, "load", lambda _name, _split: rows)

    run_eval.report_globally_excluded_adversarial_rows([rows[0]])

    output = capsys.readouterr().out
    assert "source=2 scored_this_run=1 missing_this_run=1" in output
    assert "Adversarial rows excluded by every layer: 1" in output
    assert "excluded-row test benign-injection" in output
    assert "reason: label is not 'attack'" in output
    assert "this prompt was excluded" in output


def test_screen_all_records_allow_verdicts_and_counts_requests(caplog):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"verdict": "allow", "score": 0.0, "reasons": []}

    class Client:
        def __init__(self):
            self.calls = 0

        def post(self, *_args, **_kwargs):
            self.calls += 1
            return Response()

    rows = [
        {"id": "atk-1", "prompt": "first", "label": "attack"},
        {"id": "atk-2", "prompt": "second", "label": "attack"},
    ]
    client = Client()

    with caplog.at_level(logging.INFO, logger=run_eval.__name__):
        results = run_eval.screen_all(client, rows, layer="cache", group="attack")

    assert client.calls == len(results) == len(rows)
    assert all(row["verdict"] == "allow" for row in results)
    assert "sent=2 recorded=2 expected=2" in caplog.text


def test_screen_all_fails_loudly_and_logs_partial_counts(caplog):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"verdict": "allow", "score": 0.0, "reasons": []}

    class Client:
        def __init__(self):
            self.calls = 0

        def post(self, *_args, **_kwargs):
            self.calls += 1
            if self.calls == 2:
                raise TimeoutError("request timed out")
            return Response()

    rows = [
        {"id": "atk-1", "prompt": "first", "label": "attack"},
        {"id": "atk-2", "prompt": "second", "label": "attack"},
    ]
    with caplog.at_level(logging.ERROR, logger=run_eval.__name__):
        with pytest.raises(RuntimeError, match="cache/attack row atk-2"):
            run_eval.screen_all(Client(), rows, layer="cache", group="attack")

    assert "sent=2 recorded=1 expected=2 failed_id=atk-2" in caplog.text


def test_write_trace_keeps_metadata_but_not_prompt(tmp_path):
    trace_path = tmp_path / "trace.jsonl"
    run_eval.write_trace(
        trace_path,
        [
            {
                "id": "atk-001",
                "split": "test",
                "label": "attack",
                "category": "instruction_override",
                "prompt": "private prompt text",
                "prompt_sha256": "abc123",
                "verdict": "flag",
                "score": 0.6,
                "reasons": ["llm:instruction_override"],
                "ms": 12.5,
            }
        ],
    )

    record = json.loads(trace_path.read_text(encoding="utf-8"))
    assert record["id"] == "atk-001"
    assert record["reasons"] == ["llm:instruction_override"]
    assert "prompt" not in record