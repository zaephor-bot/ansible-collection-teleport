"""Metadata invariants that neither ansible-galaxy nor ansible-test checks."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "https://github.com/zaephor-org/ansible-collection-teleport"


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


def test_license_matches_license_file() -> None:
    galaxy = load("galaxy.yml")
    assert galaxy["license"] == ["MIT"]
    assert (
        (REPO_ROOT / galaxy["license_file"]).read_text(encoding="utf-8").startswith("MIT License")
    )


def test_links_point_at_this_repository() -> None:
    galaxy = load("galaxy.yml")
    assert galaxy["repository"] == REPOSITORY
    assert galaxy["homepage"] == REPOSITORY
