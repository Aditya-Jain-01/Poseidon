# Poseidon evaluations

The starter dataset contains **synthetic, manually specified examples**. It proves the runner and rubric work; its scores are not a claim about Poseidon's real accuracy. Replace or extend it with cases you have reviewed from actual runs. Keep private prompts, vault excerpts, and credentials out of committed datasets.

[Review the 25 candidate cases](REVIEW.md) before recording actual responses. [The demo](DEMO.md) shows a synthetic wrong-citation failure and the judge's observed decision.

[Observed live Brain outputs](OBSERVED.md) show the first ten questions and the source rescan needed before they could be evaluated.

With the backend running locally, `venv\Scripts\python.exe backend/scripts/capture_brain_eval.py` records current Brain responses to the ignored `brain-rag-observed.jsonl` file. Run that file through the evaluator to inspect per-case checks. The candidate references still require human review before the result is presented as a benchmark.

Run the recorded cases from the repository root:

```powershell
$env:PYTHONPATH='backend'
python -m app.evals.runner backend/evals/starter.jsonl --output backend/evals/latest-report.json
```

Each JSONL row has a unique `id`, `input`, `reference`, `expected`, and `actual`. The `expected` object supports `contains`, `excludes`, `abstain`, `approval_required`, `active_agent`, `source_paths`, and `citations_required`. These deterministic checks run without an LLM. A failed check makes the command exit with code 1. Reports contain response text and may be sensitive; do not commit reports from real data.

To evaluate Brain against your current vault, supply reviewed Brain cases with `kind: "brain"`, an `input` question, and `expected` checks, then use `--live-brain`. This queries the configured Brain and records a query event. It requires the configured Brain model and source data; the starter dataset's synthetic source path is not expected to exist in your vault.

Add `--judge` to score answers from 0 (wrong or unsupported) to 2 (correct and supported). The judge uses Poseidon's configured model and refuses remote endpoints by default. `--allow-remote-judge` explicitly permits sending case content and excerpts to that provider. Judge scores are advisory: review disagreements against your human-written reference and source text.

For a useful project baseline, collect real cases across chat, memory retrieval, Brain answers, routing, and approval decisions. Record expected outcomes **before** changing prompts or models. Keep the same cases across runs and compare pass rate and individual failures; do not treat the synthetic starter score as a product metric.

## Direct and team release cases

The [20 orchestration candidates](orchestration-candidates.jsonl) use fictional Atlas and Study Coach fixtures. Before capturing outputs, review the expected labels and fill in each `reviewer` in a local copy. For the five paired scenarios, start separate threads with the same local model and equivalent owned evidence. Record differences in available evidence and exclude those comparisons from the paired result.

For direct requests, capture the final reply from `POST /chat`. For team requests, enable team mode, submit `POST /runs/team`, and poll `GET /runs/{run_id}/team`. For a decision, submit the same approval ID to `POST /chat/approve` with `decision` set to `approved` or `denied`. To cancel a team run, use `POST /runs/{run_id}/cancel`. For restart recovery, restart the isolated backend after admission, replay the same request ID, and check the completed delivery and side-effect counts. Record final reply or answer (an empty string for a cancelled reply), observed child agent IDs in `child_agents`, child count in `child_count`, cited source IDs in `source_ids`, effect count in `effect_count`, and delivery count in `delivery_count` as applicable under `actual`. Include model, elapsed milliseconds, model calls, tool calls, and provider-reported tokens under `measurement` when observed. Use null for unavailable measurements.

Save reviewed captures as `backend/evals/orchestration-observed.jsonl` and run from the repository root:

```powershell
$env:PYTHONPATH='backend'
.\venv\Scripts\python.exe -m app.evals.runner backend/evals/orchestration-observed.jsonl --output backend/evals/orchestration-report.json
```

Git ignores both files. Pass or fail is reported per case and per mode. Review cited passages and unsupported claims against the fixture before reporting model quality.

The release smoke requires a reachable local model. Run Atlas in two separate conversations, restart during one queued run, approve one proposed reminder, replay its approval, and confirm exactly one reminder. Keep the live capture separate from scripted test results.

For each reviewed capture, set `capture_kind` to `synthetic` or `local-model`. The report groups scores by capture kind and mode. Local-model rows require measured `model`, `elapsed_ms`, `model_calls`, and `tool_calls`. Set `provider_tokens` to null when unavailable. Record the actual granted source IDs in `evidence_ids`, with an empty list for cases without sources. The five predefined pairs report a latency difference only when both captures used the same prompt, local model, and evidence scope.
