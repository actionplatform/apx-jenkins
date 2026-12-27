# Changelog

## v0.2.5 — 2026-12-27

### Bug Fixes
- import destination from action_platform.core.security (#7) (#38)

## v0.2.4 — 2026-12-20

### Bug Fixes
- align the platform.toml scope with the hosted platform (#24) (#25)
- pass the app option to the ci commands (#26) (#27)

### Refactoring
- one package per context (#35) (#36)

### Docs
- **agents:** forbid AI references (#20) (#21)

### CI
- skip duplicated test jobs on release branches (#29) (#31)
- publish to PyPI when a release tag is pushed (#28) (#30)

### Chores
- conform to the library standard (#33)
- **platform:** declare scopes and the deploy target (#22)

## v0.2.3 — 2026-11-29

### Features
- **runner:** tell a build log's size from X-Text-Size (#16)

## v0.2.2 — 2026-11-28

### Bug Fixes
- **runner:** a run's branch is the revision of the app's repository, not the pipeline library's (#13)

## v0.2.1 — 2026-11-28

### Documentation
- **readme:** the README leads with what the plugin does, how to install it and where it fits in Action Platform (#9)

## v0.2.0 — 2026-11-27

### Breaking Changes
- **runner:** the Jenkins CIRunner, moved from the core; jenkins_build/queue alias ci_* (#6)

### Docs
- blank line
- where the access capability runs
- install from the tag until the package is on PyPI; where access runs

## Unreleased

### Features
- **runner:** a log read never goes past its window (256 KB by default): the console is read window by window, never whole
- **runner:** the Jenkins CIRunner, moved from the core and registered on the `action_platform.ci_runner` entry point, with stages, logs from an offset, tests, artifacts, the queue, executors and pending inputs

### Breaking changes
- needs action-platform 0.38 or later, whose core no longer carries a Jenkins runner
- `jenkins_build` and `action-platform jenkins build` are aliases of `ci_run` / `ci run`: they answer the run with its parameters, causes and changes, and no longer the console; read it with `ci_log` / `ci log` (the `lines` argument is gone)
- `jenkins_queue` and `action-platform jenkins queue` are aliases of `ci_queue` / `ci queue`: each item is `job`, `since` and `why`

## v0.1.0 — 2026-11-24

### Features
- **plugin:** jenkins plugin with jenkins_* tools and commands
- **access:** Jenkins access provider on role-strategy
- **client:** read jobs, builds and the queue through the JSON API

### Bug Fixes
- **access:** compare global admins without case in guard

### Docs
- AGENTS.md for apx-jenkins
- **readme:** access, tools, options and development

### Tests
- **live:** read-only suite against a real controller

### Chores
- package metadata for apx-jenkins
- remove the template's example plugin, spec and manifests
