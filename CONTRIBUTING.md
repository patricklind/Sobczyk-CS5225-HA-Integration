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
- **Do not add commands lightly.** They are only sent when a user asks for them, and never
  repeated. Another needs published evidence that it works on this hardware family and a
  discussion in an issue first. Nothing may ever write to the firmware update service.
- Mark synthetic test data as synthetic. It is not evidence of compatibility.
- Do not commit captures that contain addresses, or other personal data.
- Start the names of calculated values with "Cooking helper", to tell them from what the
  hardware reports.
- Change `strings.json` and `translations/en.json` together. English is the only language.

## Releases

1. Set the version in `manifest.json` and `pyproject.toml`, and add a section to
   `CHANGELOG.md`.
2. Merge to `main`.

The release workflow sees that the version has no tag yet. It runs all checks, builds the
ZIP, creates the tag and publishes the release. If a check fails, nothing is published, and
the next push to `main` tries again.

Commits that keep the version make no release, and HACS does not offer them.

A version with a suffix, such as `0.2.0-beta.1`, becomes a pre-release, which HACS only offers
to those who ask for it. Use one for changes that write to the thermometer in a new way, until
they have been tried on a real one. A version without a suffix does not mean that everything
is verified; [docs/HARDWARE_VALIDATION.md](docs/HARDWARE_VALIDATION.md) says what is.
