# LEGO inventory system

## Context

Voss Lab Bricks currently operates across a Google Sheets workbook, BrickStore,
BrickLink, retailer purchase histories, and scripts in this repository. Each
system is useful, but the combination requires manual re-entry and does not
provide one reliable answer to these questions:

- What is physically on hand, and where is it?
- Which acquisition produced a specific sellable set or part lot?
- What is its evidence-backed cost basis?
- Is a set New/Sealed, New/Complete, New/Incomplete, Used/Complete, or
  Used/Incomplete for BrickLink?
- What changed in BrickStore or BrickLink since the last review?
- Should this set sell whole, be parted out, be held, or remain a keeper?

The Google workbook contains collection inventory, location notes, market
values, purchase history, BrickStore exports, and tax-oriented sold-item data.
It has 16+ tabs with overlapping records. The Main Set Inventory tab has 455
rows, including 197 blank costs and 32 records with a $0 cost. The BrickStore
inventory tab holds a historical 331-lot snapshot rather than a live channel
contract.[2]

This document defines a low-friction, auditable operating system for the store.
It is a design and implementation roadmap. It does not change the current
Google Sheet, BrickStore document, BrickLink inventory, retailer accounts, or
tax filing method.

## Objectives

- Establish one authoritative operational and accounting ledger.
- Preserve the useful roles of BrickStore, Google Sheets, BrickLink, and the
  existing pricing scripts.
- Eliminate duplicate entry for new purchases, movements, listings, and sales.
- Capture evidence-backed acquisition cost while allowing historical unknowns
  to remain visible as exceptions.
- Classify set condition correctly before any BrickLink listing is prepared.
- Give children a scan-first workflow with a low training burden.
- Reconcile channel changes and physical counts without silent data loss.
- Produce reviewable sell-whole versus part-out recommendations without letting
  experimental pricing mutate accounting facts.
- Produce year-end inventory and COGS support suitable for tax-preparer review.

## Design philosophy

### One authority, many specialized tools

The ledger owns facts. Other systems consume, stage, display, or sell those
facts.

```text
ledger -> dashboard -> human review
ledger -> approved BrickStore batch -> BrickLink
BrickLink/BrickStore snapshots -> reconciliation -> ledger exceptions
retailer receipts/history -> staging -> reviewed ledger acquisition
ledger snapshot -> analysis -> recommendation report
```

### Facts are separate from estimates

Accounting facts are durable: acquisition cost, source evidence, quantity,
location, and transformation history. Market snapshots, labor assumptions,
pricing models, and part-out forecasts are analysis data. The analysis layer
may read a ledger snapshot but cannot modify the ledger.

### Capture observations, then derive labels

Helpers record observable facts such as sealed bags, missing minifigures, box
presence, and location. The system derives a proposed BrickLink condition.
A store operator approves the final listing state.

### Events rather than destructive edits

A move, inspection, reservation, cancellation, return, or damage report is an
append-only event. Current inventory is a projection of those events. This
makes mistakes reversible and shows who changed what.

### Exceptions are visible work

Unknown cost, uncertain completeness, mismatched channel quantities, and
unmapped lots enter a review queue. They do not become fabricated values or
silent defaults.

## Scope

### In scope for the minimum viable ledger

- New purchase intake with evidence reference and cost-basis status.
- Sellable stock lots, locations, movements, and physical-count events.
- Structured set-condition inspection.
- BrickLink lot mappings and read-only reconciliation.
- BrickStore expected-batch manifests.
- Google Sheets dashboard export.
- Exception queue and reports.
- Receipt/history staging adapters that produce candidates without direct
  accounting writes.
- Separate, review-only pricing and part-out analysis.

### Later scope

- Retailer-specific historical import adapters for Amazon, LEGO, Target, and
  Walmart.
- Part-out transformations and CPA-approved basis allocation.
- Tax-preparer packet generation.
- Approved, manifest-gated BrickLink API writes.
- Advanced sales, fee, and settlement reconciliation.

## Non-goals

- Replace BrickStore as an offline part-out and batch-upload tool.
- Treat Google Sheets as a second editable inventory authority.
- Infer missing cost from MSRP, present market value, or a default zero.
- Automate a final tax method, accounting-method change, or tax filing.
- Automatically part out a set or publish a channel change.
- Require a serialized record for every individual loose LEGO part.

## Current systems and intended roles

| System | Current strength | Long-term role |
| --- | --- | --- |
| Google Sheets | Collection visibility, location notes, history, ad-hoc review | Generated dashboard and legacy evidence |
| BrickStore | Offline inventory viewing, part-out work, mass upload/update XML, repricing | Controlled operational staging |
| BrickLink | Marketplace, orders, lots, catalog, price guide | Sales channel and market-data source |
| brick-collection repo | BrickLink wrappers, price data, set/part lookups, labels, CSV/XML utilities | Ledger, import, reconciliation, reporting, and analysis code |
| Retailer histories | Acquisition evidence for recent sets | Receipt and purchase-history sources |
| Physical storage | Actual inventory and condition evidence | Counted locations tied to ledger lots |

BrickStore can download store inventory, part out sets, create upload/update
XML, and price inventory from current guide information. It is intentionally
retained as the batch operational tool, not the accounting authority.[7]

BrickLink supplies inventory, orders, item subsets, and Price Guide data. Its
notifications do not guarantee delivery, so a reliable store system uses
periodic read-only snapshots and idempotent reconciliation.[3]

## Gaps and friction points

| Gap | Operator impact | Required component |
| --- | --- | --- |
| Multiple editable sources | Conflicting locations, status, and quantities | One ledger writer plus generated views |
| Blank or zero cost values | Incomplete basis and tax support | Acquisition/evidence model and cost exceptions |
| Set number used as identity | Duplicate copies cannot be traced to cost/location | Basis-aware stock lots |
| New/Used status only | Incorrect BrickLink classification risk | Structured condition inspection and derivation |
| Manual box notes | Children must type and remember identifiers | QR location and lot scans |
| BrickStore export snapshots | Channel drift is difficult to find | Manifest plus channel reconciliation |
| Retailer history formats differ | Backfill work becomes manual spreadsheet repair | Separate staging adapters and match review |
| Part values look like profits | Part-out choices can overstate realized return | Versioned forecast and pilot validation |
| Historic data has exceptions | Perfection gate prevents useful new workflow | Quantified exception queue and staged migration |
| No event journal | Moves and corrections lose provenance | Append-only inventory events |

## Authoritative architecture

### Databases

Use two separate local SQLite databases. Their locations are explicit command
configuration, outside version control, and accompanied by backups.

```text
ledger.sqlite
  durable accounting and operational facts

analysis.sqlite
  market snapshots, forecasts, assumptions, model versions, outcomes
```

The first database is the source of truth. The second is disposable and
rebuildable from its recorded source snapshots. Analysis code receives a
read-only ledger snapshot or export and has no ledger write path.

### Core ledger tables

| Table | Purpose |
| --- | --- |
| source_capture | Immutable source file/export manifest: hash, parser, time, row count |
| evidence_document | Receipt/order evidence reference, hash, retention status |
| acquisition | Retailer/seller purchase-level facts |
| acquisition_line | Purchased set/item, quantity, landed-cost inputs, evidence status |
| basis_pool | Traceable cost pool created from an acquisition line |
| stock_lot | Homogeneous current inventory by identity, condition, location, basis pool |
| stock_event | Receive, move, inspect, reserve, sell, cancel, return, damage, adjustment |
| channel_listing | BrickLink lot ID, intended state, linked stock lot, last accepted sync |
| channel_snapshot | Observed BrickLink or BrickStore state at a time |
| reconciliation_exception | Expected versus observed mismatch and resolution state |

The primary quantity invariant is:

```text
received + returned + positive adjustments
= available + reserved + sold + damaged + negative adjustments
```

Every inventory action must preserve that identity. Replaying the same external
event ID must have no additional effect.

### Lot granularity

A stock lot is homogeneous for this key:

```text
catalog identity + color + condition + location + basis pool
```

- Sealed sets may share a quantity lot only when acquired under the same basis
  pool and stored in the same location.
- A used, incomplete, damaged, or differently located set receives a distinct
  lot.
- A movement splits a lot when only some quantity moves.
- A BrickLink listing maps to one stock lot. A desired multi-source listing is
  created by an explicit lot operation first.
- Part-out output becomes fungible only within the same basis pool, exact
  part/color/condition, and location.

This preserves tax and physical traceability without tracking each individual
loose part as a serialized object.

## Acquisition cost and evidence

### New purchases

Each purchase intake records:

- retailer/seller and order reference;
- purchase date;
- item identity, condition, and quantity;
- item subtotal, discounts, tax, shipping, rewards/credits, and final cost;
- receipt/order evidence location and content hash;
- basis status: verified, partial, unknown, gift, inherited, personal transfer,
  or needs-review.

A known zero basis is distinct from an unknown basis. A $0 value is valid only
when evidence or the selected tax policy substantiates it.

### Historical recovery

Retailer history recovery is independent from ledger adoption:

```text
source export/receipt
-> immutable source capture
-> normalized acquisition candidate
-> match confidence and exception
-> reviewed acquisition line and basis pool
```

Amazon, LEGO, Target, and Walmart each receive an adapter for their actual
export/invoice format. An adapter generates candidates and exceptions; it never
writes accepted accounting records directly.

### Tax boundary

The IRS expects purchase records to show payee, amount, proof of payment, date,
and a description that identifies the purchase. Electronic records must meet the
same recordkeeping standards as paper records.[8][9]

The ledger supports a documented inventory method. It does not choose the
business/personal classification, FIFO versus specific identification, or a
part-out basis allocation policy. Those policy settings are required before a
CPA-facing inventory valuation or COGS report is treated as filing support.
IRS guidance requires a consistent inventory identification and valuation method
when inventory accounting is used, while qualifying small businesses can have
alternatives that still clearly reflect income.[5]

## Set condition and listing readiness

### BrickLink condition rules

BrickLink uses a main condition and set sub-condition:

```text
N/S  New / Sealed
N/C  New / Complete
N/I  New / Incomplete
U/C  Used / Complete
U/I  Used / Incomplete
```

Factory seals intact means New/Sealed. New/Complete permits inventory-only
handling but requires all original contents, including extra parts, stickers,
instructions, and original packaging. New/Incomplete applies when new contents
are missing something. Opened inner bags or a previously built set makes the
set Used. Used/Complete requires every part needed for all instructed models;
missing instructions must be disclosed. Missing minifigures make a set
Incomplete.[10][11]

### Inspection facts

The ledger records facts before deriving a condition:

| Field group | Examples |
| --- | --- |
| Retail packaging | factory sealed, opened, missing, unknown |
| Inner bags | all sealed, some opened, all opened, unknown |
| Handling | untouched, inventory-only, sorted, built, displayed, unknown |
| Completeness | verified complete, known incomplete, unknown |
| Contents | parts, minifigures, instructions, extra parts, stickers, packaging |
| Wear | discoloration, scratches, cracks, stickers, box damage, price stickers |
| Evidence | photos, inspector, inspection time, confidence, notes |

The child-facing interface captures the facts. The system proposes a condition.
A parent/store operator marks the lot listing-ready after reviewing the result
and generated description.

### Condition events

```text
RECEIVED
INSPECTED
OPENED_RETAIL_BOX
OPENED_INNER_BAG
INVENTORIED
BUILT
DISPLAYED
PART_REMOVED
MINIFIG_REMOVED
STICKER_APPLIED
RETURN_RECEIVED
RECLASSIFIED
```

Condition facts and previous labels remain in event history. A later action
cannot silently turn a Used set back into New.

### Listing gate

A set may enter a BrickStore batch only when:

- it has a verified or accepted condition/sub-condition;
- required completeness facts are known;
- the generated description identifies every known omission or material wear;
- the physical quantity agrees with the lot quantity;
- appropriate photos are attached for used, incomplete, damaged, high-value,
  or disputed-condition sets.

## Low-friction household workflow

### Helper roles

| Role | Primary actions |
| --- | --- |
| Helper | Put away, move, inspect, photograph, report issue, count box |
| Parent reviewer | Resolve exceptions, approve condition, approve correction |
| Store operator | Prepare BrickStore batch, approve listing, reconcile channel |
| Ledger administrator | Record cost, evidence, policy settings, controlled adjustments |

A helper account can be a short household PIN or named tablet profile. Its
purpose is attribution and training, not complex access control.

### Child interface

A dedicated phone/tablet interface uses four large actions:

```text
Put away
Move or find
Check a set
Report an issue
```

The normal task is two scans:

```text
scan inventory QR -> scan box QR -> tap Put here
```

Children do not type Box numbers, edit Sheets, choose a market price, set a tax
basis, or select New/Used. For condition checks they answer visual questions:

```text
Is the retail box sealed?
Are all inner bags sealed?
Has it been built or displayed?
Are all minifigures here?
Are instructions, stickers, and box here?
Take requested photos.
```

### QR labels

| Label | Attached to | Contents |
| --- | --- | --- |
| Location QR | shelf, tote, box, drawer | stable location ID |
| Inventory QR | storage sleeve, bag, divider, or set protector | stable stock-lot ID |

For collectible retail boxes, inventory QR labels attach to removable sleeves,
shipping cartons, storage bags, or divider cards rather than the retail box.

### Temporary and permanent capture clients

A temporary Google Form inbox can test helper workflows immediately. Forms can
store submissions in a linked Sheet, which a ledger importer treats as an
external source capture rather than the inventory authority.[13][14]

The recommended permanent client is a small household web/mobile app connected
to the ledger service. It supports QR scanning, picture prompts, local event
queueing, and parent review.

AppSheet is a viable low-code mobile trial: Google documents local caching for
offline use and later synchronization to its backend. Barcode scanning and
offline image caching require the mobile host app rather than ordinary browser
use. AppSheet should be evaluated as a helper event-capture client, not the
inventory authority, because direct local-ledger integration needs a controlled
bridge.[12]

## Synchronization and reconciliation

### Event synchronization

Every helper action has a UUID and moves through these states:

```text
Saved on device -> queued -> sent -> acknowledged -> synced
```

The device shows one of these visible messages:

```text
Saved
Waiting to sync
Needs parent review
```

An offline device retains queued events locally. The server accepts an event ID
once, making retry safe. If a second person already updated a lot, the server
shows its current state and asks the helper to rescan. The child does not
resolve conflicts.

### BrickStore manifest workflow

```text
ledger creates approved manifest
-> operator edits/prepares batch in BrickStore
-> operator uploads or updates BrickLink
-> read-only channel snapshot is imported
-> manifest reconciliation accepts expected changes
-> unexpected changes become exceptions
```

BrickStore remains a high-value part-out and batch tool. The manifest makes its
channel effects observable and reviewable.

### BrickLink reconciliation behavior

| Observation | System response |
| --- | --- |
| Expected lot state matches | Mark snapshot reconciled |
| Expected manifest change appears | Accept and record accepted channel state |
| Unexpected price/status/remarks change | Create adopt-or-republish review task |
| Quantity mismatch | Freeze outbound update for affected lot and request count |
| New mapped order | Reserve linked stock lot once |
| Cancellation | Release reservation once |
| Shipped/completed order | Record sold event; apply configured revenue-date policy later |
| Return received | Create inspected return lot at observed condition |
| Unmapped channel lot | Create mapping exception |
| Mapped lot disappears | Create exception; preserve ledger history |

Channel reconciliation is idempotent by snapshot and external event ID.

### Physical counts

Children receive small rotating missions:

```text
Count Box 104
```

They scan the box, scan each lot found, and tap Finished. The system compares
observed and expected contents and sends only differences to the parent review
queue. High-value and recently changed locations receive more frequent counts.

## Pricing and part-out analysis

### Market data

The existing BrickLink wrapper retrieves US/USD sold and active-stock Price
Guide data by condition for sets and parts. Use last-six-month sold data as the
primary realized-price signal and active listings as a supply/competitiveness
signal.[3]

Each analysis snapshot stores:

- item and condition;
- collection time and source age;
- price-guide observations, distribution, and quantity;
- model version and assumptions;
- recommended price/action;
- confidence and missing-data flags.

### Sell whole forecast

```text
net floor =
  (basis + fulfillment cost + desired contribution)
  / (1 - observed variable fee rate)

market target =
  condition-adjusted sold-price anchor,
  checked against active competing stock
```

If the economic floor exceeds a plausible market range, the report recommends
hold or manual review instead of publishing an unrealistic price.

### Part-out forecast

```text
expected part-out contribution =
  conservative expected realized part revenue
  - basis
  - selling fees
  - sorting/listing labor
  - storage and fulfillment allowance
```

The forecast includes exact part/color/condition sales data, current supply,
store stock saturation, expected time to sell, rare minifigure concentration,
and labor. It remains an experiment until prospective pilot outcomes show that
its estimates predict this store's realized results.

### Pilot policy

A pilot captures estimates before a listing or part-out and records actual labor,
realized revenue, selling fees, sale time, and remaining stock. Forecasts remain
versioned after assumptions change. Recommendations never alter a ledger lot or
publish a BrickLink update.

## Dashboard and review queues

The generated dashboard answers operational questions without becoming an
editable database.

Suggested tabs:

- Current Stock: item, condition, location, quantity, basis status, listing state.
- Helper Inbox: recent queued/synced events and photos.
- Parent Review: condition approvals, count differences, evidence gaps, channel drift.
- BrickLink Reconciliation: expected versus observed lots and batch manifests.
- Acquisition Evidence: complete, partial, unknown, and needs-review costs.
- Pricing Queue: sell-whole/part-out recommendations and confidence.
- Tax Support: inventory snapshots, purchases, dispositions, and exceptions.

The parent review landing page should stay small:

```text
Needs condition approval: N
Location conflicts: N
Missing-cost records: N
BrickLink differences: N
Count discrepancies: N
```

## Reliability, safety, and retention

- Store ledger data and evidence outside Git.
- Configure explicit database and evidence-root paths.
- Back up SQLite databases using a transactional SQLite backup process.
- Preserve source captures, hashes, event history, and accepted reconciliation
  records for audit/recovery.
- Keep retailer receipts and purchase-history exports in an organized private
  evidence archive by year and retailer.
- Run read-only reconciliation and dashboard generation on a defined schedule.
- Make sync health observable: last ledger backup, last BrickLink snapshot,
  queued helper events, unresolved exceptions, and failed import counts.
- Use fixtures and dry-run manifests before any future BrickLink write path.

## Implementation roadmap

### Milestone 0: Contract and synthetic fixtures

Deliver:

- Ledger table contract and lifecycle/state definitions.
- Set-condition policy and derivation fixtures.
- Synthetic purchase, location, BrickLink, BrickStore, cancellation, return,
  and count-difference fixtures.

Done when:

- each present source field is classified as preserve, derive, defer, or ignore;
- fixtures represent duplicate set IDs with distinct cost/location;
- fixture condition cases map to the correct BrickLink labels.

### Milestone 1: Ledger core and new-purchase intake

Deliver:

- SQLite schema, stock events, basis pools, and quantity invariant.
- Purchase/evidence intake command.
- QR location and lot identifier generation.

Done when:

- a new purchase is entered once, placed once, and appears in current stock;
- missing evidence generates an exception rather than a fabricated value;
- replaying a received/move event creates no duplicate inventory.

### Milestone 2: Source staging and channel reconciliation

Deliver:

- Source-capture import layer for Sheet, BrickStore, BrickLink, and candidate
  set lists.
- Read-only BrickLink snapshot and reconciliation engine.
- BrickStore batch manifest model.

Done when:

- identical source re-imports are idempotent;
- matching channel state is accepted;
- quantity drift, unexpected price drift, cancellation, return, and unmapped lot
  create the specified review records.

### Milestone 3: Helper experience and dashboard

Deliver:

- Child-facing QR event capture prototype.
- Condition inspection workflow with photo prompts.
- Generated Google dashboard and parent review queue.
- Rotating count missions.

Done when:

- a helper can put away an item with two scans;
- an offline action reaches the ledger exactly once after reconnecting;
- a condition check derives the correct proposed label;
- dashboard totals match the ledger fixture totals.

### Milestone 4: Historical evidence recovery

Deliver:

- Retailer-specific source adapters and matching review reports.
- Prioritized evidence backfill for current inventory, sold items, and high-value
  historical stock.

Done when:

- each imported record has source evidence, a match confidence, or an explicit
  exception;
- the system continues to operate for new purchases despite historical gaps;
- exception reports quantify remaining work rather than blocking adoption.

### Milestone 5: Analysis and tax-support exports

Deliver:

- Review-only sell-whole/part-out analysis database and pilot reports.
- CPA-facing inventory/COGS support export after policy configuration.

Done when:

- analysis cannot modify ledger facts;
- forecast versions remain reproducible;
- tax support traces each amount to ledger events, evidence, and selected policy.

## Acceptance measures

The setup is useful before historical cleanup reaches perfection when all of the
following hold:

- New stock has one acquisition record, one cost status, and one location.
- Every active BrickLink lot maps to a ledger lot or a visible exception.
- Helpers complete routine storage work with scans rather than typing.
- Unknown condition and unknown cost prevent listing readiness while remaining
  visible to reviewers.
- Channel, count, and helper conflicts create review tasks instead of silent
  overwrite behavior.
- Google dashboards are generated from ledger state.
- BrickStore uploads are tied to an expected manifest.
- Pricing experiments cannot rewrite cost, quantity, or condition facts.
- The tax-preparer packet can trace inventory and purchase support back to
  retained evidence.

## Policy decisions before later milestones

| Decision | Needed before |
| --- | --- |
| Meaning of verified zero basis | Historical acquisition acceptance |
| Business/personal inventory classification | Historical migration and tax support |
| Revenue recognition date | Tax-support reports |
| Basis depletion method across commingled lots | Basis-pool merge or sale allocation |
| Part-out basis allocation method | First part-out transformation |
| Evidence retention schedule | Tax-support operation |

The software should surface and apply selected policy settings. It should not
hide these decisions in import or pricing code.

## Sources

[2] https://docs.google.com/spreadsheets/d/1esdjJFoy5Rk3sWwQE9UhkJVLv8yK5qMEJLb1wv20Q70/edit
[3] https://static.bricklink.com/alpha/default/api_wiki.html
[5] https://www.irs.gov/publications/p334
[7] https://www.brickstore.dev
[8] https://www.irs.gov/publications/p583
[9] https://www.irs.gov/businesses/small-businesses-self-employed/what-kind-of-records-should-i-keep
[10] https://www.bricklink.com/help.asp?helpID=102
[11] https://www.bricklink.com/help.asp?helpID=103
[12] https://support.google.com/appsheet/answer/10104707?hl=en
[13] https://support.google.com/docs/answer/139706?hl=en
[14] https://support.google.com/docs/answer/2917686?hl=en-GB
