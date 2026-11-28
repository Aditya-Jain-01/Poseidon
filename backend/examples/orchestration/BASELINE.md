# Step 0 baseline — 28 November 2026

Status: partial. The reproducible fixture and current-path checks are ready. A live single-agent response and latency measurement are pending because no local Ollama server was reachable at `127.0.0.1:11434` during this run.

## Current request path

1. `agents/router.py` resolves an explicit agent, directive, mention, routing signal or default agent.
2. `runtime/graph.py::_initial_state` asks `memory_engine.hydrate_context` for existing context and builds one `AgentState` with one `active_agent`.
3. The graph calls `qa_agent.call` for that agent. It exposes only schemas returned by `ToolAccess.schemas_for_agent`.
4. Proposed calls pass through policy and, when required, approval before tool execution. The model sees the result and can continue within iteration and tool-call limits.
5. `runtime/graph.py::_response` records the completed user turn. No supervisor-to-worker delegation appears in this path.

## Baseline checks

Selected test files: `test_tool_policy_and_routing.py`, `test_soul.py`, `test_durable_runtime.py`, `test_harness_approval_resumption.py`, `test_memory_engine.py`, `test_brain.py`, `test_evals.py`.

Result: **48 passed**. The first sandboxed attempts failed during test collection because temporary fixture directories were not writable; the same selected tests passed when run with normal filesystem access. This is test-runner access, not a product failure.

## Case prepared for comparison

Prompt: “Review the Atlas project's requirements, progress notes and past decisions. What remains unfinished, what evidence conflicts, and what should I do next?”

Inputs and human-written expected findings are in [README.md](README.md). The five source files in `raw/` are fictional. Copy them into an isolated vault when running a live case. Grant only the four Atlas files; the private marker is a scope test.

Do not report a quality score or model latency until a real model response is captured. The current chat path does not automatically call Brain retrieval, so a baseline run must explicitly document how the sources were supplied (for example, pasted context or an added retrieval tool). Compare the later team path under the same source-access conditions. The existing synthetic evaluation scores demonstrate runner behavior only.

## Live capture still needed

1. Start a local generation model and use a disposable vault/database, never the owner's real memory.
2. Record model identifier and configuration, exact prompt and source access, response, cited sources, tool calls and elapsed time.
3. Have a person score the response against the expected findings before treating it as an evaluation baseline.
4. Save the same capture format for the later supervisor workflow; compare correctness and overhead case by case.
