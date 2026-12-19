# Contributing to Asloob AI

## Branches and pull requests

`main` is the integration branch. Start each task from an up-to-date `main` and
use a short-lived branch, such as `feat/urdu-paraphrasing`, `fix/report-scoring`
or `chore/dependency-update`.

```powershell
git switch main
git pull --ff-only origin main
git switch -c feat/your-change
```

Make focused commits, push the task branch and open a pull request into `main`.
Use a real Git author name and a verified email or GitHub's private noreply
address; never commit with setup placeholders.
Explain the problem, final behavior, validation and material risks. Let CI finish
and resolve review comments before merging. Prefer squash merging for one
coherent change per pull request. Never force-push or commit directly to `main`.

The existing `frontend` branch is historical, not a second deployment or
integration branch. New frontend work follows the same pull-request process
into `main`; do not push duplicate copies to both branches. Preserve existing
branches and history unless removal is separately requested.

## Required checks

Use Python 3.12 and Node.js 24. Set `ASLOOB_WORKSPACE` to a disposable directory
when running tests alongside a local application.

```powershell
python -m pip install -r requirements-test.txt
python -m pytest -q
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

Use `npm` on Linux/macOS. CI runs backend tests and frontend tests/build in
separate jobs. `CI required` succeeds only when both jobs pass; cancelled,
failed or skipped dependencies fail the gate. CI uses mocked services,
temporary account storage and offline model settings. Live analysis and model
accuracy evaluation are separate checks described in [tests](tests/README.md)
and [semantic validation](docs/SEMANTIC_VALIDATION.md).

## Review and repository protection

Protect `main` with required pull requests, the `CI required` GitHub Actions
check, an up-to-date branch, resolved review conversations and no force pushes
or branch deletion. Apply rules to administrators too. Require an independent
approving reviewer once another maintainer is available; GitHub does not let
authors approve their own pull requests. Do not invent independent review or
count AI self-review as human approval.

Review behavior and meaningful tests, not only green CI. For model changes,
review source/index compatibility, evaluation data and false matches. For
account changes, review authorization, sessions, CSRF protection and migrations.

## Data, dependencies and releases

Keep real `.env` files, tokens, user databases, uploaded documents, corpora,
model weights, vectors, checkpoints and generated build files out of Git.
Document settings with placeholders in `.env.example`. A clone needs external
runtime assets before real plagiarism analysis works.

Dependency updates arrive as pull requests and follow the same CI/review
process; they are never automatically merged. Python dependencies currently
have no lockfile, so fresh environments may resolve different versions. A
tested dependency lock is a separate follow-up task.

For a release, merge reviewed changes, verify deployment and real service
configuration, and tag the tested commit with a version and release notes. A
push or successful mocked test run alone is not a production release.
