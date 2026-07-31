# brick-collection

Python scripts for managing a personal LEGO collection: label printing, set and
minifig lookups, part pricing, and spreadsheet exports backed by the BrickLink,
Rebrickable, and Brickset APIs.

Built for a collector who owns more bricks than memory. Point a script at a set
number and get back a priced parts breakdown, a printable shelf label, or a
spreadsheet ready to paste into Google Sheets.

## What it produces

- **Printable labels.** Avery 5163 set labels and Avery 18260 minifig labels as
  PDF, with product photos fetched, background-removed via `rembg`, and trimmed
  to the label aspect ratio. See
  [EXAMPLES/output-rebrick_legoid_data-22aug02l05.pdf](EXAMPLES/output-rebrick_legoid_data-22aug02l05.pdf).
- **Priced parts lists.** Every part in a set with BrickLink sale and listing
  prices, color, category, and image URLs, written to CSV.
- **Spreadsheet-ready image formulas.** Multi-CDN Google Sheets `IMAGE()`
  formulas that fall through to a backup source when one CDN drops a picture,
  measured at 99.7 percent coverage across a real inventory.

<!-- screenshots:begin (managed by screenshot-docs) -->
![Generated set label sheet showing ten LEGO sets, each with a background-removed product photo, set number, name, theme, release year, and piece count](docs/screenshots/set_label_sheet.png)
<!-- screenshots:end -->

## Requirements

- Python 3.12
- API keys for BrickLink, Brickset, and Rebrickable (most scripts need at least
  one)
- LaTeX, installed by `brew bundle` as `mactex-no-gui`, for the label pipeline

## Quick start

```bash
brew bundle
pip3 install -r pip_requirements.txt
source source_me.sh
```

Key file formats and placement are in [docs/INSTALL.md](docs/INSTALL.md).

Then price out every part in a set:

```bash
./price_out_parts_in_set.py --legoid 11011
```

The script prints its progress per part and ends with the output CSV path plus a
ready-to-run `open` command. Results are cached under `CACHE/`, so a second run
over the same set costs almost no API calls.

## Common tasks

| Goal | Script |
| --- | --- |
| Price every part in a set | `price_out_parts_in_set.py --legoid 11011` |
| Price a list of element IDs | `price_out_elements.py --csv lugbulk_elements.csv` |
| Make set labels | `reportlab_make_set_labels.py` |
| Make minifig labels | `reportlab_make_minifig_labels.py` |
| Look up one set | `lookup_set_bricklink.py` |
| Find which sets contain a minifig | `find_set_for_minifig.py` |

Full flag reference for each script is in [docs/USAGE.md](docs/USAGE.md).

## Documentation

- [docs/INSTALL.md](docs/INSTALL.md): dependencies, API key setup, and macOS install steps.
- [docs/USAGE.md](docs/USAGE.md): script reference, output directories, and usage examples.
- [docs/CODE_ARCHITECTURE.md](docs/CODE_ARCHITECTURE.md): components, data flow, and extension points.
- [docs/FILE_STRUCTURE.md](docs/FILE_STRUCTURE.md): directory map and where to add new work.
- [docs/IMAGE_CDN_SOURCES.md](docs/IMAGE_CDN_SOURCES.md): which image CDN serves what, measured coverage, and the Google Sheets formulas.
- [docs/PART_IDENTIFICATION_CODES.md](docs/PART_IDENTIFICATION_CODES.md): element ID, part ID, and color ID, how they convert, and how to avoid wrong-color images.
- [docs/CHANGELOG.md](docs/CHANGELOG.md): record of changes by date.

## Testing

```bash
source source_me.sh && python -m pytest tests/
```

## Maintainer

Neil Voss, https://bsky.app/profile/neilvosslab.bsky.social
