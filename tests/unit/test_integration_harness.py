"""The integration harness's image-pull retry, which rides out registry throttles."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import types
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def harness() -> types.ModuleType:
    """Import tests/integration/test_integration.py as a plain module."""
    path = REPO_ROOT / "tests" / "integration" / "test_integration.py"
    spec = importlib.util.spec_from_file_location("integration_harness", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def pull(runner: Callable[[list[str]], subprocess.CompletedProcess[str]], harness) -> list[float]:
    """Run _pull_image with the given fake runner; return the backoff sleeps it took."""
    sleeps: list[float] = []
    harness._pull_image("example:image", runner=runner, sleep=sleeps.append)
    return sleeps


def test_pull_succeeds_first_try(harness) -> None:
    calls: list[list[str]] = []

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    assert pull(runner, harness) == []
    assert calls == [["docker", "pull", "example:image"]]


def test_pull_retries_transient_failures_then_succeeds(harness, monkeypatch) -> None:
    monkeypatch.setattr(harness, "PULL_ATTEMPTS", 3)
    outcomes = [1, 125, 0]

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        code = outcomes.pop(0)
        return subprocess.CompletedProcess(command, code, "", "Data limit exceeded")

    sleeps = pull(runner, harness)
    assert len(sleeps) == 2
    assert sleeps == [harness.PULL_BACKOFF_SECONDS] * 2


def test_pull_fails_after_the_last_attempt(harness, monkeypatch) -> None:
    monkeypatch.setattr(harness, "PULL_ATTEMPTS", 2)

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 1, "", "boom")

    with pytest.raises(pytest.fail.Exception, match="still failed after 2 attempts"):
        pull(runner, harness)
