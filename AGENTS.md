# AGENTS.md

Rules an agent or a contributor follows in this repository.

## What this is

`apx-jenkins`, an Action Platform plugin: the Jenkins `CIRunner` the core deploys and runs CI through (`runner.py`, on the `action_platform.ci_runner` entry point), the access provider for Jenkins on Role-based Authorization Strategy (`access.py`), and `jenkins_*` tools and `action-platform jenkins` commands — `jenkins_build` and `jenkins_queue` are aliases of the core's `ci_run` and `ci_queue`. The contract every plugin follows is `SPEC.md` in [apx-example](https://github.com/actionplatform/apx-example); read it before changing the shape of anything here.

## Code

- Python 3.11+, `ruff check . && ruff format --check .`, `pytest` green before a commit.
- No comments inside function bodies; no test docstrings. Module docstrings say what the module is for.
- `register` declares only: no I/O at import or in `register`. `access(options)` reads only `options`.
- Never monkey-patch `action_platform.*`.
- Talk to Jenkins through `client.client.JenkinsHttp` only, the runner included; tests drive `tests/fake.py`, never the network. The fake answers only what Jenkins answers.
- Tools and commands are read-only. `tests/live/` is read-only too and runs only with `AP_JENKINS_LIVE=1` and `AP_JENKINS_URL`, `AP_JENKINS_USER`, `AP_JENKINS_TOKEN` set.
- Never print or commit a credential or a host.

## Commits and branches

[Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `type(scope): description`; one commit per concern; stage files explicitly. Git-flow: `<kind>/<issue>-<slug>` from `master`, kinds `feature bugfix hotfix release chore docs refactor test ci perf`; never commit on `master`. One pull request per issue.

## Release

`releases_create` cuts the tag and the release and never publishes; the publish is a deploy of the `pypi` scope (`deployments_create`), which dispatches the `Package PyPI` workflow on the release tag; then a PR to `plugins-index` with the new `latest`.

## No AI references

Never mention AI or AI tools in commit messages, pull request or issue text, code, comments, documentation, templates or skills: no Claude, Claude Code, Codex, Gemini, ChatGPT, Copilot, no `Co-Authored-By` trailer for an AI, no "Generated with", no "AI-assisted" badge.
