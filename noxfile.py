"""Nox sessions for the zaephor.teleport collection.

Every version has exactly one home:

- linters, and the ansible-core the ansible-lint hook runs on, are pinned in
  ``.pre-commit-config.yaml``. CI runs ``nox -s lint``, which runs those hooks,
  so local hooks and CI always use the same versions.
- everything nox installs into a session is pinned in ``PINNED`` and
  ``CORE_MATRIX`` below. The tooling ansible-core (build, install-smoke,
  integration, molecule) is read back from the pre-commit config so the two
  cannot drift.

Run nox under Python 3.13 or newer: ansible-core 2.22 needs it, and sessions
inherit the interpreter nox runs on.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

import nox

nox.options.sessions = ["lint", "unit"]

ROOT = Path(__file__).resolve().parent
COLLECTION = "zaephor.teleport"
NAMESPACE, _, NAME = COLLECTION.partition(".")
DIST = ROOT / "dist"
PRE_COMMIT_CONFIG = ROOT / ".pre-commit-config.yaml"

PINNED = {
    "antsibull-changelog": "0.38.0",
    "molecule": "26.12.0",
    "pre-commit": "4.7.0",
    "pytest": "9.2.0",
    "PyYAML": "6.0.5",
}

# ansible-test sanity matrix: the current and the previous ansible-core release.
CORE_MATRIX = {"2.22": "2.22.1", "2.21": "2.21.7"}

# Development-only trees that must never ship in the artifact; galaxy.yml
# build_ignore keeps them out and the build session checks the tarball.
FORBIDDEN_TOP_LEVEL = (".github", "docs", "extensions", "tests")
# ansible-galaxy always writes MANIFEST.json and FILES.json; these two depend on
# galaxy.yml pointing at real files.
REQUIRED_MEMBERS = ("LICENSE", "README.md")


def _tooling_core() -> str:
    """Return the ansible-core pinned for the ansible-lint pre-commit hook."""
    config = PRE_COMMIT_CONFIG.read_text(encoding="utf-8")
    match = re.search(r"ansible-core==([\d.]+)", config)
    if match is None:
        raise LookupError(
            f"{PRE_COMMIT_CONFIG.name} pins no ansible-core==<version> for ansible-lint"
        )
    return match.group(1)


TOOLING_CORE = _tooling_core()


def _stage_collection(collections_root: Path) -> Path:
    """Copy the working tree to ``<collections_root>/<namespace>/<name>`` and return it.

    Ansible only resolves collections under .../ansible_collections/<namespace>/<name>,
    so sessions that need ``zaephor.teleport`` to resolve run against this copy.
    Repository control files (at the top level only), tool caches, and
    ansible-test output stay behind.
    """
    package = collections_root / NAMESPACE / NAME
    caches = {"__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache"}

    def ignore(directory: str, names: list[str]) -> set[str]:
        dropped = {name for name in names if name in caches or name.endswith((".pyc", ".pyo"))}
        parent = Path(directory).resolve()
        if parent == ROOT:
            dropped |= {".git", ".nox", ".venv", "dist"}
        elif parent == ROOT / "tests":
            dropped.add("output")
        return dropped

    shutil.copytree(ROOT, package, ignore=ignore)
    return package


def _single_artifact(session: nox.Session) -> Path:
    artifacts = sorted(DIST.glob(f"{NAMESPACE}-{NAME}-*.tar.gz"))
    if len(artifacts) != 1:
        session.error(
            f"expected exactly one {DIST}/{NAMESPACE}-{NAME}-*.tar.gz, found: {artifacts}"
        )
    return artifacts[0]


def _python_version() -> str:
    """The interpreter's major.minor, which ansible-test sanity must target."""
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def payload_violations(members: Iterable[str]) -> list[str]:
    """List how an artifact breaks the payload rules, given its tar member names."""
    top_level = {PurePosixPath(member).parts[0] for member in members}
    leaked = sorted(top_level.intersection(FORBIDDEN_TOP_LEVEL))
    missing = sorted(set(REQUIRED_MEMBERS) - top_level)
    return [f"ships {path}/" for path in leaked] + [f"is missing {path}" for path in missing]


@nox.session
def lint(session: nox.Session) -> None:
    """Run every linter CI runs: the pre-commit hooks, then the changelog fragments."""
    session.install(
        f"pre-commit=={PINNED['pre-commit']}",
        f"antsibull-changelog=={PINNED['antsibull-changelog']}",
    )
    session.run("pre-commit", "run", "--all-files", "--show-diff-on-failure")
    session.run("antsibull-changelog", "lint")


@nox.session
def unit(session: nox.Session) -> None:
    """Run the pytest suite under tests/unit."""
    session.install(f"pytest=={PINNED['pytest']}", f"PyYAML=={PINNED['PyYAML']}")
    session.run("pytest", "tests/unit", *session.posargs)


def _register_sanity_sessions() -> None:
    for core, pin in CORE_MATRIX.items():

        @nox.session(name=f"sanity-{core}")
        def sanity(session: nox.Session, pin: str = pin) -> None:
            """Run ansible-test sanity on the pinned ansible-core."""
            session.install(f"ansible-core=={pin}")
            # ansible-test insists on the ansible_collections/<namespace>/<name> layout.
            with tempfile.TemporaryDirectory() as scratch:
                package = _stage_collection(Path(scratch) / "ansible_collections")
                with session.chdir(package):
                    session.run(
                        "ansible-test", "sanity", "--python", _python_version(), *session.posargs
                    )


_register_sanity_sessions()


@nox.session(venv_backend="none")
def test(session: nox.Session) -> None:
    """Run the whole test matrix: ansible-test sanity per ansible-core, then unit."""
    for name in [*(f"sanity-{core}" for core in CORE_MATRIX), "unit"]:
        session.notify(name)


@nox.session
def build(session: nox.Session) -> None:
    """Build the collection artifact into dist/ and check what it ships."""
    session.install(f"ansible-core=={TOOLING_CORE}")
    DIST.mkdir(exist_ok=True)
    session.run("ansible-galaxy", "collection", "build", "--force", "--output-path", str(DIST))
    artifact = _single_artifact(session)
    with tarfile.open(artifact) as tarball:
        violations = payload_violations(tarball.getnames())
    if violations:
        session.error(f"{artifact.name} breaks the payload rules: " + "; ".join(violations))
    session.log(f"built {artifact.name}")


@nox.session(name="install-smoke")
def install_smoke(session: nox.Session) -> None:
    """Install the built artifact into a scratch path and resolve it with ansible-doc."""
    session.install(f"ansible-core=={TOOLING_CORE}")
    artifact = _single_artifact(session)
    with tempfile.TemporaryDirectory() as scratch:
        collections_path = Path(scratch)
        env = {**os.environ, "ANSIBLE_COLLECTIONS_PATH": str(collections_path)}
        session.run(
            "ansible-galaxy",
            "collection",
            "install",
            str(artifact),
            "-p",
            str(collections_path),
            env=env,
        )
        # -l exits 1 when the collection is not installed, so it proves the install
        # resolved even while the collection has no plugins. It runs through
        # subprocess so that stderr (deprecation warnings) stays out of the JSON.
        session.log(f"ansible-doc -l -j {COLLECTION}")
        listed = subprocess.run(
            [str(Path(session.bin) / "ansible-doc"), "-l", "-j", COLLECTION],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        if listed.returncode != 0:
            session.error(f"ansible-doc does not resolve {COLLECTION}:\n{listed.stderr}")
        documented = json.loads(listed.stdout)
        modules = (
            collections_path / "ansible_collections" / NAMESPACE / NAME / "plugins" / "modules"
        )
        shipped = {
            f"{COLLECTION}.{path.relative_to(modules).with_suffix('').as_posix().replace('/', '.')}"
            for path in modules.rglob("*.py")
            if path.name != "__init__.py"
        }
        undocumented = sorted(shipped - documented.keys())
        if undocumented:
            session.error(f"ansible-doc does not list shipped modules: {undocumented}")
        session.log(
            f"ansible-doc resolves {COLLECTION} under {collections_path} ({len(documented)} listed)"
        )


@nox.session
def integration(session: nox.Session) -> None:
    """Run the integration suite under tests/integration against a staged copy."""
    session.install(f"ansible-core=={TOOLING_CORE}", f"pytest=={PINNED['pytest']}")
    with tempfile.TemporaryDirectory() as scratch:
        collections_root = Path(scratch) / "ansible_collections"
        package = _stage_collection(collections_root)
        env = {**os.environ, "ANSIBLE_COLLECTIONS_PATH": str(collections_root.parent)}
        with session.chdir(package):
            session.run("pytest", "tests/integration", *session.posargs, env=env)


@nox.session
def molecule(session: nox.Session) -> None:
    """Run molecule in a scenario of a staged copy, where zaephor.teleport resolves.
    Usage: nox -s molecule -- <project>/molecule/<scenario> <molecule command> [options]
    """
    if len(session.posargs) < 2:
        session.error(
            "usage: nox -s molecule -- <project>/molecule/<scenario> <molecule command> [options]"
        )
    scenario, command, *options = session.posargs
    scenario = Path(scenario)
    if scenario.parent.name != "molecule":
        session.error(f"{scenario} is not a <project>/molecule/<scenario> directory")
    session.install(f"molecule=={PINNED['molecule']}", f"ansible-core=={TOOLING_CORE}")
    with tempfile.TemporaryDirectory() as scratch:
        collections_root = Path(scratch) / "ansible_collections"
        package = _stage_collection(collections_root)
        env = {**os.environ, "ANSIBLE_COLLECTIONS_PATH": str(collections_root.parent)}
        # molecule looks for <scenario>/molecule.yml under the project directory.
        with session.chdir(package / scenario.parent.parent):
            session.run("molecule", command, "--scenario-name", scenario.name, *options, env=env)
