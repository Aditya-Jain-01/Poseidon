# Issue tracker: GitHub

Issues and specs for Poseidon live as GitHub issues in `Aditya-Jain-01/Poseidon`. Use the `gh` CLI for issue operations from this repository.

## Conventions

- Create issues with `gh issue create --title "..." --body "..."`.
- Read issues with `gh issue view <number> --json number,title,body,labels,comments`.
- List issues with `gh issue list --state open --json number,title,body,labels,comments` and filter by label or state as needed.
- Apply or remove labels with `gh issue edit <number> --add-label "..."` or `--remove-label "..."`.
- Comment with `gh issue comment <number> --body "..."`.
- Close an issue after posting the resolution comment with `gh issue close <number>`.
- Use GitHub's native sub-issues and issue dependencies for parent-child and blocking relationships when available. Otherwise, record `Part of #<number>` and `Blocked by: #<number>` in the issue body.

The repository remote identifies the project. Before creating an issue, check `gh repo view --json nameWithOwner` and ensure it resolves to `Aditya-Jain-01/Poseidon`.

PRs are not a triage request surface.

When a skill says to publish work to the issue tracker, create a GitHub issue. When it says to fetch a ticket, read the corresponding issue.
