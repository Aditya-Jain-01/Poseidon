# Domain Docs

Engineering skills should consult Poseidon's domain documentation when exploring or changing the codebase.

## Before exploring

- Read the root `GLOSSARY.md`, or `GLOSSARY-MAP.md` if present, and consult the glossary relevant to the work.
- Read relevant decisions in `docs/adr/` before proposing or making changes that affect those decisions.
- If a glossary or ADR directory does not exist, continue without creating one preemptively. Add domain terms and decisions when the work establishes them.

## Layout

Poseidon uses a single domain context. Keep the glossary at the repository root and architecture decision records in `docs/adr/`.

Use glossary terms consistently in issue titles, proposals, hypotheses, and tests. If work conflicts with an existing ADR, call out the conflict rather than silently replacing the decision.
