"""Run Poseidon evaluation cases with no model calls unless requested."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

from app.evals.core import evaluate_case, summary


def read_cases(path: Path) -> list[dict]:
    cases = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        case = json.loads(line)
        if not isinstance(case, dict) or not isinstance(case.get("id"), str) or case["id"] in seen:
            raise ValueError(f"{path}:{line_number}: each case needs a unique string id")
        if not isinstance(case.get("expected"), dict):
            raise ValueError(f"{path}:{line_number}: expected must be an object")
        seen.add(case["id"])
        cases.append(case)
    if not cases:
        raise ValueError("No cases found")
    return cases


def _capture_metadata(case: dict) -> dict:
    kind = case.get("capture_kind", "unclassified")
    if kind not in ("synthetic", "local-model", "unclassified"):
        raise ValueError(f"{case['id']}: invalid capture_kind")
    measurement = case.get("measurement")
    if measurement is not None and not isinstance(measurement, dict):
        raise ValueError(f"{case['id']}: measurement must be an object")
    if kind == "local-model":
        if not measurement or not isinstance(measurement.get("model"), str) or not measurement["model"].strip():
            raise ValueError(f"{case['id']}: local-model captures need an observed model")
        for field in ("elapsed_ms", "model_calls", "tool_calls", "provider_tokens"):
            value = measurement.get(field)
            number_type = (int, float) if field == "elapsed_ms" else (int,)
            if field == "provider_tokens" and value is None:
                continue
            if type(value) not in number_type or not 0 <= value < float("inf"):
                raise ValueError(f"{case['id']}: invalid measurement {field}")
    evidence = case.get("evidence_ids")
    if evidence is not None and (not isinstance(evidence, list) or any(not isinstance(item, str) for item in evidence)):
        raise ValueError(f"{case['id']}: evidence_ids must be a list of strings")
    return {"capture_kind": kind, "measurement": measurement,
            "evidence_ids": sorted(set(evidence)) if evidence is not None else None}


def _paired_results(cases: list[dict], results: list[dict]) -> list[dict]:
    pairs = {}
    for case, result in zip(cases, results):
        pair_id = case.get("pair_id")
        if not pair_id:
            continue
        if not isinstance(pair_id, str):
            raise ValueError(f"{case['id']}: pair_id must be a string")
        pair = pairs.setdefault(pair_id, {})
        mode = result["mode"]
        if mode in pair:
            raise ValueError(f"{pair_id}: duplicate {mode} case")
        pair[mode] = (case, result)
    comparisons = []
    for pair_id, pair in pairs.items():
        if pair.keys() != {"direct", "team"}:
            raise ValueError(f"{pair_id}: comparison needs both modes")
        direct_case, direct = pair["direct"]
        team_case, team = pair["team"]
        matches = (
            direct["capture_kind"] == team["capture_kind"] == "local-model"
            and direct_case["input"] == team_case["input"]
            and direct["measurement"]["model"] == team["measurement"]["model"]
            and direct["evidence_ids"] is not None
            and direct["evidence_ids"] == team["evidence_ids"]
        )
        comparisons.append({
            "pair_id": pair_id,
            "comparable": matches,
            "direct": direct["id"],
            "team": team["id"],
            "team_minus_direct_ms": (
                team["measurement"]["elapsed_ms"] - direct["measurement"]["elapsed_ms"] if matches else None
            ),
        })
    return comparisons


async def run(path: Path, *, live_brain: bool = False, judge: bool = False,
              allow_remote_judge: bool = False, output: Path | None = None) -> dict:
    cases = read_cases(path)
    modes = {"direct", "team"}
    orchestration = any(case.get("mode") in modes for case in cases)
    if orchestration and any(
        case.get("mode") not in modes or not str(case.get("reviewer") or "").strip() for case in cases
    ):
        raise ValueError("Record a direct or team mode and a human reviewer for every orchestration case.")
    results = []
    for case in cases:
        started = time.perf_counter()
        actual = case.get("actual")
        if live_brain and case.get("kind") == "brain":
            from app.brain.service import BrainService
            from app.config import settings
            actual = await BrainService(settings.brain_vault_path, settings.poseidon_db_path).query("local_owner", case["input"])
        if actual is None:
            raise ValueError(f"{case['id']}: no recorded actual response; supply one or use --live-brain for Brain cases")
        result = evaluate_case(case, actual)
        result["run_ms"] = round((time.perf_counter() - started) * 1000, 2) if live_brain and case.get("kind") == "brain" else None
        if orchestration:
            result["mode"] = case["mode"]
            result.update(_capture_metadata(case))
        if judge:
            from app.evals.judge import judge_case
            result["judge"] = await judge_case(case, actual, allow_remote=allow_remote_judge)
        results.append(result)
    report = {"summary": summary(results), "results": results,
              "mode": "live-brain" if live_brain else "recorded",
              "judge_enabled": judge}
    if orchestration:
        report["captures"] = {
            kind: {
                mode: summary([result for result in results if
                               result["capture_kind"] == kind and result["mode"] == mode])
                for mode in ("direct", "team")
            }
            for kind in sorted({result["capture_kind"] for result in results})
        }
        report["comparisons"] = _paired_results(cases, results)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate reviewed Poseidon responses")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--live-brain", action="store_true", help="Query the configured Brain vault; may log queries")
    parser.add_argument("--judge", action="store_true", help="Use Poseidon's configured model to score answers")
    parser.add_argument("--allow-remote-judge", action="store_true", help="Permit case data to reach a remote judge")
    parser.add_argument("--output", type=Path, help="Write a JSON report")
    args = parser.parse_args()
    try:
        report = asyncio.run(run(args.dataset, live_brain=args.live_brain, judge=args.judge,
                                 allow_remote_judge=args.allow_remote_judge, output=args.output))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        parser.exit(2, f"Evaluation failed: {exc}\n")
    print(json.dumps(report["summary"], indent=2))
    for result in report["results"]:
        print(f"{'PASS' if result['passed'] else 'FAIL'} {result['id']}")
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
