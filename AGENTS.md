# AGENTS.md

Working notes for anyone (human or agent) changing this repository.

## Commands

All sessions run through [nox](https://nox.thea.codes/) under Python 3.13 or
newer.

| Gate | Command |
| --- | --- |
| Lint (pre-commit hooks: yamllint, ansible-lint, ruff check + format, actionlint; then changelog fragments) | `nox -s lint` |
| Test matrix (sanity per ansible-core, then unit) | `nox -s test` |
| Unit tests | `nox -s unit` |
| Sanity, one pinned ansible-core each | `nox -s sanity-2.22`, `nox -s sanity-2.21` |
| Build the artifact into `dist/` | `nox -s build` |
| Install smoke test (scratch install, `ansible-doc` resolves it) | `nox -s install-smoke` |
| Integration suite | `nox -s integration` |
| Molecule for a scenario directory | `nox -s molecule -- <scenario-dir> <command>` |

CI runs `nox -s lint`, `nox -s test`, `nox -s build`, `nox -s install-smoke`,
and `nox -s integration`; it adds nothing beyond the commands above.

## Version pins

Each version is pinned once. Linter versions, and the ansible-core the
ansible-lint hook runs on, live in `.pre-commit-config.yaml` (revisions and
`additional_dependencies`). `noxfile.py` reads that core pin back and pins
everything else it installs (`PINNED`, `CORE_MATRIX`). The nox and Python
versions CI itself runs on live in `.github/workflows/ci.yml`. Change a
version in its pinning place only.

The Teleport container image pin is not in these files: it is the `TELEPORT_IMAGE`
default in `tests/integration/test_integration.py`. Dependabot does not track it,
so bump it there by hand.

## Payload rules

- The built artifact (`nox -s build`) must never ship `.github/`, `tests/`,
  `docs/`, or `extensions/`; `galaxy.yml` `build_ignore` keeps them out and
  the build session checks the tarball members.
- No placeholder modules, roles, or plugins: plugin directories carry
  `.gitkeep` files only until real content lands.
- No real endpoints, credentials, hostnames, or infrastructure identifiers
  anywhere in the repository; use reserved placeholders such as `example.com`.
- `changelogs/fragments/` carries one fragment per change; the first is
  `initial.yml` (a `minor_changes` entry). `antsibull-changelog lint` runs as
  part of `nox -s lint`.

## Skeleton rule

This repository copies its shape from the sibling collections in
`zaephor-org`; when a convention is unclear, mirror
[`ansible-collection-proxmox`](https://github.com/zaephor-org/ansible-collection-proxmox)
(the reference this skeleton was scaffolded from), then
[`ansible-collection-podman`](https://github.com/zaephor-org/ansible-collection-podman)
and
[`ansible-collection-drivers`](https://github.com/zaephor-org/ansible-collection-drivers).
Do not invent a second layout here.

## CI notes

- Every job sets `timeout-minutes` and runs on
  `vars.CI_RUNNER || 'ubuntu-latest'`.
- The integration job runs the suite for real on any runner with Docker,
  GitHub-hosted ones included: the harness starts a throwaway Teleport
  container from the pinned image and exercises the playbooks.
- The one target that needs a real Teleport cluster
  (`tests/integration/targets/cluster-reachable.yml`) is gated behind the
  runner label `self-hosted-teleport`. Running it takes all three of:
  a self-hosted runner carrying that label, selected with the `CI_RUNNER`
  repository variable; the `INTEGRATION_RUNNER_LABEL` repository variable
  naming that label, which the workflow passes to the harness; and
  `TELEPORT_INVENTORY` exported by the runner itself, pointing at an
  inventory whose `teleport` group lists real hosts (the workflow sets it
  nowhere and uses no secrets; the committed `hosts` file holds reserved
  names). Without the label the target is skipped with a warning annotation
  and a job summary, never quietly; with the label but without the inventory
  it fails.
- `CI_RUNNER` runs every `pull_request` job, and this repository is public. A
  self-hosted runner that exports a real `TELEPORT_INVENTORY` must not run code
  from fork pull requests: require approval for all outside contributors in
  the Actions settings (Fork pull request workflows), or keep `pull_request`
  jobs off that runner.
- Actions are pinned to full commit SHAs; Dependabot covers the
  `github-actions` ecosystem.
- CI uses no secrets; the only permission is the top-level `contents: read`.
- There is no release workflow on purpose: the release pipeline is a separate
  ticket and is built after this scaffold.
