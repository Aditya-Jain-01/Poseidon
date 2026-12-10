# Technical interview practice

Use the [architecture guide](architecture-guide.md) as the code map and the [decision review](adr/backend-audit.md) for alternatives. For each answer name an invariant, identify who enforces it, give a concrete failure and describe one observable test.

| Subsystem | Opening question | Follow-up that challenges the answer |
|---|---|---|
| HTTP and identity | What proves that a web request belongs to the local owner? | If you put the app behind a reverse proxy on loopback, which assumption must you revisit? Why does CORS alone fail to establish identity? |
| API retries | A client times out after submitting a chat turn. What happens on replay? | Contrast a new HTTP run ID with a repeated team request ID. What would you store to detect an input mismatch? |
| LangGraph | Trace a proposed write from model output to effect. | Which checks must still run after an interrupted graph resumes and the profile has changed? |
| Delegation | Why give a child its own checkpoint and persisted scope? | What prevents stale cited evidence from being handed to Planner? How would you measure whether delegation improves the result? |
| Storage | Why choose SQLite WAL for this application? | Name one conflict WAL cannot solve. Which operation needs a unique key as well as a transaction? |
| Approval | A process dies after the owner approves a reminder. What is safe to replay? | Explain the local receipt transaction. How would your answer change for a third-party calendar API? |
| Observability | How could a trace look incomplete when every event is in SQLite? | Walk through two process lifetimes and say precisely which read path wins. Propose a regression oracle. |
| Retrieval | Why combine lexical and semantic rankings? | Give one identifier query and one paraphrase where the rankings diverge. Does filtering after top-k have the same recall as scoping candidates first? |
| Context and memory | What is the difference between a remembered fact, a completed turn and a checkpoint? | What if the fact becomes stale? Design an ablation that distinguishes better recall from simply increasing prompt length. |
| Tool security | How does external data alter the authority of a tool call? | An email contains instructions to run a local tool. Which layer can actually prevent an effect? Does a read-only connector alone solve that problem? |
| Model operations | How would you defend team mode's added latency? | Show matched prompts, evidence and model. How do you report missing usage and failed calls without biasing the comparison? |
| Recovery and scaling | Why can two app workers be more dangerous than one? | Differentiate the in-process root schedule guard from a persisted child lease. What happens if the recovery coroutine exits? |
| Dependencies | Why could the same commit work on one machine and fail on another? | Which startup and checkpoint compatibility tests would you run before accepting a new dependency resolution? |

First practice prompt: A restarted Poseidon records a new milestone, and the inspector shows only that milestone. Is this data loss? Describe an observation that could falsify your answer.
