"""Check that versions, translations and links in the repository agree."""

import json
from pathlib import Path
import re
import tomllib
from typing import Any

import pytest

from custom_components.sobczyk_cs5225.cooking import PRESET_TARGETS
from scripts.build_release import release_notes

ROOT = Path(__file__).parent.parent
COMPONENT = ROOT / "custom_components" / "sobczyk_cs5225"
DOCUMENTS = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")])


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_presets_show_their_temperature() -> None:
    selects = _json(COMPONENT / "strings.json")["entity"]["select"]
    names = selects["cooking_preset"]["state"]
    for preset, target in PRESET_TARGETS.items():
        assert names[preset].endswith(f"({target} °C)")


def test_versions_agree() -> None:
    version = _json(COMPONENT / "manifest.json")["version"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["version"] == version.replace("-alpha.", "a")
    assert f"## [{version}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_hacs_can_install_without_a_release() -> None:
    """With zip_release, HACS fails unless a release holds the ZIP."""
    assert "zip_release" not in _json(ROOT / "hacs.json")


def test_english_translation_matches() -> None:
    strings = _json(COMPONENT / "strings.json")
    assert _json(COMPONENT / "translations" / "en.json") == strings


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda path: path.name)
def test_relative_links_exist(path: Path) -> None:
    for link in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf-8")):
        if "://" not in link:
            assert (path.parent / link).exists(), link


def test_release_notes_are_complete() -> None:
    """The notes include lines that start with a link, but not the link list."""
    changelog = (
        "## [2]\n\nSee\n[a](b).\n\n### Added\n\n- c\n\n[2]: https://example.com\n"
    )
    assert release_notes(changelog, "2") == "See\n[a](b).\n\n### Added\n\n- c\n"
