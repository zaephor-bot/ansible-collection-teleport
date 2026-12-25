"""Unit tests for the release pipeline's planning and notes scripts."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / ".github" / "scripts"

# The shapes below are the ones antsibull-changelog 0.38 really writes:
# ``release_summary`` is a plain string under ``changes``, ``plugins`` and
# ``objects`` are mappings keyed by plugin or object type, and ``modules`` is
# a plain list. The fixture mirrors an assembled ``changelog.yaml`` section.
ASSEMBLED_CHANGELOG = {
    "ancestor": None,
    "releases": {
        "0.1.0": {
            "changes": {
                "bugfixes": ["Fix a thing."],
                "minor_changes": [
                    "Initialize the ``zaephor.teleport`` collection skeleton "
                    "with lint, test, and CI gates."
                ],
                "release_summary": (
                    "First real release of the collection, cut by the automated release pipeline.\n"
                ),
            },
            "fragments": ["fix.yml", "initial.yml", "summary.yml"],
            "plugins": {
                "lookup": [
                    {"description": "Look up test entries.", "name": "tp_test", "namespace": None}
                ]
            },
            "release_date": "2026-12-23",
        }
    },
}

EXPECTED_0_1_0_NOTES = """\
First real release of the collection, cut by the automated release pipeline.

## Minor Changes

- Initialize the ``zaephor.teleport`` collection skeleton with lint, test, and CI gates.

## Bugfixes

- Fix a thing.

## New Plugins

### Lookup

- `tp_test` - Look up test entries.
"""


def load_script(name: str) -> ModuleType:
    """Import a script from .github/scripts/, which sits on no import path."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


plan_release = load_script("plan_release")
release_notes = load_script("release_notes")


@pytest.fixture(scope="module")
def changelog_config() -> dict:
    return yaml.safe_load((REPO_ROOT / "changelogs" / "config.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("sections", "expected"),
    [
        ({"major_changes"}, "1.0.0"),
        ({"breaking_changes"}, "1.0.0"),
        ({"major_changes", "minor_changes"}, "1.0.0"),
        ({"minor_changes"}, "0.2.0"),
        ({"bugfixes"}, "0.1.1"),
        ({"security_fixes"}, "0.1.1"),
        ({"trivial"}, "0.1.1"),
    ],
)
def test_bump_follows_the_largest_fragment_section(sections: set[str], expected: str) -> None:
    assert plan_release.next_version("0.1.0", "v0.1.0", sections, ["0.1.0"]) == expected


def test_no_pending_fragments_means_no_release() -> None:
    assert plan_release.next_version("0.2.0", "v0.1.0", set(), ["0.1.0"]) is None


def test_first_release_uses_the_version_galaxy_yml_declares() -> None:
    assert plan_release.next_version("0.1.0", None, {"minor_changes"}, []) == "0.1.0"


def test_assembled_but_untagged_release_fails_planning() -> None:
    with pytest.raises(plan_release.PlanError, match="no v\\* tag exists"):
        plan_release.next_version("0.1.0", None, {"minor_changes"}, ["0.1.0"])


@pytest.mark.parametrize("sections", [{"minor_changes"}, {"bugfixes"}])
def test_newest_assembled_release_above_the_latest_tag_fails_planning(
    sections: set[str],
) -> None:
    with pytest.raises(plan_release.PlanError, match="tag-and-release run"):
        plan_release.next_version("0.1.0", "v0.1.0", sections, ["0.1.0", "0.2.0"])


def test_unparsable_version_fails_planning() -> None:
    with pytest.raises(plan_release.PlanError, match="cannot parse"):
        plan_release.next_version("0.1", None, {"minor_changes"}, [])


def test_scan_fragments_unions_sections_and_skips_other_files(tmp_path: Path) -> None:
    (tmp_path / "a.yml").write_text("minor_changes:\n  - A\n", encoding="utf-8")
    (tmp_path / "b.yaml").write_text("bugfixes:\n  - B\n", encoding="utf-8")
    (tmp_path / ".hidden.yml").write_text("major_changes:\n  - nope\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a fragment\n", encoding="utf-8")
    assert plan_release.scan_fragments(tmp_path) == {"minor_changes", "bugfixes"}


def test_scan_fragments_rejects_a_non_mapping_fragment(tmp_path: Path) -> None:
    (tmp_path / "bad.yml").write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(plan_release.PlanError, match="not a section mapping"):
        plan_release.scan_fragments(tmp_path)


def test_assembled_section_renders_as_release_notes(changelog_config: dict) -> None:
    notes = release_notes.render_release_notes(ASSEMBLED_CHANGELOG, changelog_config, "0.1.0")
    assert notes == EXPECTED_0_1_0_NOTES

    lines = notes.splitlines()
    assert (
        lines[0] == "First real release of the collection, cut by the automated release pipeline."
    )
    assert not any(line.startswith("- ") and len(line) <= 3 for line in lines)
    assert "## Release Summary" not in notes


def test_plugins_are_keyed_by_plugin_type(changelog_config: dict) -> None:
    changelog = {
        "releases": {
            "0.2.0": {
                "changes": {},
                "plugins": {
                    "lookup": [
                        {"description": "Look up entries.", "name": "entries", "namespace": None}
                    ],
                    "filter": [{"description": "Filter.", "name": "by_name", "namespace": None}],
                },
            }
        }
    }
    notes = release_notes.render_release_notes(changelog, changelog_config, "0.2.0")
    assert "## New Plugins" in notes
    assert "### Filter" in notes
    assert "### Lookup" in notes
    assert "- `entries` - Look up entries." in notes


def test_objects_are_keyed_by_object_type(changelog_config: dict) -> None:
    changelog = {
        "releases": {
            "0.2.0": {
                "changes": {},
                "objects": {"role": [{"description": "Manage a guest.", "name": "guest"}]},
            }
        }
    }
    notes = release_notes.render_release_notes(changelog, changelog_config, "0.2.0")
    assert "## New Roles\n\n- `guest` - Manage a guest." in notes


def test_module_namespaces_are_rendered(changelog_config: dict) -> None:
    changelog = {
        "releases": {
            "0.2.0": {
                "changes": {},
                "modules": [
                    {"description": "Manage a pool.", "name": "pool", "namespace": "cloud"},
                    {"description": "Node facts.", "name": "node_info", "namespace": None},
                ],
            }
        }
    }
    notes = release_notes.render_release_notes(changelog, changelog_config, "0.2.0")
    assert "- `cloud.pool` - Manage a pool." in notes
    assert "- `node_info` - Node facts." in notes


def test_sections_follow_the_configured_order(changelog_config: dict) -> None:
    changelog = {
        "releases": {
            "0.2.0": {
                "changes": {
                    "bugfixes": ["Fixed."],
                    "minor_changes": ["Added."],
                    "trivial": ["internal"],
                }
            }
        }
    }
    notes = release_notes.render_release_notes(changelog, changelog_config, "0.2.0")
    assert notes.index("## Minor Changes") < notes.index("## Bugfixes")
    assert "internal" not in notes


def test_missing_release_section_fails_rendering(changelog_config: dict) -> None:
    with pytest.raises(release_notes.NotesError, match="no section for 9.9.9"):
        release_notes.render_release_notes(ASSEMBLED_CHANGELOG, changelog_config, "9.9.9")


def test_scaffold_first_release_is_the_declared_version() -> None:
    """The live, unreleased scaffold must plan exactly v0.1.0 (issue #3)."""
    galaxy = yaml.safe_load((REPO_ROOT / "galaxy.yml").read_text(encoding="utf-8"))
    sections = plan_release.scan_fragments(REPO_ROOT / "changelogs" / "fragments")
    changelog = REPO_ROOT / "changelogs" / "changelog.yaml"
    released: list[str] = []
    if changelog.is_file():
        assembled = yaml.safe_load(changelog.read_text(encoding="utf-8")) or {}
        released = list(assembled.get("releases") or {})
    if not sections or released:
        pytest.skip(
            "the first release has been assembled already; scaffold check no longer applies"
        )
    assert plan_release.next_version(galaxy["version"], None, sections, released) == "0.1.0"
