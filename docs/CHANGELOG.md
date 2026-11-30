# Changelog

## 2026-11-30

### Behavior or Interface Changes

- Cache load and save logs now show `CACHE/` paths, aligned counts with commas,
  and elapsed times rounded to whole milliseconds.
- `set_draft_spreadsheet.py` now checks and writes one direct image URL per
  lot, using LEGO, Rebrickable, and rondotruck for parts and BrickEconomy for
  minifigures. It no longer writes `wsrv.nl` proxy chains. BrickLink direct
  URLs are excluded because a Sheets-style request receives HTTP 403.
- Set-draft workbooks now wrap headers, Color, Name, and Category and use PT Sans
  Narrow with Roboto Mono for Qty. Qty and the three numeric result columns use
  larger text. Lot value, unit price, and lot mass each have a red-to-green scale.
- Set-draft workbooks now have thin gray borders around all table cells, 72 px
  (54 pt) data rows, and 12-point PT Sans Narrow headers, including Qty. Qty
  data remains 16-point Roboto Mono. Right-aligned Item IDs link to the
  BrickLink catalog and select the part color when known. Minifigure IDs open
  their catalog entries.
- Set-draft part images now prefer Rondotruck's tightly cropped thumbnails,
  followed by LEGO and Rebrickable.
- Lot value, unit price, and lot mass now shade from white at the 90th
  percentile to green at the maximum, using a separate scale for each column.

### Developer Tests and Notes

- Extend workbook tests to cover direct image selection, font and alignment
  choices, wrapping, and independent value scales.
- Extend workbook tests to cover cell borders, data-row height, header font,
  and BrickLink catalog hyperlinks.

## 2026-11-29

### Additions and New Features

- Add `set_draft_spreadsheet.py` and the `openpyxl` runtime dependency to export a priced set
  inventory to XLSX. The workbook includes spare parts, median new sold prices in USD, and a hidden
  exact-color image URL column for the Google Sheets image formula documented in [USAGE.md](USAGE.md).

### Fixes and Maintenance

- Resolve the leftover merge conflict markers in `tests/test_bricklink_wrapper.py` so pytest
  can collect the test module, restoring the duplicate-key normalization assertions.
- Handle empty exact-color BrickLink element maps as missing matches so the workbook export
  can continue when a part has no matching element image.

### Developer Tests and Notes

- Check the CLI workbook export offline, including the worksheet layout and value types.
- Map the `bricklink` import to its declared `python-bricklink-api` distribution in the import
  requirements check.

## 2026-07-31

### Additions and New Features
- Add `docs/IMAGE_CDN_SOURCES.md`: measured reference for every LEGO image CDN the repo touches. Records URL patterns for sets, parts/elements, and minifigs; payload size and content type per source; which sources survive a request without browser headers; and the Google Sheets `IMAGE()` formulas built on top. Sources are ordered by three stated rules: no custom headers needed, then smaller thumbnail, then JPEG over PNG.
- Rewrote `README.md` around what the project produces rather than what it installs. Adds a "What it produces" section (label PDFs, priced parts CSVs, multi-CDN sheet formulas), an explicit requirements list, a first real result after the quick start (`./price_out_parts_in_set.py --legoid 11011`), and a goal-to-script table. The opening paragraph is unchanged and still under the 250-character GitHub About cap.
- Add `docs/screenshots/set_label_sheet.png`, rendered from page 1 of `EXAMPLES/output-rebrick_legoid_data-22aug02l05.pdf` at 150 dpi, embedded in `README.md` inside a managed screenshot block. The repo has no GUI, so its real visual proof is the generated label sheet; reproduce with `pdftoppm -png -r 150 -f 1 -l 1 <pdf> <prefix>`.
- Add `docs/PART_IDENTIFICATION_CODES.md`: element ID, part ID, and color ID as a subject of their own, split out of `docs/IMAGE_CDN_SOURCES.md` because identifier taxonomy is a different concern from which CDN serves what, and it had grown into the longest non-CDN section there. Covers the two identifier schemes, type invariants, BrickLink URL anatomy, the conversion cache, and color correctness. The CDN doc keeps a pointer plus the two rules that govern URL construction.
- Documented in `docs/PART_IDENTIFICATION_CODES.md` that BrickLink color IDs are not LDraw/LDConfig IDs. BrickLink `1` is White; LDraw `1` is Blue. Verified by averaging the opaque pixels of `PN/<colorID>/3001.png`: `1` is (238, 238, 236), `5` is (204, 120, 120), `11` is (140, 140, 140). Recorded because porting a color list between the two systems produces a confidently wrong image rather than an error, since both IDs resolve to a real render.
- Add `devel/probe_image_cdns.py`: re-measures every number in `docs/IMAGE_CDN_SOURCES.md`. Fetches each URL twice, bare and with the browser headers from `bricklink_wrapper.image_exists()`, so the spreadsheet-usable versus server-side-only split stays visible. `--coverage` checks a batch of 63 real-world set IDs against the spreadsheet-usable sources. Added because CDN paths and hotlink policy change without notice and a hardcoded doc table silently rots.

### Fixes and Maintenance
- `libbrick/price_export.py::build_image_urls` now requests Rebrickable element thumbnails at `256x256p` instead of `250x250p`, matching the docs, the Sheets formulas, and `devel/probe_image_cdns.py`. Both sizes are honored by Rebrickable so the change is cosmetic, but the formula path and the CSV path were requesting different sizes for the same purpose. Found by a doc-versus-code audit.
- Documented the image-rights posture in `docs/IMAGE_CDN_SOURCES.md`. Spreadsheet formulas hotlink rather than copy; thumbnails are preferred everywhere except the label path, which needs print resolution and writes only to gitignored `images/raw/` and `images/processed/`; the two tracked assets containing source imagery are thumbnails. `docs/screenshots/set_label_sheet.png` was re-rendered at 800 px wide (each product photo about 130 px) rather than 1275 px for this reason.
- `libbrick/wrappers/bricklink_wrapper.py::normalize_element_map_cache` fixes an int/str key collision in `CACHE/bricklink_element_id_map_cache.yml`. Element IDs and color IDs must be ints; part IDs must stay strings, since 201 distinct part IDs in the cache carry a print or mould suffix (`11477pb179`) that cannot be coerced. The cache held 3493 element keys as int and 357 as str, with 252 elements present under both forms. The duplication was self-sustaining rather than self-correcting: `elementIDtoPartIDandColorID()` casts with `int()` and looks up an int key, so a str-keyed entry was never found, never updated, and never removed, and every lookup of an affected element cost an API call and wrote a second entry beside the existing one. Normalizing on load collapses the cache from 6341 to 6089 entries and is idempotent.
- `libbrick/wrappers/bricklink_wrapper.py::prefer_current_mould` resolves the five elements that survive normalization with two genuinely different part IDs (`306826` as both `3068` and `3068b`). BrickLink appends a letter chronologically when a mould changes, so the suffixed ID is the piece in current production and is the one kept. Only a plain-versus-one-trailing-letter pair is treated as a mould pair, so a print suffix is never mistaken for a mould revision, and the result no longer depends on which duplicate the loader reads first.
- `partIDandColorIDtoElementID()` now coerces `partID` to `str` on entry, replacing a commented-out `int()` cast that let callers write int part IDs into the cache. This was the source of the 50 duplicate entries whose values disagreed (`['3004', 11]` versus `[3004, 11]`).
- `partIDandColorIDtoElementID()` returns an int on every path. The cached-hit path already returned the stored int while both web paths returned `str(elementID)`, so the return type depended on cache state.
- `libbrick/image_cache.py` gains `prefer_print_resolution()`, `print_url_candidates()`, and `download_first_available()`. The label path now requests BrickLink's larger `.original` variant first and falls back to the plain URL, lifting minifig labels that were printing from 259x400 (roughly 179 dpi in the 1.45 x 1.95 inch label box) to 518x800 (roughly 357 dpi) where the variant exists.
- Added BrickEconomy as a minifig image source via `brickeconomy_minifig_url()`. It keys images on the BrickLink minifig ID (`resources/images/minifigs/<id>_large.jpg`), so unlike Rebrickable it needs no ID mapping. The slugged browser URL returns byte-identical content, so the derivable form is used.
- `download_largest_available()` replaces first-available selection on the label path. No minifig source dominates: BrickEconomy is a uniform 400x600 while BrickLink ranges from 214x320 user photographs to 603x801 catalog renders, so any fixed ordering picks a visibly worse print image on some items. All candidates are fetched once, which is cheap because results are cached per item.
- Both download helpers now require a `content-type` of `image/*`, not just HTTP 200. BrickEconomy soft-404s with 200 plus `text/html`, which would otherwise have been written to disk as a `.jpg` and failed later inside PIL with a confusing error.
- `libbrick/image_cache.py::_has_usable_alpha` fixes a latent no-op in `_trim_image`. The trim trusted the presence of an 'A' band, but BrickLink `.original` PNGs are RGBA with every alpha value at 255, so `alpha.getbbox()` returned the full frame and the crop did nothing instead of falling through to the background-color path. The check now requires a non-opaque pixel. Harmless in the normal flow because trimming runs on rembg output, but it would silently skip trimming any already-opaque RGBA input.
- Google Sheets set images now resolve through a wsrv.nl proxy chain instead of a bare CDN URL, giving true multi-source fallback: Rebrickable thumb, then Brickset thumb, then BrickLink. Verified by forcing the first source to a dead URL and confirming a real image still returns.
- Every proxy level applies `trim=10`, so a fallthrough is visually seamless. Without it the sources disagree on framing (Rebrickable square-padded, Brickset tight variable-aspect crop, BrickLink large PNG), and a row served by the fallback looked broken next to its neighbors even though the image loaded correctly. Trimming converges them because the inconsistency was the padding itself: after trim, 42620-1 measures 250x151 from Rebrickable and 240x144 from Brickset, aspect 1.66 versus 1.67.
- Added a parts/element formula chain led by rondotruck, then LEGO, then Rebrickable, all normalized. Verified that element `4649765`, a genuine rondotruck gap, falls through to LEGO and still renders.
- `devel/probe_image_cdns.py` gained set-chain and parts-chain checks (including forced-first-source-failure), a rondotruck probe, and a shared `wrap_proxy` helper.

### Decisions and Failures
- Documented color handling for parts imagery, since a wrong-color brick on a label looks authoritative and is worse than a missing image. BrickLink path letters are category and variant (`P`/`S`/`M` plus `N`/`L`/`T`/`O`), not color; color is its own URL segment and only parts have a meaningful one. Verified that part `3001` returns four genuinely different renders for red, black, white, and yellow, and that sets reject a color segment (`SN/5/75387-1.png` 404s, only `SN/0/...` exists).
- Verified that every wrong-color failure mode fails loudly rather than substituting a default: `PN/0/3001.png`, `PN/9999/3001.png`, and an omitted color segment all 404. A color mistake therefore surfaces as a failed download, never as a mislabeled brick. `devel/probe_image_cdns.py` now asserts both halves of this (four distinct color payloads, three bad-color 404s) so a future CDN change that starts serving defaults is caught.
- Recorded that element IDs encode part plus color plus mould variation, making the two identifier schemes asymmetric: element to (part, color) is a function, but (part, color) to element is a choice among mould revisions. Documented the existing conversion map `CACHE/bricklink_element_id_map_cache.yml` (declared `yml` in `bricklink_wrapper.py`, filled from the BrickLink `item_mapping/<elementID>` endpoint, gitignored), which holds both directions in one file keyed by shape: an integer element ID maps to `[partID, colorID]`, and a `"partID,colorID"` string maps back to an element.
- Quantified the reverse-direction loss from the live cache: 3598 forward entries cover 3507 distinct part-and-color pairs, of which 91 (about 2.6%) have more than one element ID, for example part `3009` color 1 mapping to both `300901` and `300951`. The reverse map keeps only the last element written per pair. Safe for imagery, since every candidate shares part and color and renders the same color brick, but not authoritative where the specific mould matters. The two directions are also populated asymmetrically (2491 reverse entries against 3507 pairs) because a reverse entry is written only when a lookup runs in that direction, so a missing reverse key means "not looked up yet", not "no such element".
- Counting the cache naively overstated it at 3850 forward entries, because keys appear in both integer and string form and the same element was counted twice. Deduplicating to integer keys gives 3598 and drops the multi-element pair count from 335 to 91.
- Root cause of the broken-image report: BrickLink returns HTTP 403 with a 118-byte HTML body to any request lacking a browser `User-Agent`. Repo code is unaffected because `libbrick/wrappers/bricklink_wrapper.py::image_exists` sends a Chrome `User-Agent` (lines 781-787); Google Sheets `IMAGE()` cannot set headers and so fails on every row. BrickLink is now documented as a server-side-only source.
- The BrickLink 403 masks real 404s. An earlier draft of this doc used `ItemImage/ST/0/<itemID>.png` for sets, which returns 403 unauthenticated and only reveals itself as 404 once browser headers are added. Correct set code is `SN`; `ST` and `SL` both 404. Lesson recorded in the doc: always probe BrickLink with a browser `User-Agent` when validating a pattern.
- `IFERROR(IMAGE(...))` is not a working fallback chain. `IMAGE()` fetches asynchronously, so the formula returns before the fetch resolves and a network failure surfaces afterward as a broken-image cell that `IFERROR` never observes. A chain with a broken first source fails uniformly rather than advancing. Fix is source ordering, not more `IFERROR` layers. `IFERROR` is likewise blind to a CDN answering 200 with a grey placeholder.
- Solved the fallback problem with a server-side image proxy (wsrv.nl) rather than accepting a single source. Its `default` parameter names a fallback image, resolved before anything returns, so the sheet never sees the failure. Fallbacks nest, verified to four levels, and the proxy sends its own headers, which unblocks BrickLink (368985 bytes through the proxy versus 403 direct). Cost is a dependency on a free third-party service; accepted because no scripting-free alternative offers fallback at all.
- Reordered the set chain to lead with Rebrickable rather than the smaller Brickset thumbnail. A throttled source fails every row simultaneously while a missing image costs one row, so throttle tolerance outranks payload size. Brickset rate-limits bulk hits, which is the most likely cause of the original mass failure given that direct probes found no missing images.
- Rejected an Apps Script custom function that resolved sources via `UrlFetchApp` with caching and transient-versus-missing classification. It was written and then deleted: the user requires a scripting-free solution, and the proxy chain meets that constraint.
- Two earlier claims in this changelog entry were wrong and are corrected here. First, the "63/63 coverage" figure counted any HTTP 200 as success; Brickset was later confirmed to 404 cleanly on missing IDs, so the number happened to be right for the wrong reason, but the method could not distinguish a placeholder from a photo. Second, the recommendation of a single Brickset source was wrong: it optimized for one CDN's failure mode instead of the general problem that every CDN has distinct gaps and distinct block behavior.
- rondotruck.com is the preferred **parts/element** source (LUGBULK sheets) and is never used for sets, where it is element-keyed and 404s on every set-ID form tried. It leads the parts chain on image-quality preference despite being the least durable source; the mitigation is depth, since two normalized fallbacks sit behind it and a disappearance degrades to LEGO artwork with no formula edit. Routed through the proxy because its `Mod_Security` rule keys on the agent string, which makes a direct call hostage to whatever agent Google sends.
- Corrected a measurement-method error that produced two wrong verdicts. Probing with the default python-requests User-Agent measures bot rules, not availability: rondotruck 406s python-requests but serves a Sheets-style agent perfectly, so it had been wrongly called dead. `devel/probe_image_cdns.py` now sends an explicit Sheets-style agent for the spreadsheet column. Re-verified under that agent, BrickLink genuinely does 403 the Sheets fetcher while serving empty-UA and Googlebot, so that conclusion survived for the right reason rather than by luck.
- Audited the label pipeline against the CDN findings and changed only the minifig source. Set labels were already correct: `set_img_url` is the Rebrickable full-size asset at 615 to 770 dpi in the label box. The spreadsheet and print paths must stay separate, since the thumbnail endpoints that suit a sheet (138 to 186 dpi) are far below print standard. The proxy is also unnecessary for print, because `image_cache.py` already sends its own browser `User-Agent` and does its own background removal and trim.
- Corrected a claim, and a shipped change, that rested on too small a sample. An earlier version of this entry stated that BrickLink's `.original` variant never 404s, based on seven items, and rewrote label URLs unconditionally on that basis. A 14-minifig survey found `4j012` and `gg001` return 404 for `.original`; since a failed fetch is fatal, that version would have broken label generation for exactly those items. Replaced with an ordered candidate list and first-available fetch, so no URL shape is assumed to exist.
- The same survey shows BrickLink minifig images are a mix of catalog renders and user photographs with no size guarantee: 7 of 14 fall below 300 dpi even at their best variant, and `hp001` is visibly a user photo (corner pixels 203,203,195 rather than studio white). The `.original` upgrade therefore improves resolution without guaranteeing print quality.
- Rebrickable minifig images are consistent where BrickLink's are not: 800x800 at 410 dpi with clean corners across every sampled fig ID. The URL is derivable from the fig ID alone, since the internal asset number in browser URLs is optional and returns identical bytes. Wiring it in is now a defensible improvement rather than a redundant one, but it still needs the `NOT IMPLEMENTED YET` Rebrickable minifig API plus an ID-mapping cache, and its 3D renders carry a drop shadow and a three-quarter angle that complicate `rembg` and vary framing. Recorded as a scoped option, not done silently.
- Measured BrickEconomy on a year-stratified sample (2009, 2014, 2019) taken from the BrickLink catalog rather than first-in-series IDs, which are the oldest and most photographed and bias a quality sample upward. Result is smaller than it first appears: BrickEconomy wins 3 of 11, covers 6 of 11, never covers a minifig BrickLink lacks, and skews old, since every 2019 ID it misses is one BrickLink already serves well. Critically it does not change how many minifigs clear 300 dpi (7 of 11 either way); it lifts the worst cases from roughly 150 dpi to 276 dpi. Recorded as a floor-raiser, not a fix.
- An intermediate comparison overstated BrickEconomy's advantage by fetching only BrickLink's plain variant while `.original` was available, making BrickEconomy appear to win 5 of 7. Re-run against BrickLink's best variant, the split was even. Recorded because the error type recurs in this work: comparing a chain against one tier of another chain.
- Corrected the claim that BrickLink set codes `ST` and `SL` both 404, after another agent reported `SL` working. The path shape matters more than the code letter: under `ItemImage/<code>/0/<id>` only `SN` works, but a bare `img.bricklink.com/SL/<itemID>.jpg` returns JPEG (800x313 for `75387-1`, 640x480 for `10220-1`) while the bare `SN` form 404s. Not adopted, since Rebrickable full-size is several times larger, but a 404 here means "wrong path shape", not "no image".
- Ruled out two further minifig sources. Brickset is not independent: its minifig page hotlinks `img.bricklink.com`, the same pixels from the same host. BrickOwl is 300x265 (about 136 dpi), 404s on a larger size segment, serves its catalog behind a Cloudflare 403, and embeds an internal asset number in the filename that is not derivable from either the BrickLink or BrickOwl ID.
- Left unfixed: set labels depend on Rebrickable with no fallback, and the sweep found three sets it lacks (`6313287-1`, `6346102-1`, `6346105-1`). Building a print-quality fallback chain was rejected as disproportionate, since the only alternatives for those rows are Brickset and BrickLink at 140 to 190 dpi, below print standard regardless.
- Corrected the claim that BrickLink is the only minifig image source. Rebrickable does serve minifig images, at `cdn.rebrickable.com/media/sets/fig-<NNNNNN>.jpg` and at print-grade size (`fig-000001` is 2180348 bytes). The earlier verdict came from probing `thumbs/minifigs/fig-<bricklinkID>.jpg`, which is the wrong namespace, and over-reading one 404 as proof of absence. The real obstacle is identity, not availability: Rebrickable keys minifigs by its own `fig-NNNNNN` number, and `getMinifigData()` / `getMinifigsFromSet()` in `libbrick/wrappers/rebrick_wrapper.py` are `NOT IMPLEMENTED YET` stubs, so no BrickLink-to-Rebrickable mapping exists. Not built: BrickLink `.original` already clears print standard at 357 dpi, so a second source would add an API dependency and an ID-mapping cache for no visible gain. Recorded as an available option should BrickLink access degrade. Brickset genuinely has no minifig images (three path shapes all 404).
- Restructured `docs/IMAGE_CDN_SOURCES.md` around the three item types (sets, minifigs, parts) with a namespace table at the top. The three are keyed differently (`75387-1`, `sw1333`, `6093459`) and never share a chain. The table exists to prevent the two namespace errors that actually occurred during this work: feeding a set ID to the element-keyed rondotruck and reading its 404s as an outage, and feeding a BrickLink minifig ID to Rebrickable and reading its 404 as absence.
- Corrected an earlier claim that Rebrickable honors arbitrary thumbnail sizes. It is adjustable within a range, not unbounded: 128 through 768 return exactly those pixels, while 1024 returns 404, placing the ceiling between 768 and 1024.
- Confirmed in production: the set formula renders every ID in the live sheet except `6313287-1` (Buildable 2x4 Red Brick), a promotional item with several competing catalog IDs. Closed as accepted rather than fixed. Resolving one ambiguous ID would cost more than the row is worth against a chain already at 99.7%, and further tuning would slow delivery of a system that is working. Perfect is the enemy of good.
- Switched the Rebrickable thumbnail size from `250x250p` to `256x256p` in both chains. Probing showed Rebrickable honors arbitrary dimensions rather than a fixed menu (128, 250, 256, 300, and 512 all return exactly those pixels, for sets and part elements alike), so a power of two is available for free. Costs roughly 4% more payload and suits FFT-based or mipmap-style processing should these images ever be used outside a spreadsheet. Trimmed output for 42620-1 is now 256x154 from Rebrickable against 240x144 from Brickset, aspect 1.66 versus 1.67, so cross-source framing stays consistent.
- Documented that mixed transparent and white image backgrounds come from LEGO's source assets, not the formula. Newer sets ship as renders with an alpha channel; older ones are photographs on a baked-in white studio background. Verified across all four sources that 31129-1 and 31109-1 have alpha nowhere, so no source order or proxy parameter can produce transparency for them. Options recorded are to keep the mix (current) or flatten everything onto white with `&bg=white&output=jpg` for uniformity; flattening onto the cell color was considered and rejected because it changes only the rows that already looked right.
- Recorded that Google caches `IMAGE()` results by URL, so a row can keep showing output from a previous formula version after an edit. Any harmless URL change produces a new cache key and forces a refetch. Worth checking before diagnosing a rendering complaint as a live failure.
- Dropped `w=250&h=250&fit=contain&cbg=white` from the proxy parameters after it painted white bars over colored cell backgrounds. Forcing a fixed box requires padding, padding needs a color, and an opaque canvas covers the cell on any image whose aspect does not match the box. The bug was aspect-dependent (wide sets showed bars, tall sets filled the box and looked correct), which reads as "some images are broken" rather than "the formula pads." Bare `trim=10` needs no padding at all; a transparent variant (`cbg=none&output=png`) is documented for cases that genuinely need uniform dimensions.
- Rejected a suggestion to nest the proxy inside `IFERROR(IMAGE(...))` on the theory that a real 404 from the proxy makes `IFERROR` cascade. A real HTTP status was never the missing ingredient: BrickLink returned a real 403 on every row of the original chain and still did not cascade, because the failure surfaces at render time after the formula returns. The `default=` parameter makes the question moot and is used instead.
- Full sweep over the 366-ID inventory: Brickset thumb 365/366 (99.7%), Brickset full 365/366, Rebrickable thumb 363/366 (99.2%), BrickLink 363/366. Union of chain sources is 365/366 = 99.7%. The gaps differ between sources (Rebrickable and BrickLink both miss `6346102-1` and `6346105-1`, which Brickset serves), which is the concrete justification for a chain over any single source. Only `6313287-1` is missing everywhere.
- Rebrickable full-size set images average 4.6 MB, roughly 550x the Brickset thumbnail. Documented as unsuitable for bulk spreadsheet use; a 100-row sheet would pull near half a gigabyte per recalculation.
- Minifigs have no spreadsheet-usable image source. BrickLink is the only working pattern and it hotlink-blocks; `ItemImageT/MN/0/<itemID>.t1.jpg` 404s and Rebrickable serves nothing at `thumbs/minifigs/fig-<itemID>.jpg`. Recorded so the dead ends are not re-probed.
- Formulas key on the variant-suffixed item ID (column D, `75387-1`) rather than the bare set ID (column C, `75387`). Every CDN 404s on the bare number, and reconstructing D as `C&"-1"` is wrong for re-releases and regional variants.
- Noted but not changed: `libbrick/price_export.py` builds the BrickLink `.original` minifig variant (454 KB) where the plain variant (131 KB) shows identical subject matter. Left alone because the export path validates server-side and size is not currently a constraint there.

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
