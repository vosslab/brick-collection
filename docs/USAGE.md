# Usage

## Output directory
- Scripts write output files under `output/` by default.
- `super_make_*` scripts use `output/super_make/`.
- `price_out_*` scripts use `output/print_out/`.
- `lookup_*` scripts use `output/lookup/`.

## Setup
- See [docs/INSTALL.md](INSTALL.md) for API keys and installation steps.

## macOS setup
- Install tools and Python deps:
```bash
brew bundle
pip3 install -r pip_requirements.txt
```
- `brew bundle` installs `mactex-no-gui` for LaTeX.

## Caches and images
- MSRP cache lives at `CACHE/msrp_cache.yml`.
- Label image cache uses `images/raw/` and `images/processed/` with `rembg` + Pillow trim.
- Default rembg model is `isnet-general-use` for LEGO set images.
- Processed images may be cropped up to 10 percent to better fit the label aspect ratio.

## MSRP cache import
- `import_msrp_csv.py`: add retail prices to `CACHE/msrp_cache.yml`.
- CSV needs `Number` and `Retail` columns (comma, tab, or whitespace).
- Example input:
```csv
Number,Retail
10294-1,679.99
```
- Example run:
```bash
./import_msrp_csv.py path/to/msrp.csv
```
- Use `--assume-cents` if prices are already in cents.

## Label scripts
- `super_make_minifig_labels.py`: generate minifig labels from a minifig ID list.
- `super_make_set_labels.py`: generate set labels from a set ID list.
- `reportlab_make_minifig_labels.py`: generate minifig labels as PDF using ReportLab (Avery 18260 layout).
- `reportlab_make_set_labels.py`: generate set labels as PDF using ReportLab (Avery 5163 layout).

### ReportLab label debug flags
- `--draw-outlines` or `--no-draw-outlines`: enable or disable slot/content outlines (default disabled).
- `--calibration-page` or `--no-calibration-page`: prepend or skip a calibration page (default skipped).

## Lookups and exports
- `lookup_minifig_bricklink.py`: BrickLink minifig lookup to CSV.
- `lookup_set_bricklink.py`: BrickLink set lookup to CSV.
- `lookup_set_rebrick.py`: Rebrickable set lookup to CSV.
- `gimme_set_data.py`: combined set data output to CSV.
- `get_minifig_from_set_bricklink.py`: list minifigs per set to CSV.
### price_out_elements.py
- Required: exactly one of `-c/--csv FILE` (CSV with element IDs) or `-e/--elementid #` (single element ID).
- Optional: `-S/--shuffle` (randomize order), `-L/--limit-parts N` (process first N only), `-d/--debug` (enable debug output), `--tui` (force Textual TUI), `--cli` (force plain CLI).
- Output CSV path is printed at end with ready-to-run `open` command.

### price_out_parts_in_set.py
- Required: exactly one of `-l/--legoid #` (LEGO set ID, e.g. 11011) or `-s/--setid #-1` (BrickLink set ID, e.g. 11011-1).
- Optional: `-S/--shuffle` (randomize order), `-L/--limit-parts N` (process first N only), `-d/--debug` (enable debug output), `--tui` (force Textual TUI), `--cli` (force plain CLI).
- Output CSV path is printed at end with ready-to-run `open` command.
- `quick_set_info.py`: summary set info to CSV.
- `lego_set_csv_to_bricklink_xml.py`: convert set CSV to BrickLink XML.
- `inventory_xml_csv_tool.py`: convert BrickLink inventory XML and CSV.

### Set draft spreadsheet

Export a priced BrickLink inventory as an Excel workbook.

```bash
./set_draft_spreadsheet.py -l 10309
./set_draft_spreadsheet.py --setid 10309-1 --output draft.xlsx
```

Without `--output`, the script writes a timestamped `.xlsx` file under `output/print_out/`.
The inventory includes spare parts and excludes alternates and counterparts. Prices use the median
BrickLink sold price for new items in USD. Unavailable numeric values are blank.

The workbook has one worksheet. Columns A through I are Qty, Item ID, Image, Color, Name,
Category, Lot Value, Unit Price, and Total Lot Mass (g). Hidden column J contains one checked,
exact-color image URL per lot. For parts, the exporter tries Rondotruck first for its tightly
cropped images, then LEGO and Rebrickable. For minifigures, it checks BrickEconomy.
It leaves the cell blank if no source works for a Sheets-style image request.

Column C starts blank. To show images, open or import the workbook as a Google Sheet, paste
`=IF(J2="","",IMAGE(J2))` into C2, and fill it down through the populated rows.

Headers and Color, Name, and Category wrap. All headers use 12-point PT Sans Narrow, including
Qty. Qty data uses 16-point Roboto Mono. Lot Value, Unit Price, and Total Lot Mass use 16-point
PT Sans Narrow. Data rows are 72 px (54 pt) high, and every table cell has a thin gray border.
Item IDs are right-aligned BrickLink catalog links. Part links select the exact color when known,
and minifigure links open the figure's catalog entry. Images are centered. Lot Value, Unit Price,
and Total Lot Mass each stay white through their own 90th percentile and shade toward green
at their maximum.

## Helpers
- `find_set_for_minifig.py`: interactive minifig to set matching.

## Legacy scripts
- `legacy/make_minifig_labels.py`
- `legacy/make_set_labels.py`
- `legacy/citizen_brick_calc.py`
