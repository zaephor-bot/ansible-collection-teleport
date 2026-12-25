"""Render one release's changelog section as Markdown.

The release workflow (``.github/workflows/release.yml``) uses this for the
release pull request's changelog preview and for the GitHub release notes, so
both are exactly the ``vX.Y.Z`` section that ``antsibull-changelog release``
assembled into ``changelogs/changelog.yaml``.

The layout mirrors the CHANGELOG.rst section antsibull renders: the release
summary as an opening paragraph, the configured sections in order, then new
plugins, new modules, and new objects. The real ``changelog.yaml`` shapes are
handled explicitly: ``release_summary`` is a plain string, and ``plugins`` and
``objects`` are mappings keyed by plugin or object type.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping
from pathlib import Path

import yaml


class NotesError(Exception):
    """The changelog does not hold the requested release."""


def _named(entry: Mapping) -> str:
    """The collection-relative name of a module entry, namespace included."""
    namespace = entry.get("namespace")
    name = str(entry.get("name", ""))
    return f"{namespace}.{name}" if namespace else name


def _sorted_entries(entries) -> list[Mapping]:
    return sorted(entries, key=lambda entry: str(entry.get("name", "")))


def render_release_notes(changelog: Mapping, config: Mapping, version: str) -> str:
    """Render the ``version`` section of an assembled changelog as Markdown."""
    releases = changelog.get("releases") or {}
    release = releases.get(version)
    if release is None:
        raise NotesError(f"changelog.yaml holds no section for {version}")
    release = release or {}
    changes = release.get("changes") or {}
    prelude_name = config.get("prelude_section_name", "release_summary")
    trivial_name = config.get("trivial_section_name", "trivial")

    blocks: list[str] = []

    prelude = changes.get(prelude_name)
    if isinstance(prelude, str) and prelude.strip():
        blocks.append(prelude.strip())

    for section_name, title in config.get("sections") or []:
        if section_name in (prelude_name, trivial_name):
            continue
        entries = changes.get(section_name) or []
        if entries:
            bullets = "\n".join(f"- {entry}" for entry in entries)
            blocks.append(f"## {title}\n\n{bullets}")

    plugins = release.get("plugins") or {}
    plugin_lines: list[str] = []
    for plugin_type in sorted(plugins):
        entries = _sorted_entries(plugins.get(plugin_type) or [])
        if not entries:
            continue
        if not plugin_lines:
            plugin_lines.append("## New Plugins")
        plugin_lines.extend(["", f"### {plugin_type.title()}", ""])
        plugin_lines.extend(
            f"- `{entry.get('name', '')}` - {entry.get('description', '')}" for entry in entries
        )
    if plugin_lines:
        blocks.append("\n".join(plugin_lines))

    modules = _sorted_entries(release.get("modules") or [])
    if modules:
        module_lines = ["## New Modules", ""]
        module_lines.extend(
            f"- `{_named(entry)}` - {entry.get('description', '')}" for entry in modules
        )
        blocks.append("\n".join(module_lines))

    objects = release.get("objects") or {}
    for object_type in sorted(objects):
        entries = _sorted_entries(objects.get(object_type) or [])
        if not entries:
            continue
        object_lines = [f"## New {object_type.title()}s", ""]
        object_lines.extend(
            f"- `{entry.get('name', '')}` - {entry.get('description', '')}" for entry in entries
        )
        blocks.append("\n".join(object_lines))

    return "\n\n".join(blocks) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a release's changelog section.")
    parser.add_argument("--changelog", type=Path, default=Path("changelogs/changelog.yaml"))
    parser.add_argument("--config", type=Path, default=Path("changelogs/config.yaml"))
    parser.add_argument("--version", required=True, help="the X.Y.Z section to render")
    parser.add_argument("--output", type=Path, help="write here instead of stdout")
    args = parser.parse_args(argv)

    try:
        notes = render_release_notes(
            yaml.safe_load(args.changelog.read_text(encoding="utf-8")) or {},
            yaml.safe_load(args.config.read_text(encoding="utf-8")) or {},
            args.version,
        )
    except NotesError as error:
        print(f"release_notes: {error}", file=sys.stderr)
        return 1

    if args.output is not None:
        args.output.write_text(notes, encoding="utf-8")
    else:
        sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
