# Image CDN sources

Reference for every LEGO image CDN this repo touches: URL patterns, which
sources survive an unauthenticated request, measured payload sizes, and a
Google Sheets formula that genuinely falls through from one CDN to the next.

Every CDN has its own gaps and its own failure modes, so the goal is not
picking a winner. The goal is a chain where any one source failing costs
nothing.

Re-measure with [devel/probe_image_cdns.py](../devel/probe_image_cdns.py)
rather than trusting the numbers here indefinitely.

## Three item types, three namespaces

The three item types are keyed differently and have different sources. A source
that works for one is usually meaningless for another, so they never share a
chain.

| Type | Key | Example | Sources | Spreadsheet chain |
| --- | --- | --- | --- | --- |
| Sets | item ID with variant | `75387-1` | Rebrickable, Brickset, BrickLink | [Set images](#set-images) |
| Minifigs | BrickLink minifig ID | `sw1333` | BrickLink (Rebrickable needs an ID map) | [Minifig images](#minifig-images) |
| Parts | LEGO element ID | `6093459` | rondotruck, LEGO, Rebrickable, BrickLink | [Part and element images](#part-and-element-images) |

Two mistakes this table exists to prevent, both of which happened during the
investigation:

- Feeding a set ID to a parts source. rondotruck 404s on every set-ID form
  because it is element-keyed, which briefly read as "the site is down".
- Feeding a BrickLink minifig ID to Rebrickable. It 404s because Rebrickable
  uses its own `fig-NNNNNN` numbering, which briefly read as "Rebrickable has no
  minifig images". It does.

For print resolution across all three, see
[Print and label images](#print-and-label-images).

## Two failure modes that look identical

Most confusion here comes from treating all failures as "missing image". They
are not the same and they need different handling.

| Failure | Cause | Recovers on its own | Looks like |
| --- | --- | --- | --- |
| Missing | CDN has no image for that ID | no | 404 |
| Blocked | CDN refuses this client | yes | 403, 406, 429 |

A blocked source fails **every row at once**, which is catastrophic and easy to
misdiagnose as "the CDN is missing lots of sets". A missing image affects one
row. Ordering the chain for throttle tolerance therefore matters more than
ordering it for coverage.

### The hotlink block

BrickLink returns HTTP 403 with a 118-byte HTML body to any request without a
browser `User-Agent`:

| Request | Status | Body |
| --- | --- | --- |
| no headers | 403 | 118 bytes, `text/html` |
| browser `User-Agent` | 200 | 347 KB, `image/png` |

Repo code is unaffected because
[libbrick/wrappers/bricklink_wrapper.py](../libbrick/wrappers/bricklink_wrapper.py)
`image_exists()` sends a Chrome `User-Agent`. Google Sheets `IMAGE()` cannot set
headers, so BrickLink is unusable directly from a formula. It becomes usable
again through a proxy, which is one reason the recommended formula uses one.

This block also masks real 404s: a wrong BrickLink path returns 403 when
unauthenticated and only reveals itself as 404 once headers are added. Always
probe BrickLink with a browser `User-Agent` when validating a pattern. That trap
cost this document one wrong URL already (`ST` instead of `SN`).

wsrv.nl and rondotruck.com apply the same kind of block (403 and 406
respectively) to non-browser clients.

## Why IFERROR cannot build a fallback chain

`IMAGE()` fetches asynchronously. The formula returns before the fetch
resolves, so a 404, a 403, or a rate-limit response surfaces afterward as a
broken-image cell. There is no formula-level error for `IFERROR` to catch.

Consequence: a nested `IFERROR(IMAGE(a), IMAGE(b))` chain does **not** advance
to `b` when `a` fails. It shows a broken cell. Observed directly: a chain led by
BrickLink broke every row and never fell through, because BrickLink 403s every
row. Adding more `IFERROR` layers cannot fix this at any depth.

Real fallback requires something that resolves the fetch synchronously and
reports status. Without scripting, that means an image proxy.

## The working approach: proxy-level fallback

[wsrv.nl](https://wsrv.nl) (formerly images.weserv.nl) fetches an image
server-side and accepts a `default` parameter naming a fallback image to serve
when the primary fails. The proxy resolves the fallback before returning
anything, so the sheet receives one image and never sees the failure.

Three properties make this the right tool:

- **Real fallback.** The fallthrough happens server-side, where status codes
  exist.
- **Chainable.** A `default` may itself be another wsrv.nl URL, giving N levels.
  Verified to four levels.
- **Unblocks BrickLink.** The proxy sends its own headers, so a source that
  403s Google's fetcher returns 200 through the proxy. Measured: BrickLink
  368985 bytes through the proxy versus 403 direct.

It also caches, which reduces the repeated per-row fetching that triggers
throttling in the first place.

### Verified fallthrough

With the first source deliberately pointed at a dead URL, the chain still
returned a real image:

```
75387-1     ok  200   46.3 KB  image/png
75573-1     ok  200   10.0 KB  image/jpeg
60441-1     ok  200   91.1 KB  image/png
forced-miss ok  200    7.3 KB  image/jpeg
```

The `forced-miss` row is the proof: source 1 was broken, and the image came
from source 2.

### Measured coverage

Full sweep over 366 real inventory set IDs, taken from a local
`inventory-2026_jul_31.csv` (untracked working data, not committed):

| Source | Coverage | Avg size |
| --- | --- | --- |
| Brickset thumb | 365/366 = 99.7% | 13.1 KB |
| Brickset full | 365/366 = 99.7% | 67.1 KB |
| Rebrickable thumb | 363/366 = 99.2% | 37.2 KB |
| BrickLink | 363/366 = 99.2% | 414.9 KB |

**Covered by at least one chain source: 365/366 = 99.7%.**

The gaps are not the same gaps, which is the whole argument for a chain:
Rebrickable and BrickLink both miss `6346102-1` and `6346105-1`, while Brickset
serves them. Only `6313287-1` is missing everywhere.

Confirmed in production: the formula renders every set in the sheet except
`6313287-1` (Buildable 2x4 Red Brick), a promotional item that carries several
competing IDs across the catalogs. That one is a closed matter, not an open
bug. Chasing a single ID with an ambiguous identity would cost more than the
row is worth, and the chain is already at 99.7%. Perfect is the enemy of good.

Note the ordering tension this exposes: Brickset has the best coverage and the
smallest payload, yet it is second in the chain because it throttles under bulk
load. Coverage is nearly identical across sources, so throttle tolerance is the
tiebreaker that actually matters.

### Do not rely on IFERROR even with the proxy

A tempting variant puts the proxy inside a nested `IFERROR(IMAGE(...))` chain,
reasoning that the proxy returns a real 404 so `IFERROR` can catch it. Treat
that as unverified.

A real HTTP error status was never the missing ingredient. BrickLink returned a
real 403 on every row of the original chain and it still did not cascade,
because the failure surfaces at render time, after the formula has returned.
The `default=` parameter avoids the question entirely: fallthrough happens
inside the proxy, and the sheet receives exactly one already-resolved image.

## Set images

Chain order, and why:

| Order | Source | Pattern | Size | Rationale |
| --- | --- | --- | --- | --- |
| 1 | Rebrickable thumb | `https://cdn.rebrickable.com/media/thumbs/sets/<itemid>.jpg/256x256p.jpg` | 47.0 KB | throttle tolerant |
| 2 | Brickset thumb | `https://images.brickset.com/sets/small/<itemID>.jpg` | 8.3 KB | smallest, but rate-limits bulk hits |
| 3 | BrickLink | `https://img.bricklink.com/ItemImage/SN/0/<itemID>.png` | 347.2 KB | covers gaps, proxy-only |

Rebrickable leads despite being roughly 5x larger than the Brickset thumbnail.
A throttled source fails every row simultaneously, and that outweighs payload
size. Brickset is demonstrably prone to throttling under bulk load.

Other set patterns, not in the chain:

| Source | Pattern | Size | Note |
| --- | --- | --- | --- |
| Brickset full | `https://images.brickset.com/sets/images/<itemID>.jpg` | 44.4 KB | larger sibling of source 2, same host and same throttling |
| Rebrickable full | `https://cdn.rebrickable.com/media/sets/<itemid>.jpg` | 4600.3 KB | roughly 550x the Brickset thumbnail; a 100-row sheet pulls near half a gigabyte |

Notes:

- BrickLink exposes set images under two unrelated path shapes, and the shape
  matters more than the code letter. Under `ItemImage/<code>/0/<id>`, `SN`
  works while `ST` and `SL` 404. There is also a bare `img.bricklink.com/SL/<itemID>.jpg`
  which works and returns JPEG (800x313 for `75387-1`, 640x480 for `10220-1`),
  while the matching bare `SN` 404s. Neither is worth adopting for sets, since
  Rebrickable full-size is several times larger, but a 404 here means "wrong
  path shape", not "no image".
- Rebrickable's thumbnail size is adjustable within a range, not a fixed menu
  and not unbounded. The `<W>x<H>p` segment is honored at 128, 250, 256, 300,
  512, 600, 640, and 768, returning exactly those pixels for sets and part
  elements alike. `1024` returns 404, so the ceiling sits between 768 and
  1024. This repo uses `256x256p` for spreadsheet images: a power of two,
  which suits FFT-based and mipmap-style processing, at a payload cost of
  roughly 4% over 250. For print, do not use this endpoint at all; see the
  print section below.
- Rebrickable paths are case sensitive, so lowercase the ID.
- All patterns need the variant suffix. Bare `75387` 404s everywhere;
  `75387-1` works.
- Brickset 404s cleanly for genuinely missing IDs rather than serving a
  placeholder, so a 200 from Brickset can be trusted.

## The formula

Columns assumed:

| Column | Contents | Example |
| --- | --- | --- |
| C | set ID, no variant | `75387` |
| D | item ID, with variant | `75387-1` |

Only column D is used. Every CDN keys on the variant-suffixed ID.

Three-source chain, Rebrickable then Brickset then BrickLink, with every
source normalized to the same trimmed appearance:

```
=IF($D2="","",IMAGE("https://wsrv.nl/?url="&ENCODEURL("https://cdn.rebrickable.com/media/thumbs/sets/"&LOWER($D2)&".jpg/256x256p.jpg")&"&trim=10&default="&ENCODEURL("https://wsrv.nl/?url="&ENCODEURL("https://images.brickset.com/sets/small/"&$D2&".jpg")&"&trim=10&default="&ENCODEURL("https://wsrv.nl/?url="&ENCODEURL("https://img.bricklink.com/ItemImage/SN/0/"&$D2&".png")&"&trim=10")),1))
```

`ENCODEURL` percent-encodes each nested URL so the proxy reads it as a single
parameter value. The double encoding of the inner chain is intentional and
correct: the proxy decodes one layer when reading `default`.

### Why the normalization matters

Without it, a fallthrough is visually obvious, because the sources do not agree
on framing:

| Source | Native framing |
| --- | --- |
| Rebrickable thumb | square, padded to 256x256 |
| Brickset thumb | tight crop, variable aspect ratio |
| BrickLink | large PNG, its own padding |

A row served by source 2 therefore looked different from its neighbors served
by source 1, which reads as a broken row even though the image loaded fine.

`&trim=10` alone fixes it. Trimming is what actually converges the sources,
because the inconsistency *was* the padding: strip each CDN's own margin and
the remaining content-tight images agree closely on aspect ratio.

Measured for 42620-1 after trim: Rebrickable 256x154, Brickset 240x144. Aspect
1.66 versus 1.67, visually identical framing from two very differently padded
originals.

### Do not force a fixed box

An earlier version of this formula added `&w=256&h=256&fit=contain&cbg=white`
to normalize dimensions as well. **Do not do this.** Forcing a fixed box
requires padding, and padding has to be some color, so every image whose aspect
does not match the box gets opaque bars painted over the cell background. On a
sheet with colored row banding this looks like a rendering bug: white bars above
and below the artwork on wide sets, while tall sets happen to fill the box and
look fine.

The failure is aspect-dependent, which makes it easy to misread as "some images
are broken" rather than "the formula pads."

If uniform dimensions are genuinely wanted, use a transparent canvas so the cell
shows through:

```
&trim=10&w=256&h=256&fit=contain&cbg=none&output=png
```

That returns RGBA at a constant 256x256. Otherwise prefer bare `&trim=10` and
let `IMAGE(...,1)` fit each image to the cell.

Raise `trim` above 10 to strip a noisy border more aggressively, but note that
trimming too hard bites into artwork that reaches the edge.

### Mixed transparent and white backgrounds

Some rows show the cell color around the artwork while others show a white
rectangle. This is a property of LEGO's source assets, not of the formula.

Newer sets ship as renders with a real alpha channel; older ones are
photographs on a white studio background, where the white is baked into the
pixels. Measured across all four sources:

| Set | Rebrickable thumb | Rebrickable full | Brickset | BrickLink |
| --- | --- | --- | --- | --- |
| 31140-1 | transparent | transparent | white | white |
| 43027-1 | colored | white | white | white |
| 31129-1 | white | white | white | white |
| 31109-1 | white | white | white | white |

For 31129-1 and 31109-1 **no source has alpha**, so no source order and no
proxy parameter can produce transparency. Recovering it would require
chroma-keying the white away, which wsrv.nl does not offer and which would eat
white bricks anyway.

Two honest options:

- **Keep the mix (current).** Transparent wherever the asset allows. Most sets
  in the sample have alpha via Rebrickable, so most rows blend with the cell.
- **Force uniform white.** Append `&bg=white&output=jpg` at every level to
  flatten alpha onto white. Every row becomes a consistent white box. This
  trades the nicer look for uniformity.

`&bg=` accepts any color, so `&bg=DCE9D5` would flatten alpha onto a matching
cell green. That does not help here: it changes only the images that already
looked correct, while the baked-white ones stay white.

### Stale images after a formula change

Google caches `IMAGE()` results by URL, so editing the formula does not always
refresh a row that was fetched under the old one. A row still showing the old
white-padded render is a cache artifact, not a live failure. Changing the URL
in any harmless way (adding a parameter, altering `trim` by one) produces a new
cache key and forces a refetch.

### Adding a fourth source

The pattern is regular. Each additional level wraps the previous one:

```
https://wsrv.nl/?url=<ENCODED source1>&default=<ENCODED chain for sources 2..n>
```

Verified working to four levels. Since sources come and go, adding one later is
an edit to a single cell formula, then fill down.

## Minifig images

Minifigs are keyed by BrickLink minifig ID (`sw1333`).

| Source | Pattern | Size | Sheets UA |
| --- | --- | --- | --- |
| BrickLink plain | `https://img.bricklink.com/ItemImage/MN/0/<itemID>.png` | 131.2 KB | 403 |
| BrickLink original | `https://img.bricklink.com/ItemImage/MN/0/<itemID>.original.png` | 454.3 KB | 403 |

BrickLink hotlink-blocks, so a spreadsheet needs the proxy here exactly as it
does for BrickLink set images. Use `.original` for print (see the print
section) and either for a sheet.

### BrickLink minifig images are inconsistent

This is the most important fact about minifigs, and it is invisible if you
sample one ID. BrickLink minifig images are a mix of catalog renders and
user-submitted photographs, with no size guarantee and no guarantee that the
`.original` variant exists at all.

Sampled across 14 IDs spanning themes and eras, taking the best available
variant for each:

| Minifig | plain | .original | Best dpi |
| --- | --- | --- | --- |
| twn001 | 300x399 | 602x801 | 411 |
| trn001 | 300x400 | 599x799 | 410 |
| zip001 | 300x400 | 600x800 | 410 |
| col001 | 300x400 | 599x798 | 409 |
| sh0001 | 269x400 | 537x800 | 370 |
| sw1333 | 259x400 | 518x800 | 357 |
| adv001 | 300x343 | 525x600 | 308 |
| njo0001 | 245x400 | 367x599 | 253 |
| tnt050 | 300x400 | 360x480 | 246 |
| sw0002 | 270x400 | 270x400 | 186 |
| hp001 | 260x404 | 260x404 | 179 |
| cty0001 | 263x350 | 263x350 | 179 |
| 4j012 | 248x400 | **HTTP 404** | 171 |
| gg001 | 240x320 | **HTTP 404** | 164 |

Two findings that must not be forgotten:

- **`.original` is not always present.** 2 of 14 return 404. Requesting only the
  upgraded URL breaks those items outright, since `download_first_available()`
  treats a failed fetch as fatal. This is why the label path sends an ordered
  candidate list rather than a rewritten URL.
- **Half the sample is below print standard.** 7 of 14 fall under 300 dpi even
  at their best, and `hp001` is plainly a user photo (corner pixels 203,203,195
  rather than studio white, with visible background noise).

An earlier draft of this document generalized from `sw1333` alone and concluded
BrickLink minifig images were reliable, flat, catalog-style renders. That was a
sample-size-one error.

### Rebrickable minifig images

Recorded because an earlier version of this document claimed Rebrickable had
none. That came from probing `thumbs/minifigs/fig-<bricklinkID>.jpg`, the wrong
namespace, and over-reading one 404 as proof of absence.

Rebrickable serves minifig images, and unlike BrickLink they are consistent.
Sampled across 8 fig IDs, every available one returned 800x800 at 410 dpi with
clean corners.

The URL is derivable from the fig ID alone; the internal asset number that
appears in browser URLs (`.../fig-014987/140549.jpg/800x800p.jpg`) is optional
and returns identical bytes:

| Form | Result |
| --- | --- |
| `https://cdn.rebrickable.com/media/thumbs/sets/fig-<NNNNNN>.jpg/800x800p.jpg` | 800x800, 56952 B |
| `https://cdn.rebrickable.com/media/sets/fig-<NNNNNN>.jpg` | 800x800, 226044 B |

The obstacle is identity, not availability or URL construction. Rebrickable keys
minifigs by its own `fig-NNNNNN` number, unrelated to BrickLink's `sw1333`, and
the repo has no mapping: `getMinifigData()` and `getMinifigsFromSet()` in
[libbrick/wrappers/rebrick_wrapper.py](../libbrick/wrappers/rebrick_wrapper.py)
are `NOT IMPLEMENTED YET` stubs.

Style differs as well, which matters for `rembg`. BrickLink catalog images are
flat, straight-on, on white. Rebrickable images are 3D renders at a three-quarter
angle with a drop shadow. The shadow is extra work for background removal and
the angle varies framing between rows, so Rebrickable is not automatically
better for labels despite the higher and more predictable resolution.

Given the survey above, wiring in Rebrickable is now a defensible improvement
rather than a redundant one: it would lift the 7-of-14 that currently print
below standard. It requires implementing the Rebrickable minifig API and an ID
mapping cache, so it is recorded as a scoped option, not done silently.

### BrickEconomy, keyed on the BrickLink ID

The one alternate minifig source that needs no ID mapping. BrickEconomy keys
minifig images on the BrickLink ID directly:

```
https://www.brickeconomy.com/resources/images/minifigs/<bricklinkID>_large.jpg
```

The longer slugged form seen in a browser
(`/images/minifigs/sw1333/lego-darth-maul-minifigure-xlarge.jpg`) returns
byte-identical content, so the derivable form above is sufficient. Only
`_large` and `_medium` are real; `_small` and `_xlarge` return a soft-404.

Its value is consistency. Every hit is 400x600, about 276 dpi in the label box,
a clean catalog render on white. BrickLink by contrast ranges from 214x320 user
photographs to 603x801 catalog images.

Measured on a year-stratified sample (2009, 2014, 2019) drawn from the
BrickLink catalog rather than first-in-series IDs, comparing BrickEconomy
against BrickLink's best available variant:

| Minifig | Year | BrickLink best | BrickEconomy | Winner |
| --- | --- | --- | --- | --- |
| agt025 | 2009 | 240x320 (164) | 400x600 (276) | BE |
| cas101b | 2009 | 302x401 (206) | none | BL |
| sp104 | 2009 | 600x800 (410) | 400x600 (276) | BL |
| sw0175a | 2009 | 214x320 (148) | 400x600 (276) | BE |
| frnd0058 | 2014 | 600x800 (410) | none | BL |
| cty0448 | 2014 | 582x800 (401) | 400x600 (276) | BL |
| sw0528 | 2014 | 240x320 (164) | 400x600 (276) | BE |
| frnd0290 | 2019 | 600x800 (410) | none | BL |
| njo0548 | 2019 | 600x797 (409) | none | BL |
| sh0539 | 2019 | 522x800 (360) | none | BL |
| cty0963 | 2019 | 603x801 (411) | 400x600 (276) | BL |

Read this carefully, because the headline is smaller than it looks:

- BrickEconomy wins 3 of 11, always where BrickLink serves a small photograph.
- BrickEconomy covers 6 of 11; it never covers a minifig BrickLink lacks.
- Coverage skews old. Every 2019 ID missing from BrickEconomy is one BrickLink
  serves well, and BrickLink's own quality improves in later years.
- **It does not raise the count above 300 dpi.** BrickLink alone reaches 300 dpi
  on 7 of 11; adding BrickEconomy still gives 7 of 11. What it does is lift the
  worst cases from roughly 150 to 165 dpi up to 276 dpi, which is a real
  improvement in a bad image but still under print standard.

So BrickEconomy is a floor-raiser, not a fix. It is in the candidate list
because a 276 dpi catalog render beats a 148 dpi user photograph, not because it
solves the print-resolution problem.

Note it soft-404s: a missing image returns HTTP 200 with `text/html`. Any
consumer must check the content type, which is why `download_largest_available()`
does.

### Sources that are not sources

| Candidate | Why not |
| --- | --- |
| Brickset | Not independent. `brickset.com/minifigs/sw1333` hotlinks `img.bricklink.com/ItemImage/MN/0/sw1333.png`, the same pixels from the same host. |
| BrickOwl | Too small and undiscoverable. `img.brickowl.com/files/image_cache/large/...` is 300x265 (about 136 dpi), the `original` size segment 404s, the catalog page returns 403 behind Cloudflare, and the filename embeds an internal asset number (`1863771`) not derivable from `sw1333` or the BrickOwl ID `1405220`. |
| `ItemImageT/MN/0/<itemID>.t1.jpg` | 404s. |

Useful for cross-referencing even so: a Rebrickable minifig page lists the
external IDs (BrickLink `sw1333`, BrickOwl `1405220`, Brickset `sw1333`), which
is one route to building the mapping described above.

## Part and element images

Parts and elements are keyed by element ID, a different namespace from sets.
These are the LUGBULK-style sheets.

| Rank | Source | Pattern | Size | Sheets UA |
| --- | --- | --- | --- | --- |
| 1 | rondotruck | `https://rondotruck.com/parts/<elementID>.jpg` | 1.3 KB | 200 |
| 2 | LEGO | `https://www.lego.com/cdn/product-assets/element.img.lod5photo.192x192/<elementID>.jpg` | 3.9 KB | 200 |
| 3 | Rebrickable | `https://cdn.rebrickable.com/media/thumbs/parts/elements/<elementID>.jpg/256x256p.jpg` | 7.3 KB | 200 |
| 4 | BrickLink | `https://img.bricklink.com/ItemImage/PN/<colorID>/<partID>.png` | 16.4 KB | 403 |

rondotruck leads on image quality preference. It is also the least durable
source here, so it is placed first behind a chain deep enough to absorb its
disappearance rather than being avoided.

Note this ranking differs from `build_image_urls()` and `pick_valid_image_url()`
in [libbrick/price_export.py](../libbrick/price_export.py), which start at LEGO
and do not know about rondotruck. The Python path validates server-side with
browser headers, so it has different constraints; the divergence is intentional
and not a bug.

### Color correctness

Printing a red brick next to a label that says black is worse than printing no
image, because a wrong image looks authoritative. This section records how color
is carried, and what happens when it is wrong.

**BrickLink path anatomy.** The letters are category and variant, not color:

```
img.bricklink.com/ItemImage/<category><variant>/<colorID>/<itemID>.png
```

| Segment | Meaning | Values seen |
| --- | --- | --- |
| category | item type | `P` part, `S` set, `M` minifig |
| variant | image size | `N` normal, `L` large, `T` thumbnail, `O` original |
| colorID | color, parts only | real ID for parts; always `0` for sets and minifigs |

Color lives in its own segment and only parts have a meaningful one. Verified
on part `3001` (Brick 2 x 4), where each color ID returns a genuinely different
render:

| Color | URL segment | Result |
| --- | --- | --- |
| Red | `PN/5/3001.png` | 200, distinct image |
| Black | `PN/11/3001.png` | 200, distinct image |
| White | `PN/1/3001.png` | 200, distinct image |
| Yellow | `PN/3/3001.png` | 200, distinct image |

Sets and minifigs have no color dimension: `SN/5/75387-1.png` 404s and only
`SN/0/...` exists. The legacy `img.bricklink.com/SL/<setID>.jpg` shape has no
color slot at all.

**Element-based sources carry color implicitly.** LEGO, Rebrickable elements,
and rondotruck are keyed by element ID. An element ID encodes part plus color
plus mould variation, so it identifies a specific part in a specific color with
no color argument needed or accepted. Verified on the same 2 x 4 brick mould:
element `300121` renders red, element `300126` renders black.

The two schemes therefore express the same information differently:

| Scheme | Color carried by | Used by |
| --- | --- | --- |
| part + color | two explicit URL segments | BrickLink `PN/<colorID>/<partID>` |
| element | folded into a single ID | LEGO, Rebrickable elements, rondotruck |

### Converting between the two schemes

Conversion runs through a dedicated on-disk map,
`CACHE/bricklink_element_id_map_cache.yml`, declared as `yml` in
[libbrick/wrappers/bricklink_wrapper.py](../libbrick/wrappers/bricklink_wrapper.py)
and populated from the BrickLink `item_mapping/<elementID>` endpoint. `CACHE` is
gitignored, so the file is a local accumulation, not repo content.

One file holds both directions, distinguished by key shape:

| Key | Value | Direction |
| --- | --- | --- |
| `300901` (element ID) | `[3009, 1]` | element to part and color |
| `"3009,1"` (part,color string) | `300901` | part and color to element |

Two properties matter when using it.

**The reverse direction is lossy.** Because an element ID also encodes mould
variation, one part-and-color pair can have several element IDs. Element to
(part, color) is a function; (part, color) to element is a choice among mould
revisions. Measured on the current cache: 3598 forward entries covering 3507
distinct part-and-color pairs, of which **91 pairs (about 2.6%) have more than
one element ID**. Examples: part `3009` color 1 maps to both `300901` and
`300951`; part `61678` color 5 maps to `6045937` and `6583512`.

The reverse map stores a single element per pair, so it silently keeps whichever
was written last. That is safe for imagery, because every candidate element
shares the same part and color and therefore renders the same color brick. It is
not safe to treat as an authoritative identifier for anything where the specific
mould matters.

**The two directions are not populated symmetrically.** There are 2491 reverse
entries against 3507 distinct pairs, because a reverse entry is only written
when a lookup happens in that direction. A missing reverse key means "not looked
up yet", not "no such element".

Both directions are written together in `elementIDtoPartIDandColorID()`, which is
why the counts drift apart rather than one being a strict subset of the other.

**Every wrong-color failure mode fails loudly.** This is the reassuring part:
no source was found that silently substitutes a default color.

| Request | Result |
| --- | --- |
| `PN/0/3001.png` (placeholder color) | 404 |
| `PN/9999/3001.png` (nonexistent color) | 404 |
| `PN/3001.png` (color segment omitted) | 404 |

A missing or invalid color yields no image rather than the wrong image, so a
color mistake surfaces as a failed download instead of a mislabeled brick.

**Where the real risk lives: upstream, not in the CDN.** Since the CDNs refuse
to guess, a wrong-color label can only come from supplying the wrong identifier.
Two rules follow:

- Never mix the two identifier schemes for one item. A part ID alone does not
  identify an image; it needs its color ID. An element ID needs neither and must
  not be paired with one.
- Never fall back from an element-keyed source to a part-keyed source without
  carrying the color through, and never substitute a default color to make a
  URL resolve.

`build_image_urls()` in [libbrick/price_export.py](../libbrick/price_export.py)
already follows this: it emits the LEGO and Rebrickable URLs only when
`element_id` is present, and the BrickLink URL only when both `part_id` and
`color_id` are present, returning an empty string rather than guessing. Keep
that shape when adding sources.

### Parts formula

Element ID in column C, rondotruck first, then LEGO, then Rebrickable:

```
=IF($C2="","",IMAGE("https://wsrv.nl/?url="&ENCODEURL("https://rondotruck.com/parts/"&$C2&".jpg")&"&trim=10&default="&ENCODEURL("https://wsrv.nl/?url="&ENCODEURL("https://www.lego.com/cdn/product-assets/element.img.lod5photo.192x192/"&$C2&".jpg")&"&trim=10&default="&ENCODEURL("https://wsrv.nl/?url="&ENCODEURL("https://cdn.rebrickable.com/media/thumbs/parts/elements/"&$C2&".jpg/256x256p.jpg")&"&trim=10")),1))
```

Verified: element `6093459` serves from rondotruck, and `4649765` (a genuine
rondotruck gap) falls through to LEGO and still renders.

Routing rondotruck through the proxy is deliberate. Its `Mod_Security` rule
keys on the agent string, so a direct call is hostage to whatever agent Google
sends today; the proxy presents its own and removes that variable.

### rondotruck.com, parts only

Preferred source for **parts and elements** (the LUGBULK sheets), and the
reason its quirks are documented in detail.

**Never for sets.** It is element-keyed and 404s on every set-ID form tried
(`75387-1`, `75387`, and a `/sets/` path). No header tuning changes this; the
namespace is simply different.

It is alive but fragile. The record, since it is easy to misdiagnose:

- Its 406 is a `Mod_Security` bot rule that blocks **specific** agent strings,
  not a general block. Measured: `python-requests` 406; empty UA, curl,
  Chrome, Googlebot, and a GoogleDocs-style agent all 200.
- Files appear frozen since 2019 and the domain now redirects to a trailer
  business, so this is abandoned infrastructure that happens to keep serving.
- Coverage is holed: element `6093459` returns 200, `4649765` returns 404.

Its images are preferred on appearance, which is why it leads the parts chain
despite being the least durable source. The mitigation is depth: two normalized
fallbacks sit behind it, and a full disappearance degrades to LEGO artwork
without a formula edit.

Scope note: rondotruck appears in exactly one sheet on this account, a 2024
LUGBULK picks sheet. It is a parts-sheet source, not general infrastructure.

### Methodology warning

The rondotruck 406 is the clearest example of a trap that produced two wrong
conclusions in this document already: **probing with the wrong User-Agent
measures the wrong thing.**

| Host | python-requests | Google Sheets agent | empty / Googlebot |
| --- | --- | --- | --- |
| BrickLink | 403 | 403 | 200 |
| rondotruck | 406 | 200 | 200 |
| Brickset | 200 | 200 | 200 |
| Rebrickable | 200 | 200 | 200 |

A python-requests probe declares rondotruck dead when it is not, and would
declare BrickLink dead for the right reason by accident. Only the middle column
predicts spreadsheet behavior. `devel/probe_image_cdns.py` sends that agent
explicitly for exactly this reason.

Caveat: Google does not publish the fetcher's exact agent string, so the middle
column is a close approximation rather than ground truth. This is another
argument for routing through a proxy, which makes the question moot.

## Dependency and risk

The formula depends on wsrv.nl, a free third-party proxy. That is a real
tradeoff, accepted because no scripting-free alternative provides fallback at
all.

- If wsrv.nl blocks Google's fetcher or goes down, images stop. The failure is
  visible and total, not silent.
- Self-hosting is possible; wsrv.nl is open source.
- The scripting-free alternative without a proxy is a single source with no
  fallback, which is what this document previously recommended and what failed
  in practice.

## Print and label images

The label pipeline inverts every tradeoff on this page. Payload size is
irrelevant, thumbnails are disqualifying, and the proxy is unnecessary because
[libbrick/image_cache.py](../libbrick/image_cache.py) controls its own request
headers, does its own background removal with `rembg`, and does its own trim and
aspect crop in `process_image()`.

Only one thing matters: pixels.

The label image box is 1.45 x 1.95 inches
(`LABEL_IMAGE_WIDTH_IN`, `LABEL_IMAGE_HEIGHT_IN`), so 300 dpi print quality
needs roughly 435 x 585 pixels.

### Measured print resolution

| Item | Source | Pixels | Effective dpi | Verdict |
| --- | --- | --- | --- | --- |
| set 75387-1 | Rebrickable full | 3839x1501 | 770 | good |
| set 75387-1 | BrickLink `SN` | 800x313 | 161 | too low |
| set 75387-1 | Brickset full | 690x270 | 138 | too low |
| set 31129-1 | Rebrickable full | 1600x1199 | 615 | good |
| minifig sw1333 | BrickLink plain | 259x400 | 179 | too low |
| minifig sw1333 | BrickLink `.original` | 518x800 | 357 | good |

Sets were already correct: `set_img_url` comes from the Rebrickable API and is
the full-size asset, comfortably above 300 dpi. Note that the Brickset and
Rebrickable **thumbnail** endpoints used by the spreadsheet formula are far
below print standard, so the two paths must not be unified.

Minifigs were not. `get_cached_image()` now builds a candidate list with
`print_url_candidates()` (BrickLink `.original`, BrickEconomy, BrickLink plain)
and fetches with `download_largest_available()`, both in
[libbrick/image_cache.py](../libbrick/image_cache.py). This affects the label
path only; spreadsheet behavior is untouched.

Two design points, each forced by measurement rather than chosen:

- **Candidates, not a rewritten URL.** An earlier version rewrote to
  `.original` unconditionally, assuming it always resolves. It does not:
  `4j012` and `gg001` return 404 for it, and a failed fetch is fatal, so that
  version would have broken label generation for exactly those items.
- **Largest wins, not first available.** No source dominates. BrickEconomy is
  a consistent 400x600 while BrickLink swings between 214x320 photographs and
  603x801 catalog renders, so any fixed order picks a visibly worse image on
  some items. Every candidate is fetched once, which is cheap because the
  result is cached on disk per item.

This improves bad images without guaranteeing print quality. On the
year-stratified sample, the best available source clears 300 dpi for 7 of 11
minifigs, and adding BrickEconomy does not change that count; it lifts the
worst cases from about 150 dpi to 276 dpi. See the minifig section.

### Known limitation

Set labels depend on Rebrickable alone, with no fallback. The 366-ID sweep found
three sets Rebrickable lacks (`6313287-1`, `6346102-1`, `6346105-1`). For those,
label generation has no image at all, and the only alternatives are Brickset or
BrickLink at roughly 140 to 190 dpi, which is below print standard anyway.
Deliberately not fixed: adding a print-quality fallback chain would be real work
for three rows whose only available images would look poor in print regardless.

## Preferred approach when a CSV is available

Formulas guess; the repo verifies.
[price_out_parts_in_set.py](../price_out_parts_in_set.py) and
[price_out_elements.py](../price_out_elements.py) write a `valid_image_url`
column already checked by `blw.image_exists()` with proper headers:

```
=IF($N2="","",IMAGE($N2,1))
```

No proxy, no third-party dependency, no per-row fetching.

## Re-measuring

```bash
source source_me.sh && python3 devel/probe_image_cdns.py
```

Probes every pattern bare and with browser headers, then verifies the proxy
chain including a forced first-source failure. Add `--coverage` to check a
batch of set IDs. Update the tables here when results move.

## Rate limits

Every `IMAGE()` call is a live fetch on recalculation. The proxy's caching
absorbs much of this, but past roughly 200 rows prefer the CSV path.
`image_exists()` already sleeps a random sub-second interval between requests
for non-LEGO CDNs.

## Related docs

- [USAGE.md](USAGE.md): running the pricing and set-lookup scripts.
- [CODE_ARCHITECTURE.md](CODE_ARCHITECTURE.md): where the image helpers sit.
