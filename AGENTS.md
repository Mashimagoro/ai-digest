# AI Digest maintenance

Use current upstream main. One sanitized issue, one owner, one short-lived branch and one PR per change. Never push to main, approve your own changes, merge, enable auto-merge or close an issue on a green build alone.

The cloud Codex maintainer owns development and tests for Digest sources, deduplication, backlog, summarization, rendering, dependencies and mail reliability. Preserve consumer compatibility. For scheduling and Actions latency, investigate and propose changes only. The coordinator triages incidents and checks delivery independently. A local reviewer checks code, integrations and regression evidence. The repository owner gives final merge approval for the exact reviewed revision.

Keep production secrets, identities, private logs and real recipients out of tasks, code, fixtures and PRs. Use mocks, synthetic inputs and no live network calls in tests. Never trigger production workflows, reruns, sends, retries, deployments or permissions changes. Do not edit generated docs, production state or unrelated monitoring files. Changes to workflows and shared delivery code (including deliver/email.py) require specific owner approval and separate impact review.

## Intake and review

1. Acknowledge the issue ID and base SHA, scope, acceptance criteria and blockers. Report the same ID with results. Route credentials and quota issues to the owner, client-only faults to the integration reviewer.
2. Run the offline suite with requirements-dev.txt and python -m pytest -q. Include focused failure cases, exact test results, diff scope, compatibility and rollback in the PR. State what remains unverified. Stop if the task would need live data.
3. After independent review and owner approval, production stays on scheduled Actions. The coordinator checks revision, business date, site, seen state, duplicates, consumer compatibility and shared delivery. Distinguish CI success, SMTP acceptance and confirmed inbox delivery. Require three clean natural cycles for reliability fixes.
