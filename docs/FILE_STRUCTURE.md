# File structure

## Top-level layout

```text
brick-collection/
+- libbrick/              shared package (API wrappers, caching, TUI, export, labels)
+- devel/                 maintenance scripts (versioning, changelog, packaging)
+- docs/                  documentation and style guides
+- tests/                 pytest unit/lint tests, plus e2e and playwright subtrees
+- legacy/                older label/calc scripts kept for reference
+- old_scripts/           archived shell helpers
+- seller_tools/          BrickLink seller listing helpers
+- EXAMPLES/              example inputs/outputs
+- images/               label image cache (raw/ and processed/)
+- output/                generated CSV/PDF output (git ignored)
+- *.py                   top-level task scripts (one task each)
+- pip_requirements.txt   runtime Python dependencies
+- pip_requirements-dev.txt  developer dependencies (pytest, etc.)
+- Brewfile               Homebrew packages (mactex-no-gui, etc.)
+- source_me.sh           bootstrap: sets PYTHONUNBUFFERED / PYTHONDONTWRITEBYTECODE
+- README.md              project overview and quick start
```

## Key subtrees

- [libbrick/](../libbrick): core logic.
  - [libbrick/wrappers/](../libbrick/wrappers): API clients over a shared
    [wrapper_base.py](../libbrick/wrappers/wrapper_base.py) cache layer
    (BrickLink, Brickset, Rebrickable).
  - [libbrick/price_export.py](../libbrick/price_export.py): CSV export helpers.
  - [libbrick/tui.py](../libbrick/tui.py): Textual progress-table base class.
  - [libbrick/image_cache.py](../libbrick/image_cache.py): image download and
    background removal.
  - Label/layout: [reportlab_label_utils.py](../libbrick/reportlab_label_utils.py),
    [latex_utils.py](../libbrick/latex_utils.py).
- [tests/](../tests): `test_*.py` fast tests; `tests/e2e/` and `tests/playwright/`
  are excluded from `pytest tests/` (see [E2E_TESTS.md](E2E_TESTS.md)). Shared
  helpers: [tests/git_file_utils.py](../tests/git_file_utils.py),
  [tests/conftest.py](../tests/conftest.py).
- [devel/](../devel): changelog tooling
  ([rotate_changelog.py](../devel/rotate_changelog.py),
  [query_changelog.py](../devel/query_changelog.py),
  [commit_changelog.py](../devel/commit_changelog.py),
  [changelog_lib.py](../devel/changelog_lib.py)) and version/packaging scripts.

## Top-level scripts

Each root `*.py` is one task. Examples:

- Pricing: [price_out_parts_in_set.py](../price_out_parts_in_set.py),
  [price_out_elements.py](../price_out_elements.py).
- Lookups: [lookup_set_bricklink.py](../lookup_set_bricklink.py),
  [lookup_minifig_bricklink.py](../lookup_minifig_bricklink.py),
  [lookup_set_rebrick.py](../lookup_set_rebrick.py),
  [gimme_set_data.py](../gimme_set_data.py),
  [quick_set_info.py](../quick_set_info.py).
- Labels: [super_make_set_labels.py](../super_make_set_labels.py),
  [super_make_minifig_labels.py](../super_make_minifig_labels.py),
  [reportlab_make_set_labels.py](../reportlab_make_set_labels.py),
  [reportlab_make_minifig_labels.py](../reportlab_make_minifig_labels.py).
- Conversion/import: [lego_set_csv_to_bricklink_xml.py](../lego_set_csv_to_bricklink_xml.py),
  [inventory_xml_csv_tool.py](../inventory_xml_csv_tool.py),
  [import_msrp_csv.py](../import_msrp_csv.py).

## Generated artifacts

- `output/`: CSV and PDF results, git ignored.
- `images/`: `raw/` and `processed/` image caches.
- `CACHE/`: API and MSRP YAML caches (for example `CACHE/msrp_cache.yml`).

## Documentation map

- Root: [README.md](../README.md), [AGENTS.md](../AGENTS.md), [LICENSE](../LICENSE).
- `docs/`: [INSTALL.md](INSTALL.md), [USAGE.md](USAGE.md),
  [CODE_ARCHITECTURE.md](CODE_ARCHITECTURE.md), [CHANGELOG.md](CHANGELOG.md),
  and the centrally maintained style guides
  ([REPO_STYLE.md](REPO_STYLE.md), [PYTHON_STYLE.md](PYTHON_STYLE.md),
  [PYTEST_STYLE.md](PYTEST_STYLE.md), [MARKDOWN_STYLE.md](MARKDOWN_STYLE.md)).

## Where to add new work

- Shared logic: add a module under [libbrick/](../libbrick).
- New API source: add a wrapper under [libbrick/wrappers/](../libbrick/wrappers).
- New task: add a single-purpose `*.py` at the repo root.
- Tests: add `tests/test_*.py` for fast checks, `tests/e2e/` for slow runs.
- Docs: add or update files under `docs/`.
