# zaephor.teleport

An Ansible collection for operating [Teleport](https://goteleport.com)
infrastructure.

The repository currently holds the collection skeleton only: the standard
collection layout that modules, roles, plugins and playbooks will land in.
No plugins or roles are distributed yet, and nothing below should be read
as a claim that any exist.

## Requirements

- ansible-core `>=2.21.0` on the controller.

## Installation

The collection is installed from git. It is not published to Ansible Galaxy,
and no Galaxy publish exists.

```console
$ ansible-galaxy collection install "git+https://github.com/zaephor-org/ansible-collection-teleport.git,v0.1.0"
```

The `v0.1.0` tag is not published yet; it will be published with the first
release (issue #3). Until then, install from a branch or commit
ref with the same `,<ref>` syntax, for example `main`:

```console
$ ansible-galaxy collection install "git+https://github.com/zaephor-org/ansible-collection-teleport.git,main"
```

## Usage

Nothing is distributed yet, so there is nothing to invoke. This section will
document the content once it lands. Playbooks will target a Teleport
inventory:

```yaml
---
- name: Manage Teleport
  hosts: teleport
  tasks: []
```

## Development

Sessions run through [nox](https://nox.thea.codes/) under Python 3.13 or
newer (`pip install nox`).

| Command | Gate |
| --- | --- |
| `nox -s lint` | pre-commit hooks: yamllint, ansible-lint, ruff check + format, actionlint; then changelog fragment lint |
| `nox -s test` | the whole test matrix: `ansible-test sanity` on the ansible-core matrix (current and previous release), then the unit suite |
| `nox -s unit` | pytest unit suite under `tests/unit/` |
| `nox -s sanity-2.22`, `nox -s sanity-2.21` | one `ansible-test sanity` run on a pinned ansible-core |
| `nox -s build` | `ansible-galaxy collection build` into `dist/`, plus payload checks |
| `nox -s install-smoke` | install the built artifact into a scratch path; `ansible-doc` must resolve it |
| `nox -s integration` | integration suite under `tests/integration/` |
| `nox -s molecule -- <scenario-dir> <command>` | Molecule for a role scenario (see `extensions/molecule/README.md`) |

CI runs the same sessions. The integration suite needs Docker: it starts a
throwaway Teleport container, applies every playbook twice - the second run
must change nothing - and then runs it with `--check`. The one target that
needs a real Teleport cluster is gated behind the runner label
`self-hosted-teleport`: it runs only on a self-hosted runner, selected with
the `CI_RUNNER` repository variable, that exports `TELEPORT_INVENTORY`
(see `AGENTS.md`). Everywhere else it is skipped with a warning and a job
summary.

See `AGENTS.md` for the payload and skeleton rules.

## License

[MIT](LICENSE)
