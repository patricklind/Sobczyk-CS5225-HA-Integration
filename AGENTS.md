# Instructions for coding agents

Read [CONTRIBUTING.md](CONTRIBUTING.md) for commands and rules, and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design. In addition:

- Never invent UUIDs, frame layouts, commands or test results. If the evidence is missing,
  say so in the documentation.
- Never write to a characteristic, except for the alarm commands in `bluetooth.py`, and
  only when a user asks for it. The tools never write; a test checks them.
- Never claim that something works on hardware unless a person tested it. Update
  `docs/HARDWARE_VALIDATION.md` when they have.
- `protocol.py`, `models.py` and `cooking.py` must not import Bluetooth code or Home
  Assistant.
- Use Home Assistant's Bluetooth API. Do not start a scanner in the integration.
- Keep addresses, names and configuration of real users out of code, fixtures and commits.
