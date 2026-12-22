"""Build the release ZIP and the release notes.

The ZIP holds the contents of custom_components/sobczyk_cs5225, for manual
installation. HACS downloads the repository itself. Timestamps are fixed, so the same source
always gives the same file.
"""

from argparse import ArgumentParser
import json
from pathlib import Path
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).parent.parent
SOURCE = ROOT / "custom_components" / "sobczyk_cs5225"
DIST = ROOT / "dist"
TIMESTAMP = (2026, 1, 1, 0, 0, 0)


def release_notes(changelog: str, version: str) -> str:
    """Return the changelog section for one version."""
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)",
        changelog,
        re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise SystemExit(f"CHANGELOG.md has no section for {version}")
    return match[1].strip() + "\n"


def build(version: str) -> Path:
    """Write the ZIP and the release notes."""
    DIST.mkdir(exist_ok=True)
    archive = DIST / "sobczyk_cs5225.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as file:
        for path in sorted(SOURCE.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                info = ZipInfo(path.relative_to(SOURCE).as_posix(), TIMESTAMP)
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                file.writestr(info, path.read_bytes())
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    notes = release_notes(changelog, version)
    (DIST / "release-notes.md").write_text(notes, encoding="utf-8")
    return archive


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="fail unless this tag matches the manifest")
    args = parser.parse_args()
    version = json.loads((SOURCE / "manifest.json").read_text())["version"]
    if args.tag and args.tag != f"v{version}":
        print(f"Tag {args.tag} does not match version {version}", file=sys.stderr)
        return 1
    print(build(version))
    return 0


if __name__ == "__main__":
    sys.exit(main())
