"""The artifact payload rules that ``nox -s build`` enforces."""

from __future__ import annotations

import runpy
import sys
import types
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest

NOXFILE = Path(__file__).resolve().parents[2] / "noxfile.py"
CLEAN_PAYLOAD = [
    "FILES.json",
    "LICENSE",
    "MANIFEST.json",
    "README.md",
    "./meta/runtime.yml",
    "plugins/",
]

PayloadViolations = Callable[[list[str]], list[str]]


@pytest.fixture(scope="module")
def payload_violations() -> PayloadViolations:
    """Load noxfile.py without nox: a stand-in whose decorators only register sessions."""
    stand_in = types.ModuleType("nox")
    stand_in.options = types.SimpleNamespace()

    def session(*args: object, **kwargs: object) -> object:
        return args[0] if args else (lambda function: function)

    stand_in.session = session
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(sys.modules, "nox", stand_in)
        namespace = runpy.run_path(str(NOXFILE))
    return namespace["payload_violations"]


def test_clean_payload_passes(payload_violations: PayloadViolations) -> None:
    assert payload_violations(CLEAN_PAYLOAD) == []


@pytest.mark.parametrize(
    "member",
    [
        pytest.param(".github/workflows/ci.yml", id="top-level dot directory"),
        pytest.param("./.github/workflows/ci.yml", id="./-prefixed member (older ansible-core)"),
        pytest.param("./tests/unit/test_x.py", id="tests"),
        pytest.param("docs/", id="docs"),
        pytest.param("./extensions/molecule/default/molecule.yml", id="extensions"),
    ],
)
def test_development_only_trees_are_rejected(
    payload_violations: PayloadViolations, member: str
) -> None:
    assert payload_violations([*CLEAN_PAYLOAD, member]) == [
        f"ships {PurePosixPath(member).parts[0]}/"
    ]


@pytest.mark.parametrize("member", ["LICENSE", "README.md"])
def test_artifact_without_license_or_readme_is_rejected(
    payload_violations: PayloadViolations, member: str
) -> None:
    assert payload_violations([name for name in CLEAN_PAYLOAD if name != member]) == [
        f"is missing {member}"
    ]
