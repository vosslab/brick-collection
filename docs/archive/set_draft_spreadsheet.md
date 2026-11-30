# Plan: Generate a set-draft spreadsheet

## Goal and context

Add `set_draft_spreadsheet.py` to turn a LEGO set ID into a finished `.xlsx` for sharing in
Google Sheets. The nine reference exports show several stages of the workflow. Use the newer
drafts' nine-column layout, including lot mass, and the `openpyxl` formatting approach from
course-finder-grid's XLSX writer.

## Design philosophy

Generate one sortable worksheet that participants can use after import. A thumbnail should always
represent the cataloged item and color.

## Scope

- Command and layout. Accept `--legoid` or `--setid` like the pricing script, plus `--output`.
  Default to a timestamped workbook in `output/print_out/` and print its path. Use nine visible
  columns in this order: Qty, Item ID, Image, Color, Name, Category, Lot Value, Unit Price, Total
  Lot Mass (g). Freeze and filter the header, wrap long names, and fill both Color and Name with
  the BrickLink color and a contrasting text color. Sort by category, name, color, and item ID.
- Inventory and values. Reuse the BrickLink inventory, catalog, and price caches. Group parts by
  item ID and color, and keep assembled minifigures as their own lots. Include regular quantities
  and extras. Exclude alternate and counterpart entries so they cannot inflate quantities. Preserve
  IDs as text. Use the same median new-sale price in USD as the CSV script. Multiply quantity by
  unit price and unit mass for the lot columns. Keep unavailable prices and mass blank.
- Images. Store one resolved image URL per lot in hidden column J. Use the documented proxy chain
  for exact element IDs, with BrickLink's part-and-color URL as the final fallback. For minifigures,
  use the BrickLink minifigure ID. Leave a thumbnail blank when an exact image is unavailable. Try
  `=IMAGE(J2)` in the generated workbook. If thumbnails fail to render or stay with their rows in
  Excel or after conversion to Google Sheets, ship the Image column blank and document one
  fill-down step in Sheets using `=IF(J2="","",IMAGE(J2))`.

## File scope

| Files | Intended change |
| --- | --- |
| `set_draft_spreadsheet.py`, `pip_requirements.txt` | Add the CLI and workbook writer, and declare `openpyxl`. |
| `docs/USAGE.md`, `docs/CHANGELOG.md` | Document the command, pricing basis, and Sheets workflow. |
| `tests/` | Add focused regression coverage for lot quantities, missing values, and exact-color image selection. |

## Milestones

| M | Title | Summary | Goal |
| --- | --- | --- | --- |
| 1 | Check image compatibility | Open a small sample workbook in Excel and convert it to a private Google Sheet. Sort and filter it and verify image alignment, fills, and numeric columns. | Select the formula or blank-column behavior before building the full exporter. |
| 2 | Build and verify the exporter | Compare a real export for set `10309-1` with its reference layout and spot-check quantities, prices, mass, and a part offered in multiple colors. Run `source source_me.sh && python3 -m pytest tests/` after resolving the pre-existing conflict markers in `tests/test_bricklink_wrapper.py`. | Produce a share-ready workbook and verify its calculations. |

*Plan created with `vosslab-skills:medium-plan-drafter`.*
