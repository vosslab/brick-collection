# Changelog

## 2026-06-06

### Additions and New Features
- Add `docs/CODE_ARCHITECTURE.md` (components, data flow, extension points) and `docs/FILE_STRUCTURE.md` (directory map, top-level script catalog, where to add new work), generated from current repo state. `README.md` Documentation section now links both.
- New `libbrick/tui.py::compute_column_widths` pure function lays out TUI table columns against the available terminal width. Each column declares a width mode: an `int` (fixed), `None` (auto, sized to widest content), `("flex", lo, hi)` (auto content clamped to a range), or `"fill"` (one column absorbs the remaining width). Covered by `tests/test_tui_column_widths.py`.

### Behavior or Interface Changes
- `libbrick/tui.py::TaskRunnerApp` now manages DataTable column widths itself instead of relying on Textual auto-width. Rationale: Textual sizes a column from its initial cells, and task rows start empty, so columns stayed as wide as their header label (for example `color` rendered as "Brigh") and the trailing `sec` column stretched to absorb all slack. Columns are registered with a width mode via `_register_column`, content widths are tracked per cell update, and `_relayout_columns` re-fits on mount, on terminal resize (`on_resize`), when a content-driven column grows, and after each completed part. The base `index` column is fixed to the digit count of the row total; `status` is fixed at 8 and `sec` at 5.
- `price_out_parts_in_set.py::get_columns` adopts the new modes: `item_id`/`sale $`/`lot $` fixed at 7, `color` flexes `("flex", 6, 20)`, and `name` is `"fill"` so it takes the leftover width while no column dominates a narrow terminal. Column labels shortened from "sale price"/"lot value" to "sale $"/"lot $".

### Behavior or Interface Changes
- Shorten `README.md` first paragraph (the GitHub About source text) to under 250 characters: condenses the purpose line to label printing, lookups, pricing, and exports over the BrickLink/Rebrickable/Brickset APIs.
- `docs/INSTALL.md` gains a "Verify install" section (`source source_me.sh && python3 -c "import libbrick.common"`) and a "Known gaps" list (Python version floor, non-macOS install paths).
- Tighten `AGENTS.md` into a pointer file: bare "See docs/X" lines become Markdown links, add the `source source_me.sh && python3` bootstrap line and `pytest tests/` cheat-line, keep the "humans run git commit" and "when in doubt implement" directives.

### Removals and Deprecations
- Remove `docs/TYPESCRIPT_STYLE.md` and `docs/PLAYWRIGHT_USAGE.md`: TypeScript-repo propagation artifacts that do not apply to this Python repo. Drop the two now-dangling `PLAYWRIGHT_USAGE.md` links from `tests/TESTS_README.md`.
- Archive the completed plan `docs/REPORTLAB_LABELS_PLAN.md` to `docs/archive/` (the `reportlab_make_*.py` scripts it specified now exist), per REPO_STYLE plan-closure rule.

### Developer Tests and Notes
- Add a `REPO_TYPE` marker file at the repo root containing `python` so style-guide propagation routes by repo type.
- `tests/test_tui_column_widths.py` covers fixed widths, flex clamping (low/in-range/high), fill absorbing the remainder, and the fill floor on a tiny terminal.

## 2026-05-19

### Behavior or Interface Changes
- `libbrick/image_cache.py::download_image` now sends a desktop-Chrome User-Agent header so BrickLink's image CDN does not return HTTP 403 to the default python-requests UA. Failure path raises FileNotFoundError with status and URL.
- Defer OAuth1 credential loading in `libbrick/wrappers/bricklink_wrapper.py` until the first actual HTTP API call. `BrickLink.__init__()` now succeeds without `bricklink_api_private.yml`, setting `api_data` and `bricklink_api` to `None`. A new `_ensure_api_client()` helper method is called at the start of `_bricklink_get()` to lazily load and parse the credential file on first use. The helper respects `BRICKLINK_API_FILE` environment variable override before falling back to git root or local search paths. Raises `FileNotFoundError` if no credential file is found at first API call time.

### Fixes and Maintenance
- `libbrick/image_cache.py::process_image` now serializes rembg subprocess invocations via a shared `fcntl.LOCK_EX` file lock at `<cache_root>/.rembg.lock` (cache_root derived from the `<cache>/processed/<file>` path convention) and bounds the call with `subprocess.run(..., timeout=600)`. Rationale: rembg's `isnet-general-use` ONNX model peaks ~1.5GB RAM per call; parallel jobs (CLI label-makers running alongside downstream webservers, or multiple concurrent rembg invocations from any caller) OOM small hosts. The lock guarantees one rembg subprocess at a time across all processes sharing the cache; the timeout prevents a hung rembg from pinning the lock indefinitely. POSIX-only (fcntl).

## 2026-05-17

### Additions and New Features
- Add four new columns to `price_out_parts_in_set.py` CSV output: `total lot mass` (weight x total quantity), `total lot volume` (dim_x x dim_y x dim_z x total quantity), `bricklink_image_url`, and `valid_image_url`. The valid_image_url picks the first working image from the LEGO, Rebrickable, and BrickLink URLs.
- Add `libbrick/price_export.py` shared module with `FAVORITE_COLUMNS`, `format_number_human()`, `process_value()`, `process_row()`, `write_csv_row()`, `build_column_order()`, `clean_data_for_export()`, `build_image_urls()`, and `pick_valid_image_url()`. Single source of truth for CSV value coercion, column ordering, image-URL construction, and image-URL probing across the pricing scripts.
- Add the same four new columns (`total lot mass`, `total lot volume`, `bricklink_image_url`, `valid_image_url`) to `price_out_elements.py` CSV output via the shared helpers.
- Add `tests/test_price_export.py` with 12 pytest tests covering `format_number_human` (no scientific notation), `process_value` (URL exemption from 70-char truncation), `build_image_urls` (PART and MINIFIG forms), and `pick_valid_image_url` priority ordering against a fake `image_exists` stub.

### Behavior or Interface Changes
- Rename `element_image_url` column to `lego_image_url` for consistency with the image URL naming scheme.
- Rewrite `price_out_elements.py` to match the structure of `price_out_parts_in_set.py`: adds `parse_args()`, `main()`, `csv.writer` output, `-d/--debug`, `-S/--shuffle`, `-L/--limit-parts`, and a Textual TUI mode (`ElementsApp(libbrick.tui.TaskRunnerApp)`) that activates when Textual is available and stdout is a TTY. The existing `-c/--csv` and `-e/--elementid` flags keep their semantics. Drops the every-10-rows `BLW.save_cache()` call and the conditional `time.sleep(random.random())` block; both are handled by the BrickLink wrapper layer.
- CSV number formatting via `libbrick.price_export.format_number_human` no longer emits scientific notation for any finite float; trailing zeros and trailing decimal points are stripped (e.g. `0.3` instead of `0.300`).

### Fixes and Maintenance
- Integrate `libbrick/price_export.py` shared helpers into `price_out_parts_in_set.py`: remove duplicate local definitions of `process_value()`, `process_row()`, `write_csv_row()`, `clean_data_for_export()`, and `FAVORITE_COLUMNS`; use `libbrick.price_export.build_column_order()` instead of inline sorting in both CLI and TUI modes.

## 2026-05-16

### Additions and New Features
- Add `format_duration()` helper in `libbrick/common.py` rendering seconds as tiered `Hh MMm` / `Mm SSs` / `Ss` strings, with inline asserts at known pivots.
- Add `get_extra_metrics()` hook on `libbrick.tui.TaskRunnerApp` so subclasses can append script-specific lines (e.g., running totals) to the metrics panel.
- `price_out_parts_in_set.py` now tracks a running lot-value `Total: $X.XX` and displays it in the TUI metrics panel.

### Behavior or Interface Changes
- TUI metrics panel (`libbrick/tui.py update_metrics`) now shows `Elapsed` and `ETA` in human-readable form via `format_duration`, and adds a `Sec/part` line showing average per-task duration.
- ETA averaging in `libbrick/tui.py update_metrics` now excludes durations under 1 second, so cache hits do not deflate the estimate for slow API-bound tasks; when only cached tasks have completed, ETA is held at 0 and `Sec/part` is marked `(cached)`.
- `price_out_parts_in_set.py` `process_value()` no longer truncates strings that start with `http://` or `https://`, so the full LEGO and Rebrickable image URLs survive in the CSV output (previously the 70-char cap chopped off the element ID).

### Fixes and Maintenance
- `price_out_parts_in_set.py` now also writes a `rebrickable_image_url` column built from the element ID (`https://cdn.rebrickable.com/media/thumbs/parts/elements/<element_id>.jpg/250x250p.jpg`) alongside the existing `lego_image_url`.
- `libbrick/tui.py` `TaskRunnerApp` now flips the metrics panel border, title, and footer note to bold green `DONE` when all tasks finish successfully (or bold red `FAILED (N/M errors)` if any task failed) so completion is obvious at a glance.
- `price_out_parts_in_set.py` always prints the output CSV path (with a ready-to-run `open` command) after the run finishes, in both TUI and CLI modes; the duplicate print previously emitted by `run_cli()` has been removed.
- `libbrick/wrappers/wrapper_base.py` now prints the `==== LOAD/SAVE CACHE ====` banners and the per-file `.. loaded/wrote ...` lines in subdued ANSI gray (bright black) when stdout is a TTY, so routine cache chatter recedes against more important output. When stdout is not a TTY (pipe or file redirect), the messages are emitted plain so downstream tools do not see escape codes.

## 2026-03-29

### Fixes and Maintenance
- Rewrite `README.md` to match repo conventions: short overview, quick start, curated doc links, maintainer social link.

## 2026-03-10

### Additions and New Features
- Add `libbrick/common.py` with all shared utility functions moved from `libbrick/__init__.py`.
- Add `libbrick/tui.py` with a reusable `TaskRunnerApp` base class for Textual TUI interfaces, plus `add_tui_args()` and `should_use_tui()` helpers.
- Add Textual TUI mode to `price_out_parts_in_set.py` with `--tui`/`--cli` flags and a `PartsInSetApp` subclass showing part pricing progress in a dashboard.

### Behavior or Interface Changes
- Replace `libbrick/__init__.py` with a docstring-only file to comply with the empty `__init__.py` convention enforced by `tests/test_init_files.py`.
- Update all 15+ caller scripts to use `libbrick.common.X()` instead of `libbrick.X()`.
- `price_out_parts_in_set.py` now defaults to TUI mode when Textual is available and stdout is a TTY; use `--cli` to force plain output.
- Rename shuffle flag from `-X` to `-S` in `price_out_parts_in_set.py`.
- Add `--limit-parts N` / `-L N` flag to `price_out_parts_in_set.py` for testing with a subset of parts.

### Fixes and Maintenance
- Remove unreachable dead code at end of `read_minifigIDpairs_from_file()` in the moved common module.
- Extract `parse_args()`, `clean_data_for_export()`, and `run_cli()` helper functions in `price_out_parts_in_set.py` for cleaner TUI/CLI mode switching.
- Fix `WorkerCancelled` crash in TUI mode by using `asyncio.to_thread` instead of Textual workers for inner task threads, and moving all widget updates out of `process_task` into the async `run_tasks` method. The root cause was accessing Textual widgets from a background thread.

## 2026-02-08
- Add `docs/REPORTLAB_LABELS_PLAN.md` with the full implementation plan for parallel ReportLab label scripts, shared geometry helpers, debug outline/calibration options, and required test coverage.
- Add `libbrick/reportlab_label_utils.py` with Avery geometry presets, slot calculations, debug outlines, and calibration-page helpers.
- Add `reportlab_make_set_labels.py` and `reportlab_make_minifig_labels.py` as ReportLab-based parallel label generators that keep existing `super_make_*` scripts unchanged.
- Add tests for ReportLab geometry, label-data behavior, and PDF smoke rendering.
- Add `reportlab` dependency and update install/usage docs for new scripts and debug flags.

## 2026-01-21
- Resolve merge conflicts in repo hygiene tests, AGENTS, and Markdown style docs.
- Keep report outputs ignored in .gitignore after merging repo hygiene updates.

## 2026-01-19
- Replace non-ASCII symbols in inventory and seller tool text with ASCII equivalents.
- Fix mixed indentation in set ID input and BrickLink wrapper initialization.
- Add request timeouts for image downloads in legacy label scripts and image cache.
- Mark md5 usage as non-security and remove SSL verify disabling in BrickLink image checks.
- Update tests to avoid hardcoded /tmp and to expect escaped MSRP in label output.

## 2026-01-01
- Allow set ID validation for 1000-99999 and BrickLink 910000-910999 ranges.
- Return image paths relative to the output directory when generating label TeX files.
- Split outputs into `output/super_make/`, `output/print_out/`, and `output/lookup/`.
- Compile label TeX files with `latexmk` in the `super_make_*` scripts.
- Save Rebrick cache at the end of `super_make_set_labels.py`.
- Use `-outdir=...` syntax for latexmk compatibility.
- Retry latexmk after cleaning when the previous run left errors behind.
- Close BrickLink wrapper in `seller_tools/set_query_to_listing.py`.
- Run latexmk with `-cd` so image paths resolve relative to the TeX file.
- Escape dollar signs in MSRP output to avoid LaTeX errors.
- Add `import_msrp_csv.py` to load retail prices into the MSRP cache.
- Remove MSRP cache overwrite option from the importer.
- Switch rembg processing to the `isnet-general-use` model for LEGO images.
- Put MSRP on the same line as piece count and bump the LEGO ID size on labels.
- Crop processed images up to 10 percent to better match label aspect ratio.
- Increase label image size and make set name size adapt to long titles.

## 2025-12-28
- Remove BrickLink price lines from minifig and set labels.
- Add MSRP from `CACHE/msrp_cache.yml` to set labels.
- Add minifig category and superset count to labels.
- Add rembg + trim processing with raw/processed image caching via `libbrick/image_cache.py`.
- Move core helpers into the `libbrick/` package and wrappers into `libbrick/wrappers/`.
- Add `libbrick/msrp_loader.py` and `libbrick/path_utils.py` for shared cache loading and git root resolution.
- Move legacy label scripts into `legacy/`.
- Add pytest coverage for cache helpers and label rendering, and clean up pyflakes issues.
- Default script outputs now go to `output/` to keep the repo root clean.
- Rename Python scripts to snake_case filenames for consistency.
- Add pytest conftest to ensure repo imports resolve in tests.
- Add `libbrick/minifig_sets.py` helper and split `find_set_for_minifig.py` into a thin CLI.
- Add `docs/USAGE.md` with updated snake_case script names.
- Update docs for output/cache locations and expand `pip_requirements.txt`.
- Add Brewfile for LaTeX tooling and replace ImageMagick trim with Pillow.
- Add setup snippet for `brew bundle` and `pip3 install -r pip_requirements.txt`.
- Add `docs/INSTALL.md` with API key setup details.
