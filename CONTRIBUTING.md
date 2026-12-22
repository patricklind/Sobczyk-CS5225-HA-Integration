# Contributing

Reports from real hardware help the most. Use the "Hardware report" issue template, and
never post Bluetooth addresses.

## Development

[uv](https://docs.astral.sh/uv/) installs Python and everything else:

```
uv sync --group test --group lint
uv run pytest
uv run ruff check .
uv run ruff format .
uv run mypy
```

## Rules

- **Never invent protocol details.** Every field needs a source and a level of evidence in
  [docs/PROTOCOL.md](docs/PROTOCOL.md).
- **Do not write to the thermometer.** A change that adds a command needs a capture that
  shows it, a test on hardware, and a discussion in an issue first. Nothing may ever write
  to the firmware update service.
- Mark synthetic test data as synthetic. It is not evidence of compatibility.
- Do not commit captures that contain addresses, or other personal data.
- Keep calculated values on the cooking helper, apart from what the hardware reports.
- Change `strings.json` and both translations together.

## Releases

1. Set the version in `manifest.json` and `pyproject.toml`, and add a section to
   `CHANGELOG.md`.
2. Merge to `main`, then push a tag such as `v0.1.0-alpha.2`.

The release workflow runs all checks, builds the ZIP and publishes the release. A version
with a suffix becomes a pre-release. Do not publish a version without a suffix before the
open items in [docs/HARDWARE_VALIDATION.md](docs/HARDWARE_VALIDATION.md) are checked.
