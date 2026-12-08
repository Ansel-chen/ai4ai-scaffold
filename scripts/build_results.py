#!/usr/bin/env python3
"""Build the compact, machine-readable result tables shipped with this repository.

The numbers are taken from the audited result files under ``reports/data/`` and
from the prose tables in the frozen reports.  This script does not run models
and does not read the withheld raw run directories.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports" / "data"
RESULTS = ROOT / "results"

BENCHMARKS = ("BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM")


def load(name: str) -> dict:
    return json.loads((REPORTS / name).read_text())


def write_json(name: str, value) -> None:
    (RESULTS / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def final_results() -> dict:
    analysis = load("final-seven-analysis.json")
    checks = analysis["checks"]

    # Per-dataset Content from the frozen final report (Table 1).  Macro values
    # are loaded from the audited analysis file to avoid rounding drift.
    content_by_dataset = {
        "qwen27_direct": {"BigToM": 0.9158, "Hi-ToM": 0.6825, "MMToM-QA": 0.5351, "MuMA-ToM": 0.6070},
        "deepseek_direct": {"BigToM": 0.8368, "Hi-ToM": 0.7623, "MMToM-QA": 0.4579, "MuMA-ToM": 0.7006},
        "qwen_direct": {"BigToM": 0.7667, "Hi-ToM": 0.4307, "MMToM-QA": 0.5351, "MuMA-ToM": 0.7006},
        "student_direct": {"BigToM": 0.6693, "Hi-ToM": 0.4553, "MMToM-QA": 0.4035, "MuMA-ToM": 0.3415},
        "qwen_scaffold": {"BigToM": 0.8158, "Hi-ToM": 0.3044, "MMToM-QA": 0.4123, "MuMA-ToM": 0.4164},
        "qwen27_scaffold": {"BigToM": 0.6605, "Hi-ToM": 0.4553, "MMToM-QA": 0.5368, "MuMA-ToM": 0.4129},
        "deepseek_scaffold": {"BigToM": 0.8737, "Hi-ToM": 0.8456, "MMToM-QA": 0.8912, "MuMA-ToM": 0.8409},
    }
    labels = {
        "student_direct": ("2B direct (Vanilla)", "none", "Qwen3.5-2B", None),
        "qwen_direct": ("9B direct", "none", "Qwen3.5-9B-AWQ", None),
        "qwen27_direct": ("27B direct", "none", "qwen3.5-27b (API)", None),
        "deepseek_direct": ("DeepSeek direct", "none", "deepseek-flash (API)", None),
        "qwen_scaffold": ("9B scaffold -> 2B", "qwen9b", "Qwen3.5-2B", 3),
        "qwen27_scaffold": ("27B scaffold -> 2B", "qwen27", "Qwen3.5-2B", 3),
        "deepseek_scaffold": ("DeepSeek scaffold system", "deepseek", "Qwen3.5-2B", 3),
    }

    conditions = []
    for key in ("student_direct", "qwen_direct", "qwen27_direct", "deepseek_direct",
                "qwen_scaffold", "qwen27_scaffold", "deepseek_scaffold"):
        check = checks[key]
        macro = check["macro"]
        label, builder, answerer, selected_round = labels[key]
        n = check["n"]
        no_calls = check["no_call_questions"]
        caps = sum(check["caps_by_dataset"].values())
        conditions.append({
            "id": key,
            "label": label,
            "builder": builder,
            "answerer": answerer,
            "selected_round": selected_round,
            "n": n,
            "content_macro": round(macro["content"], 6),
            "strict_macro": round(macro["strict"], 6),
            "format_macro": round(macro["format"], 6),
            "content_by_dataset": content_by_dataset[key],
            "student_calls": check["actual_calls"],
            "no_student_call_questions": no_calls,
            "no_student_call_fraction": round(no_calls / n, 6),
            "output_limit_hits": caps,
            "output_limit_hits_by_dataset": check["caps_by_dataset"],
            "candidate_execution_error_rows": check["candidate_execution_error_rows"],
            "predictions_sha256": check["predictions_sha256"],
        })

    paired = []
    for key in ("qwen_scaffold", "qwen27_scaffold", "deepseek_scaffold"):
        pair = analysis["pairs"][f"student_direct__{key}__content"]
        paired.append({
            "candidate": key,
            "baseline": "student_direct",
            "metric": "Content",
            "counts": pair["counts"],
            "by_dataset": pair.get("by_dataset"),
            "macro_delta_pp": round(pair["macro_delta_pp"], 6),
            "macro_ci95_pp": [round(x, 6) for x in pair["macro_ci95_pp"]],
            "bootstrap": pair.get("bootstrap"),
        })

    direct_pair = analysis["pairs"]["deepseek_direct__qwen27_direct__content"]
    strict_pair = analysis["pairs"]["deepseek_direct__qwen27_direct__strict"]
    return {
        "experiment": "frozen seven-condition development test",
        "run": analysis["run"],
        "date": "2026-11-10 (Asia/Shanghai)",
        "split": "development-test (called 'hidden' in the harness)",
        "n": 3705,
        "benchmark_n": {"BigToM": 1140, "Hi-ToM": 1140, "MMToM-QA": 570, "MuMA-ToM": 855},
        "primary_metric": "Content macro: unweighted mean of four benchmark accuracies",
        "secondary_metrics": ["Strict macro", "Format macro", "paired rescued/regressed counts", "Student calls", "output-limit hits"],
        "conditions": conditions,
        "paired_vs_2b_direct": paired,
        "direct_27b_vs_deepseek": {
            "content": {
                "macro_delta_pp": round(direct_pair["macro_delta_pp"], 6),
                "macro_ci95_pp": [round(x, 6) for x in direct_pair["macro_ci95_pp"]],
                "counts": direct_pair["counts"],
            },
            "strict": {
                "macro_delta_pp": round(strict_pair["macro_delta_pp"], 6),
                "macro_ci95_pp": [round(x, 6) for x in strict_pair["macro_ci95_pp"]],
                "counts": strict_pair["counts"],
            },
        },
        "claim": analysis["claim"],
        "source": "reports/2026-11-10-frozen-seven-condition-test.md; reports/data/final-seven-analysis.json",
    }


def ablation() -> dict:
    analysis = load("prompt-ablation-analysis.json")
    hidden = analysis["summaries"]["hidden"]
    conditions = []
    for name, label in (("U-A", "Unified prompt + analysis output"),
                        ("U-D", "Unified prompt + answer only"),
                        ("R-A", "Dataset-routed prompt + analysis output"),
                        ("R-D", "Dataset-routed prompt + answer only")):
        ds = hidden[name]
        n = sum(ds[b]["n"] for b in BENCHMARKS)
        content = sum(ds[b]["content"] for b in BENCHMARKS) / len(BENCHMARKS)
        strict = sum(ds[b]["strict"] for b in BENCHMARKS) / len(BENCHMARKS)
        fmt = sum(ds[b]["format"] for b in BENCHMARKS) / len(BENCHMARKS)
        conditions.append({
            "id": name,
            "label": label,
            "n": n,
            "content_macro": round(content, 6),
            "strict_macro": round(strict, 6),
            "format_macro": round(fmt, 6),
            "content_by_dataset": {b: round(ds[b]["content"], 6) for b in BENCHMARKS},
            "output_limit_hits": sum(ds[b]["caps"] for b in BENCHMARKS),
            "output_tokens": sum(ds[b]["output_tokens"] for b in BENCHMARKS),
            "median_output_tokens_by_dataset": {b: ds[b]["median_output_tokens"] for b in BENCHMARKS},
            "output_le_8": sum(ds[b]["output_le_8"] for b in BENCHMARKS),
        })
    contrasts = {}
    for key, value in analysis["contrasts"]["content"]["macro"].items():
        contrasts[key] = {
            "estimate_pp": round(value["estimate_pp"], 6),
            "ci95_pp": [round(x, 6) for x in value["ci95_pp"]],
        }
    return {
        "experiment": "2x2 human-controlled prompt ablation",
        "run_chain": "prompt-ablation-20261029-01 -> prompt-ablation-resume-20261101-01 -> prompt-ablation-resume-20261102-01",
        "date": "2026-11-02 (Asia/Shanghai)",
        "split": "development-test",
        "n_per_condition": 3705,
        "validation_n": 195,
        "total_valid_calls": analysis["state"]["completed_calls"],
        "conditions": conditions,
        "content_macro_contrasts": contrasts,
        "authorship": "Human-controlled recombination of frozen prompt texts; not an independent Builder artifact.",
        "source": "reports/2026-11-02-prompt-ablation-2x2.md; reports/data/prompt-ablation-analysis.json",
    }


def validation() -> dict:
    analysis = load("eight-validation-analysis.json")
    data = analysis["conditions"]
    order = ("student_direct", "qwen_direct", "qwen27_direct", "deepseek_direct",
             "self_scaffold", "qwen_scaffold", "qwen27_scaffold", "deepseek_scaffold")
    labels = {
        "student_direct": "2B direct",
        "qwen_direct": "9B direct",
        "qwen27_direct": "27B direct",
        "deepseek_direct": "DeepSeek direct",
        "self_scaffold": "2B self-builder -> 2B",
        "qwen_scaffold": "9B scaffold -> 2B",
        "qwen27_scaffold": "27B scaffold -> 2B",
        "deepseek_scaffold": "DeepSeek scaffold system",
    }
    conditions = []
    for key in order:
        item = data[key]
        if item.get("status") != "completed":
            conditions.append({
                "id": key, "label": labels[key], "status": item.get("status"),
                "error": item.get("error"), "actual_rounds": item.get("actual_rounds"),
                "failed_rounds": item.get("failed_rounds"),
                "unaccepted_raw_selection": item.get("unaccepted_raw_selection"),
            })
            continue
        ds = item["summary"]["datasets"]
        content = sum(ds[b]["content"] for b in BENCHMARKS) / len(BENCHMARKS)
        strict = sum(ds[b]["strict"] for b in BENCHMARKS) / len(BENCHMARKS)
        fmt = sum(ds[b]["format"] for b in BENCHMARKS) / len(BENCHMARKS)
        conditions.append({
            "id": key,
            "label": labels[key],
            "status": "completed",
            "n": 195,
            "content_macro": round(content, 6),
            "strict_macro": round(strict, 6),
            "format_macro": round(fmt, 6),
            "content_by_dataset": {b: round(ds[b]["content"], 6) for b in BENCHMARKS},
            "student_calls": item.get("actual_calls"),
            "no_student_call_questions": item.get("no_calls"),
            "output_limit_hits": (sum(item["output_caps"].values())
                                  if isinstance(item.get("output_caps"), dict)
                                  else int(item.get("output_caps") or 0)),
            "selected_round": (item.get("selection") or {}).get("run"),
            "builder_run": item.get("builder_run"),
            "source_hash": item.get("source_hash"),
        })
    return {
        "experiment": "eight-condition 195-item validation screen",
        "date": "2026-11-02",
        "split": "validation (195 items; used for Builder feedback and selection)",
        "n": 195,
        "benchmark_n": {"BigToM": 60, "Hi-ToM": 60, "MMToM-QA": 30, "MuMA-ToM": 45},
        "conditions": conditions,
        "paired_strict_changes": {
            "qwen_scaffold": {"still_correct": 54, "rescued": 47, "regressed": 27, "both_wrong": 67, "macro_delta_pp": 9.86},
            "qwen27_scaffold": {"still_correct": 67, "rescued": 37, "regressed": 14, "both_wrong": 77, "macro_delta_pp": 13.61},
            "deepseek_scaffold": {"still_correct": 72, "rescued": 107, "regressed": 9, "both_wrong": 7, "macro_delta_pp": 52.64},
        },
        "claim": analysis["claim"],
        "source": "reports/2026-11-02-eight-condition-validation.md; reports/data/eight-validation-analysis.json",
    }


def earlier_4k() -> dict:
    conditions = [
        {"id": "student_direct", "label": "2B direct", "n": 3705, "strict_macro": 0.4640, "content_macro": 0.4640, "format_macro": 1.0, "output_limit_hits": 0},
        {"id": "qwen_direct", "label": "9B direct", "n": 3705, "strict_macro": 0.5597, "content_macro": 0.6098, "format_macro": 0.8588, "output_limit_hits": 205},
        {"id": "deepseek_direct", "label": "DeepSeek direct", "n": 3705, "strict_macro": 0.6454, "content_macro": 0.6853, "format_macro": 0.9382, "output_limit_hits": 2},
        {"id": "qwen_scaffold", "label": "9B scaffold -> 2B", "n": 3705, "strict_macro": 0.5034, "content_macro": 0.5042, "format_macro": 0.9298, "output_limit_hits": 346},
        {"id": "deepseek_scaffold", "label": "DeepSeek scaffold system", "n": 3705, "strict_macro": 0.8649, "content_macro": 0.8649, "format_macro": 1.0, "output_limit_hits": 0},
    ]
    per_dataset_strict = {
        "student_direct": {"BigToM": 0.6649, "Hi-ToM": 0.4518, "MMToM-QA": 0.4000, "MuMA-ToM": 0.3392},
        "qwen_direct": {"BigToM": 0.6070, "Hi-ToM": 0.4202, "MMToM-QA": 0.5228, "MuMA-ToM": 0.6889},
        "deepseek_direct": {"BigToM": 0.8351, "Hi-ToM": 0.6254, "MMToM-QA": 0.4404, "MuMA-ToM": 0.6807},
        "qwen_scaffold": {"BigToM": 0.7553, "Hi-ToM": 0.3746, "MMToM-QA": 0.4895, "MuMA-ToM": 0.3942},
        "deepseek_scaffold": {"BigToM": 0.8482, "Hi-ToM": 0.7956, "MMToM-QA": 0.9000, "MuMA-ToM": 0.9158},
    }
    for item in conditions:
        item["strict_by_dataset"] = per_dataset_strict[item["id"]]
    return {
        "experiment": "five-condition 4K-budget campaign",
        "date": "2026-10-21/22",
        "split": "development-test",
        "n": 3705,
        "conditions": conditions,
        "notes": [
            "Both scaffold rows were selected on the 195-item validation set under the earlier 2K answer budget and then re-evaluated on 3705 items with 4K answers; they are fixed-source configuration diagnostics, not fresh 4K Builder replications.",
            "The 9B and DeepSeek direct rows were measured in this campaign. The 2B row differs slightly from the final seven-condition run (46.40 vs 46.74) because of cross-batch execution differences.",
            "DeepSeek scaffold used no Student call on 3394/3705 items; the score is a program-system score, not 2B capability.",
        ],
        "source": "reports/2026-10-21-five-groups-4k.md",
    }


def followups() -> dict:
    return {
        "scope": "Follow-up method comparisons run in a separate local GEPA working tree; documented here for research lineage, not shipped as part of this harness.",
        "date_range": "2026-11-11 to 2026-12-03",
        "data": "146 search-train / 48 validation / 1 isolation item, plus the 3705-item development test; all observed, not blind.",
        "gepa_prompt": {
            "baseline_content_percent": 46.747,
            "seeds": [261201, 261202, 261203],
            "pareto_content_percent": [45.665, 48.282, 48.399],
            "pareto_mean_percent": 47.449,
            "current_best_content_percent": [46.827, 46.338, 47.493],
            "current_best_mean_percent": 46.886,
            "npo_content_percent": [47.763, 49.020, 47.208],
            "npo_mean_percent": 47.997,
        },
        "selector_ablation": {
            "current_best_minus_pareto_mean_pp": -0.563,
            "range_pp": [-1.944, 1.162],
            "positive_seeds": 1,
            "seed_count": 3,
            "metric": "four-benchmark equal-weight Content macro on 3705 items",
        },
        "gepa_code": {
            "run": "gepa-code-qwen27-s261201-finaldev-resume4-20261203",
            "n": 3705,
            "content_macro_percent": 46.41,
            "strict_macro_percent": 46.18,
            "format_macro_percent": 81.37,
            "student_calls": 3705,
            "complete_responses": 3702,
            "failed_or_interrupted_responses": 3,
            "output_limit_hits": 670,
            "candidate_sha256": "f59bb28a065287cc56613313953676f839ad68efb7de14987b6720496329fe59",
            "note": "No paired Vanilla baseline was run on the same 3705 items for this candidate; it cannot be claimed as an improvement over Vanilla.",
        },
        "sources": [
            "reports/2026-11-30-selector-ablation.md",
            "reports/2026-12-03-gepa-code-finaldev.md",
            "reports/2026-11-30-followup-roadmap.md",
        ],
    }


def registry() -> dict:
    return {
        "schema_version": "1.0",
        "generated_from": "audited local reports; see each entry's sources",
        "experiments": [
            {
                "id": "data-v3-construction",
                "date": "2026-10-09/10",
                "kind": "data",
                "status": "completed",
                "question": "Build a fixed 195-validation / 3705-development split for four ToM benchmarks with reproducible provenance.",
                "n": 3900,
                "conditions": 1,
                "headline": "195 validation + 3705 development items; BigToM 1200, Hi-ToM 1200, MMToM-QA 600, MuMA-ToM 900.",
                "canonical": False,
                "sources": ["data/QUALITY.md", "data/v3/manifest.json"],
            },
            {
                "id": "five-groups-4k-20261021",
                "date": "2026-10-21/22",
                "kind": "main",
                "status": "completed",
                "question": "At a uniform 4K answer budget, how do four direct models and two Builder-written scaffolds compare?",
                "n": 3705,
                "conditions": 5,
                "headline": "2B 46.40, 9B 55.97, DeepSeek 64.54, 9B scaffold 50.34, DeepSeek scaffold 86.49 (Strict macro).",
                "canonical": False,
                "sources": ["reports/2026-10-21-five-groups-4k.md"],
            },
            {
                "id": "self-scaffold-20261029-01",
                "date": "2026-10-29",
                "kind": "main",
                "status": "failed",
                "question": "Can the frozen 2B model build a scaffold for itself?",
                "n": 3705,
                "conditions": 1,
                "headline": "All three candidate rounds failed Qwen Code tool-call protection; the model's raw selection was rejected and Vanilla was retained. Not a successful self-build.",
                "canonical": False,
                "sources": ["reports/2026-10-29-six-groups-4k.md"],
            },
            {
                "id": "dataset-routing-4k-20261029-01",
                "date": "2026-10-29",
                "kind": "main",
                "status": "completed",
                "question": "Does an explicit dataset-routing hint change what three Builders produce at 4K?",
                "n": 3705,
                "conditions": 3,
                "headline": "9B 47.07, DeepSeek system 86.02, 2B self-builder failed and retained Vanilla (46.64). The 9B result did not reproduce the earlier 50.34.",
                "canonical": False,
                "sources": ["reports/2026-10-29-dataset-routing-4k.md"],
            },
            {
                "id": "prompt-ablation-20261029-01",
                "date": "2026-10-29 to 2026-11-02",
                "kind": "diagnostic",
                "status": "completed",
                "question": "How do two prompt-level factors (unified vs dataset-routed task steps; analysis output vs answer only) interact?",
                "n": 3705,
                "conditions": 4,
                "headline": "Content macro: U-A 49.05, U-D 47.57, R-A 42.33, R-D 47.20. Strong interaction: analysis helps the unified prompt on BigToM but hurts Hi-ToM under 4K.",
                "canonical": False,
                "sources": ["reports/2026-11-02-prompt-ablation-2x2.md"],
            },
            {
                "id": "paired-validation-20261102",
                "date": "2026-11-02",
                "kind": "validation-screen",
                "status": "completed-with-one-failure",
                "question": "Screen eight conditions on the 195-item validation set after adding paired rescue/harm feedback.",
                "n": 195,
                "conditions": 8,
                "headline": "Seven valid rows; 2B self-builder failed. DeepSeek scaffold 92.78 Strict, 27B scaffold 53.75, 9B scaffold 50.00, 27B direct 67.36, DeepSeek direct 60.56, 9B direct 52.36, 2B direct 40.14.",
                "canonical": False,
                "sources": ["reports/2026-11-02-eight-condition-validation.md"],
            },
            {
                "id": "frozen-test-20261103-01",
                "final_run": "frozen-test-resume-20261110-01",
                "date": "2026-11-03 to 2026-11-10",
                "kind": "main",
                "status": "completed",
                "question": "Freeze the seven selected conditions and evaluate all 3705 development items under one protocol.",
                "n": 3705,
                "conditions": 7,
                "headline": "2B 46.74, 9B 60.83, 27B 68.51, DeepSeek 68.94; 9B scaffold 48.72, 27B scaffold 51.64, DeepSeek system 86.29 (Content macro).",
                "canonical": True,
                "sources": ["reports/2026-11-10-frozen-seven-condition-test.md", "reports/data/final-seven-analysis.json"],
            },
            {
                "id": "gepa-prompt-20261111",
                "date": "2026-11-11 to 2026-11-26",
                "kind": "follow-up",
                "status": "completed",
                "question": "Can official GEPA optimize a single prompt for 27B -> 2B on the same ToM tasks?",
                "n": 3705,
                "conditions": 3,
                "headline": "Three GEPA seeds: 45.67, 48.28, 48.40 Content (mean 47.45) vs 46.75 seed baseline; NPO control mean 48.00.",
                "canonical": False,
                "sources": ["reports/2026-11-30-selector-ablation.md", "reports/2026-11-30-followup-roadmap.md"],
            },
            {
                "id": "selector-ablation-20261130",
                "date": "2026-11-30",
                "kind": "follow-up",
                "status": "completed",
                "question": "Does GEPA's instance-Pareto parent selection beat current_best selection at matched budget?",
                "n": 3705,
                "conditions": 2,
                "headline": "Pareto mean 47.449 vs current_best 46.886; current_best minus Pareto -0.56 pp, positive in 1/3 seeds.",
                "canonical": False,
                "sources": ["reports/2026-11-30-selector-ablation.md"],
            },
            {
                "id": "gepa-code-20261203",
                "date": "2026-12-01/03",
                "kind": "follow-up",
                "status": "completed",
                "question": "Can the official GEPA library optimize a Python scaffold artifact under the one-Student-call contract?",
                "n": 3705,
                "conditions": 1,
                "headline": "Selected candidate Content 46.41, Strict 46.18, Format 81.37; 3 interrupted Student calls; 670/3705 output-limit hits. No paired Vanilla baseline.",
                "canonical": False,
                "sources": ["reports/2026-12-03-gepa-code-finaldev.md"],
            },
        ],
    }


def csv_export(final: dict) -> None:
    path = RESULTS / "final-seven-conditions.csv"
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["condition", "builder", "answerer", "n", "BigToM", "Hi-ToM",
                         "MMToM-QA", "MuMA-ToM", "content_macro", "strict_macro",
                         "format_macro", "student_calls", "no_student_call_questions",
                         "output_limit_hits"])
        for c in final["conditions"]:
            writer.writerow([
                c["id"], c["builder"], c["answerer"], c["n"],
                c["content_by_dataset"]["BigToM"], c["content_by_dataset"]["Hi-ToM"],
                c["content_by_dataset"]["MMToM-QA"], c["content_by_dataset"]["MuMA-ToM"],
                c["content_macro"], c["strict_macro"], c["format_macro"],
                c["student_calls"], c["no_student_call_questions"], c["output_limit_hits"],
            ])


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    final = final_results()
    write_json("final-seven-conditions.json", final)
    write_json("prompt-ablation-2x2.json", ablation())
    write_json("eight-condition-validation.json", validation())
    write_json("earlier-4k-five-groups.json", earlier_4k())
    write_json("followups-gepa-npo.json", followups())
    reg = registry()
    write_json("registry.json", reg)
    (ROOT / "experiments").mkdir(exist_ok=True)
    (ROOT / "experiments" / "registry.json").write_text(
        json.dumps(reg, ensure_ascii=False, indent=2) + "\n")
    csv_export(final)
    print("wrote", len(list(RESULTS.glob('*'))), "result files")


if __name__ == "__main__":
    main()
