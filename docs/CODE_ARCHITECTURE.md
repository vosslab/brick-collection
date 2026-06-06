# Code architecture

## Overview

This repo is a collection of single-purpose Python 3.12 command-line scripts for
managing a personal LEGO collection. Top-level scripts handle one task each
(label printing, lookups, pricing, CSV/XML conversion) and share logic through
the [libbrick/](../libbrick) package. External data comes from the BrickLink,
Rebrickable, and Brickset APIs, accessed through cached wrapper classes.

## Major components

- [libbrick/wrappers/](../libbrick/wrappers): API clients. Each wrapper subclasses
  [libbrick/wrappers/wrapper_base.py](../libbrick/wrappers/wrapper_base.py)
  (`BaseWrapperClass`), which owns YAML disk caching, TTY-aware cache logging,
  and rate-limited HTTP access. Concrete wrappers:
  [bricklink_wrapper.py](../libbrick/wrappers/bricklink_wrapper.py),
  [brickset_wrapper.py](../libbrick/wrappers/brickset_wrapper.py),
  [rebrick_wrapper.py](../libbrick/wrappers/rebrick_wrapper.py).
- [libbrick/image_cache.py](../libbrick/image_cache.py): downloads set/part
  images and runs background removal (`rembg` + Pillow trim), serialized with a
  file lock so concurrent jobs do not exhaust memory.
- [libbrick/price_export.py](../libbrick/price_export.py): shared CSV value
  coercion, column ordering, image-URL construction, and image-URL probing for
  the pricing scripts.
- [libbrick/tui.py](../libbrick/tui.py): Textual `TaskRunnerApp` base class that
  renders a live progress table and metrics panel; pricing scripts subclass it.
- [libbrick/reportlab_label_utils.py](../libbrick/reportlab_label_utils.py) and
  [libbrick/latex_utils.py](../libbrick/latex_utils.py): PDF/LaTeX label layout.
- Support modules: [libbrick/common.py](../libbrick/common.py),
  [libbrick/path_utils.py](../libbrick/path_utils.py),
  [libbrick/msrp_loader.py](../libbrick/msrp_loader.py),
  [libbrick/minifig_sets.py](../libbrick/minifig_sets.py).
- Root scripts: entry points such as
  [price_out_parts_in_set.py](../price_out_parts_in_set.py),
  [lookup_set_bricklink.py](../lookup_set_bricklink.py), and the
  `super_make_*` / `reportlab_make_*` label scripts.

## Data flow

Primary use case (price a set's parts):

1. A root script (for example
   [price_out_parts_in_set.py](../price_out_parts_in_set.py)) parses CLI args.
2. It instantiates a wrapper from [libbrick/wrappers/](../libbrick/wrappers);
   the wrapper loads its YAML cache and lazily reads API credentials on the
   first HTTP call.
3. Per-part data is fetched (cache hit, or rate-limited API call) and combined.
4. [libbrick/price_export.py](../libbrick/price_export.py) coerces values,
   orders columns, and builds/validates image URLs.
5. Output is written as CSV under `output/`; when stdout is a TTY and
   Textual is available, [libbrick/tui.py](../libbrick/tui.py) shows live
   progress. The output path is printed with a ready-to-run `open` command.

## Testing and verification

- Fast unit/lint tests: `pytest tests/` (see [PYTEST_STYLE.md](PYTEST_STYLE.md)).
- Non-browser end-to-end and browser tests are excluded from pytest; see
  [E2E_TESTS.md](E2E_TESTS.md).

## Extension points

- New API source: add a wrapper subclass under
  [libbrick/wrappers/](../libbrick/wrappers) extending `BaseWrapperClass`.
- New CSV column: extend the shared helpers in
  [libbrick/price_export.py](../libbrick/price_export.py).
- New progress-driven script: subclass `TaskRunnerApp` in
  [libbrick/tui.py](../libbrick/tui.py).
- New label format: add layout helpers in
  [libbrick/reportlab_label_utils.py](../libbrick/reportlab_label_utils.py).

## Known gaps

- [ ] Confirm whether [legacy/](../legacy) and [old_scripts/](../old_scripts)
      are maintained or kept only for reference.
- [ ] Document the [seller_tools/](../seller_tools) subtree contents and purpose.
