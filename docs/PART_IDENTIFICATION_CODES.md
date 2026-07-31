# Part identification codes

How LEGO parts are identified across the catalogs this repo talks to: element ID,
part ID, and color ID, how they convert, and where a wrong identifier turns into
a wrong-color image.

For which CDN serves which image and in what order, see
[IMAGE_CDN_SOURCES.md](IMAGE_CDN_SOURCES.md). This file covers the identifiers
themselves.

## Two schemes for the same thing

A physical piece is named two different ways depending on the catalog:

| Scheme | Color carried by | Used by |
| --- | --- | --- |
| part + color | two explicit fields | BrickLink |
| element | folded into a single ID | LEGO, Rebrickable elements, rondotruck |

An element ID encodes part plus color plus mould variation, so it identifies a
specific part in a specific color with no color argument needed or accepted.
Verified on one 2 x 4 brick mould: element `300121` renders red, element
`300126` renders black.

A part ID alone identifies a shape, not a piece. It needs a color ID to become a
real thing you can hold.

## Type invariants

| Identifier | Type | Notes |
| --- | --- | --- |
| element ID | int | for example `300126` |
| color ID | int | BrickLink color number, for example `11` |
| part ID | str | often numeric, but many carry a suffix |

Part IDs cannot be coerced to int. Many carry a print or mould suffix:
`10830c01`, `11477pb179`, `14769pb004`. In the current cache, 201 distinct part
IDs are non-numeric.

Mould suffixes are chronological. BrickLink appends a letter when a mould
changes, so `3068b` is a later mould than plain `3068`, and the suffixed ID is
the piece in current production.

## BrickLink URL anatomy

The letters in a BrickLink image path are category and variant, not color:

```
img.bricklink.com/ItemImage/<category><variant>/<colorID>/<itemID>.png
```

| Segment | Meaning | Values seen |
| --- | --- | --- |
| category | item type | `P` part, `S` set, `M` minifig |
| variant | image size | `N` normal, `L` large, `T` thumbnail, `O` original |
| colorID | color, parts only | real ID for parts; always `0` for sets and minifigs |

Color lives in its own segment, and only parts have a meaningful one. Verified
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

## BrickLink color IDs are not LDraw color IDs

The single most dangerous assumption in this area: a bare integer labeled "color
ID" is meaningless without knowing whose palette it belongs to. BrickLink and
LDraw/LDConfig both number colors from small integers, and the numbers disagree.

BrickLink color `1` is White. LDraw color `1` is Blue. Porting a color list
between the two systems without translating produces exactly the wrong-color
image this repo cares about, and it produces it silently, because both IDs
resolve to a real image.

Measured by averaging the opaque pixels of `PN/<colorID>/3001.png`:

| BrickLink ID | Name | Measured average RGB |
| --- | --- | --- |
| 1 | White | (238, 238, 236) |
| 5 | Red | (204, 120, 120) |
| 11 | Black | (140, 140, 140) |

The averages read lighter than the nominal color because the render includes
stud highlights and a specular top face. They are for identifying which color
came back, not for color matching.

Commonly seen BrickLink IDs: `0` Not Specified, `1` White, `5` Red, `11` Black,
`85` and `86` dark and light bluish gray. The full list is at
[bricklink.com/catalogColors.asp](https://www.bricklink.com/catalogColors.asp).

Color IDs in this repo are BrickLink IDs, because they come from the BrickLink
API alongside the part IDs they pair with. Any color list imported from another
system needs translating before use.

## Converting between the two schemes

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

Three properties matter when using it.

### The reverse direction is lossy

Because an element ID also encodes mould variation, one part-and-color pair can
have several element IDs. Element to (part, color) is a function; (part, color)
to element is a choice among mould revisions. Measured on the current cache:
3598 forward entries covering 3507 distinct part-and-color pairs, of which **91
pairs (about 2.6%) have more than one element ID**. Examples: part `3009` color 1
maps to both `300901` and `300951`; part `61678` color 5 maps to `6045937` and
`6583512`.

The reverse map stores a single element per pair, so it silently keeps whichever
was written last. That is safe for imagery, because every candidate element
shares the same part and color and therefore renders the same color brick. It is
not safe to treat as an authoritative identifier for anything where the specific
mould matters.

### The two directions are not populated symmetrically

There are 2491 reverse entries against 3507 distinct pairs, because a reverse
entry is only written when a lookup happens in that direction. A missing reverse
key means "not looked up yet", not "no such element".

Both directions are written together in `elementIDtoPartIDandColorID()`, which is
why the counts drift apart rather than one being a strict subset of the other.

### Key and value types were not always enforced

The cache accumulated entries that violated the type invariants above. Measured
before the fix:

| Symptom | Count |
| --- | --- |
| Element IDs keyed as `int` | 3493 |
| Element IDs keyed as `str` | 357 |
| Elements present under **both** key forms | 252 |
| Duplicated entries whose values differed | 50 |
| Entries with a non-int color ID | 0 |

The 50 "differing" entries differed only in part ID type (`['3004', 11]` versus
`[3004, 11]`), not in meaning.

The duplication is self-sustaining rather than self-correcting.
`elementIDtoPartIDandColorID()` casts its argument with `int()` and looks up an
int key, so a str-keyed entry is never found, never updated, and never removed.
Each lookup of an affected element costs an API call and writes a second entry
beside the one already there.

`normalize_element_map_cache()` runs on load and pins the types, collapsing the
current cache from 6341 to 6089 entries. It is idempotent, so it stays in the
load path rather than being a one-time migration.

Five elements are duplicated with two genuinely different part IDs, which is a
mould rename rather than a type problem. The suffixed ID is the later mould and
the piece currently in production, so that is the one kept:

| Element | Part IDs | Kept |
| --- | --- | --- |
| `307026` | `3070`, `3070b` | `3070b` |
| `306926` | `3069`, `3069b` | `3069b` |
| `306826` | `3068`, `3068b` | `3068b` |
| `306228` | `3062`, `3062b` | `3062b` |
| `4212454` | `3062`, `3062b` | `3062b` |

`prefer_current_mould()` resolves these, and only these: it treats a pair as
mould revisions when one ID is the other plus a single trailing letter, and
otherwise keeps what is already recorded. A print suffix such as `11477pb179` is
more than one letter, so prints are never mistaken for mould revisions. The
result does not depend on which copy the loader reads first.

## Color correctness

Printing a red brick next to a label that says black is worse than printing no
image, because a wrong image looks authoritative.

**Every wrong-color failure mode fails loudly.** No source was found that
silently substitutes a default color.

| Request | Result |
| --- | --- |
| `PN/0/3001.png` (placeholder color) | 404 |
| `PN/9999/3001.png` (nonexistent color) | 404 |
| `PN/3001.png` (color segment omitted) | 404 |

A missing or invalid color yields no image rather than the wrong image, so a
color mistake surfaces as a failed download instead of a mislabeled brick.

Note the consequence for spreadsheet formulas: `PN/0/<partID>.png` is not a
usable "any color" fallback. A BrickLink parts URL needs a real color ID from a
color column, or it renders nothing at all.

**The real risk lives upstream, not in the CDN.** Since the CDNs refuse to guess,
a wrong-color label can only come from supplying the wrong identifier. Two rules
follow:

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

## Related docs

- [IMAGE_CDN_SOURCES.md](IMAGE_CDN_SOURCES.md): which CDN serves which image,
  measured coverage, and the Google Sheets formulas.
