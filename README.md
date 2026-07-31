# brick-collection

Python scripts for managing a personal LEGO collection: label printing, set and
minifig lookups, part pricing, and spreadsheet exports backed by the BrickLink,
Rebrickable, and Brickset APIs.

## Quick start

```bash
brew bundle
pip3 install -r pip_requirements.txt
source source_me.sh
```

API keys for BrickLink, Brickset, and Rebrickable are required for most scripts.
See [docs/INSTALL.md](docs/INSTALL.md) for key file formats and placement.

## Documentation

- [docs/INSTALL.md](docs/INSTALL.md): dependencies, API key setup, and macOS install steps.
- [docs/USAGE.md](docs/USAGE.md): script reference, output directories, and usage examples.
- [docs/CODE_ARCHITECTURE.md](docs/CODE_ARCHITECTURE.md): components, data flow, and extension points.
- [docs/FILE_STRUCTURE.md](docs/FILE_STRUCTURE.md): directory map and where to add new work.
- [docs/IMAGE_CDN_SOURCES.md](docs/IMAGE_CDN_SOURCES.md): image CDN patterns, measured sizes, and Google Sheets formulas.
- [docs/CHANGELOG.md](docs/CHANGELOG.md): record of changes by date.

## Testing

```bash
source source_me.sh && python -m pytest tests/
```

## Maintainer

Neil Voss, https://bsky.app/profile/neilvosslab.bsky.social
