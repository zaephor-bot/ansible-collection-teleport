"""Plan the next collection release from the pending changelog fragments.

The release workflow (``.github/workflows/release.yml``) runs this on every
push to the default branch. The rules, from issue #3:

* ``major_changes`` or ``breaking_changes`` fragments bump the major version,
  ``minor_changes`` bumps the minor version, anything else bumps the patch
  version, all from the newest ``vX.Y.Z`` tag;
* with no release tag yet, the first release is the version ``galaxy.yml``
  already declares (the scaffold declares ``0.1.0``);
* no pending fragments means no release pull request;
* a changelog whose newest assembled release sits above the newest tag (or
  above no tag at all) means the previous tag-and-release run failed or is
  still running: planning fails loudly instead of letting
  ``antsibull-changelog release`` merge new fragments into an already
  assembled release section or stack an out-of-order version below it.

The helpers are pure (plain values in, plain values out) so the unit tests in
``tests/unit/test_release_pipeline.py`` can drive every branch without git or
GitHub. Only the CLI reads the repository.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Iterable
from pathlib import Path

import yaml

VERSION_PATTERN = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
MAJOR_SECTIONS = frozenset({"major_changes", "breaking_changes"})
MINOR_SECTIONS = frozenset({"minor_changes"})


class PlanError(Exception):
    """The repository state does not describe a plannable release."""


def parse_version(text: str) -> tuple[int, int, int]:
    """Parse ``X.Y.Z`` (an optional ``v`` prefix is tolerated) into integers."""
    match = VERSION_PATTERN.fullmatch(text.strip())
    if match is None:
        raise PlanError(f"cannot parse {text!r} as X.Y.Z") from None
    return tuple(int(part) for part in match.groups())


def format_version(version: tuple[int, int, int]) -> str:
    return ".".join(str(part) for part in version)


def bump_version(version: tuple[int, int, int], sections: Iterable[str]) -> tuple[int, int, int]:
    """Bump ``version`` by the largest step the fragment sections ask for."""
    present = set(sections)
    if present & MAJOR_SECTIONS:
        return (version[0] + 1, 0, 0)
    if present & MINOR_SECTIONS:
        return (version[0], version[1] + 1, 0)
    return (version[0], version[1], version[2] + 1)


def scan_fragments(directory: Path) -> set[str]:
    """Return the union of the section names used by the pending fragments."""
    sections: set[str] = set()
    if not directory.is_dir():
        return sections
    for path in sorted(directory.iterdir()):
        if path.name.startswith(".") or path.suffix not in (".yml", ".yaml") or not path.is_file():
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data is None:
            continue
        if not isinstance(data, dict):
            raise PlanError(f"fragment {path} is not a section mapping")
        sections.update(data)
    return sections


def next_version(
    galaxy_version: str,
    latest_tag_version: str | None,
    fragment_sections: Iterable[str],
    released_versions: Iterable[str],
) -> str | None:
    """Return the next release version, or ``None`` when nothing is pending.

    ``latest_tag_version`` is the newest ``vX.Y.Z`` tag (``None`` before the
    first release); ``released_versions`` are the versions already assembled
    in ``changelogs/changelog.yaml``.
    """
    sections = set(fragment_sections)
    if not sections:
        return None
    released = {str(version) for version in released_versions}
    if released:
        newest_released = max(released, key=parse_version)
        newest_tag = parse_version(latest_tag_version) if latest_tag_version is not None else None
        if newest_tag is None or parse_version(newest_released) > newest_tag:
            where = (
                "no v* tag exists"
                if newest_tag is None
                else f"the newest tag is v{format_version(newest_tag)}"
            )
            raise PlanError(
                f"changelog.yaml already holds {newest_released} but {where}; "
                "the tag-and-release run for it failed or is still running. "
                "Rerun it (or repair it) before planning the next release."
            )
    if latest_tag_version is None:
        return format_version(parse_version(galaxy_version))
    return format_version(bump_version(parse_version(latest_tag_version), sections))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan the next release from the fragments.")
    parser.add_argument("--galaxy", type=Path, default=Path("galaxy.yml"))
    parser.add_argument("--fragments", type=Path, default=Path("changelogs/fragments"))
    parser.add_argument("--changelog", type=Path, default=Path("changelogs/changelog.yaml"))
    parser.add_argument(
        "--latest-tag",
        help="newest vX.Y.Z tag; omit when the repository has no release tag yet",
    )
    args = parser.parse_args(argv)

    galaxy = yaml.safe_load(args.galaxy.read_text(encoding="utf-8"))
    sections = scan_fragments(args.fragments)
    released: list[str] = []
    if args.changelog.is_file():
        changelog = yaml.safe_load(args.changelog.read_text(encoding="utf-8")) or {}
        released = list(changelog.get("releases") or {})

    try:
        version = next_version(galaxy["version"], args.latest_tag, sections, released)
    except PlanError as error:
        print(f"plan_release: {error}", file=sys.stderr)
        return 1

    outputs = {"pending": "true" if version else "false", "version": version or ""}
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as handle:
            for key, value in outputs.items():
                handle.write(f"{key}={value}\n")
    if version:
        print(f"planned release {version} from fragment sections: {', '.join(sorted(sections))}")
    else:
        print("no changelog fragments are pending; no release pull request")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
