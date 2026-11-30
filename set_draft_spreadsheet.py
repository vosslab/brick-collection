#!/usr/bin/env python3
"""Create a draft spreadsheet of a LEGO set's BrickLink lots."""

# Standard Library
import re
import sys
import html
import math
import pathlib
import argparse
import dataclasses
import tempfile
import urllib.parse

# PIP3 modules
import openpyxl
import openpyxl.styles
import openpyxl.utils

# local repo modules
import libbrick.common
import libbrick.path_utils
import libbrick.price_export
import libbrick.wrappers.bricklink_wrapper as bricklink_wrapper


HEADERS = (
	'Qty', 'Item ID', 'Image', 'Color', 'Name', 'Category', 'Lot Value',
	'Unit Price', 'Total Lot Mass (g)', 'Image URL',
)
CURRENCY_FORMAT = '"$"#,##0.00'


@dataclasses.dataclass
class Lot:
	"""Inventory quantity and optional unit weight from the subset response."""

	item_type: str
	item_id: str
	color_id: int
	name: str
	category_id: int
	quantity: int = 0
	unit_weight: float | None = None


@dataclasses.dataclass
class DraftRow:
	"""Resolved BrickLink values for one spreadsheet row."""

	lot: Lot
	category: str
	color: str | None
	color_code: str | None
	unit_price: float | None
	lot_value: float | None
	mass: float | None
	image_url: str | None


#============================================
def parse_args() -> argparse.Namespace:
	"""Parse the set identifier and optional workbook path."""
	parser = argparse.ArgumentParser(description=__doc__)
	group = parser.add_mutually_exclusive_group(required=True)
	group.add_argument('-l', '--legoid', dest='legoid', type=int, metavar='NUMBER',
		help='LEGO set number, with the -1 variant assumed')
	group.add_argument('-s', '--setid', dest='setid', metavar='ID',
		help='BrickLink set ID with variant, e.g. 11011-1')
	parser.add_argument('-o', '--output', dest='output', type=pathlib.Path, metavar='XLSX',
		help='output workbook path (default: timestamped file in output/print_out/)')
	args = parser.parse_args()
	if args.legoid is not None and args.legoid < 1:
		parser.error('--legoid must be a positive integer')
	if args.setid is not None and not re.fullmatch(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+', args.setid):
		parser.error('--setid must include the variant suffix, e.g. 11011-1')
	return args


#============================================
def positive_weight(value: str | float | None) -> float | None:
	"""Read an optional unit weight in grams."""
	if value is None or value == '':
		return None
	weight = float(value)
	if not math.isfinite(weight):
		raise ValueError(f'Invalid catalog weight: {value!r}')
	if weight <= 0:
		return None
	return weight


#============================================
def collect_lots(groups: list[dict]) -> list[Lot]:
	"""Merge regular entries and extras by type, catalog ID, and color."""
	lots = {}
	ignored = set()
	for group in groups:
		for entry in group['entries']:
			if entry.get('is_alternate') or entry.get('is_counterpart'):
				continue
			item = entry['item']
			item_type = item['type']
			if item_type not in ('PART', 'MINIFIG'):
				ignored.add(item_type)
				continue
			item_id = str(item['no'])
			color_id = int(entry.get('color_id') or 0)
			quantity = int(entry['quantity']) + int(entry.get('extra_quantity', 0))
			if quantity == 0:
				continue
			key = (item_type, item_id, color_id)
			if key not in lots:
				lots[key] = Lot(item_type, item_id, color_id, html.unescape(item['name']),
					item['category_id'])
			lot = lots[key]
			lot.quantity += quantity
			if lot.unit_weight is None:
				lot.unit_weight = positive_weight(entry.get('weight'))
			if lot.unit_weight is None:
				lot.unit_weight = positive_weight(item.get('weight'))
	if ignored:
		print(f'Skipped unsupported BrickLink item types: {", ".join(sorted(ignored))}',
			file=sys.stderr)
	result = list(lots.values())
	return result


#============================================
def image_fallback(lot: Lot, element_id: int | None) -> str | None:
	"""Build the documented image proxy chain for an exact lot identity."""
	item_id = urllib.parse.quote(lot.item_id, safe='')
	color_id = lot.color_id if lot.color_id > 0 else None
	urls = libbrick.price_export.build_image_urls(element_id, item_id, color_id,
		lot.item_type, item_id)
	bricklink = urls['bricklink_image_url']
	if lot.item_type == 'MINIFIG':
		sources = (bricklink.replace('.original.png', '.png'), bricklink)
	else:
		rondotruck = f'https://rondotruck.com/parts/{element_id}.jpg' if element_id else ''
		sources = (rondotruck, urls['lego_image_url'], urls['rebrickable_image_url'], bricklink)
	chain = None
	for source in reversed(sources):
		if not source:
			continue
		proxy_url = f'https://wsrv.nl/?url={urllib.parse.quote(source, safe="")}&trim=10'
		if chain is not None:
			proxy_url += f'&default={urllib.parse.quote(chain, safe="")}'
		chain = proxy_url
	return chain


#============================================
def resolve_row(client: bricklink_wrapper.BrickLink, lot: Lot) -> DraftRow:
	"""Fetch category, price, and missing weights through the BrickLink caches."""
	color = {}
	element_id = None
	weight = lot.unit_weight
	if lot.item_type == 'PART':
		prices = client.getPartPriceData(lot.item_id, lot.color_id)
		if lot.color_id > 0:
			color = client.getColorDataFromColorID(lot.color_id)
			element_id = client.partIDandColorIDtoElementID(lot.item_id, lot.color_id, verbose=False)
		if weight is None:
			catalog = client.getPartData(lot.item_id, verbose=False)
			weight = positive_weight(catalog.get('weight'))
	else:
		prices = client.getMinifigPriceData(lot.item_id)
		if weight is None:
			catalog = client.getMinifigData(lot.item_id, verbose=False)
			weight = positive_weight(catalog.get('weight'))

	unit_price = lot_value = None
	cents = prices.get('new_median_sale_price') if prices is not None else None
	if cents is not None:
		cents = float(cents)
		if not math.isfinite(cents):
			raise ValueError(f'Invalid BrickLink sale price for {lot.item_id}: {cents!r}')
		if cents >= 0:
			unit_price = cents / 100
			lot_value = cents * lot.quantity / 100

	mass = None if weight is None else weight * lot.quantity
	category = client.getCategoryName(lot.category_id)
	image_url = image_fallback(lot, element_id)
	row = DraftRow(lot, category, color.get('color_name'), color.get('color_code'),
		unit_price, lot_value, mass, image_url)
	return row


#============================================
def row_order(row: DraftRow) -> tuple[str, str, str, str, str, int]:
	"""Sort by the displayed text fields, with identity as a stable tie-breaker."""
	key = (row.category.casefold(), row.lot.name.casefold(), (row.color or '').casefold(),
		row.lot.item_id, row.lot.item_type, row.lot.color_id)
	return key


#============================================
def contrast_font(rgb: str) -> openpyxl.styles.Font:
	"""Choose the black or white font with the higher contrast against the swatch."""
	channels = [int(rgb[start:start + 2], 16) / 255 for start in (0, 2, 4)]
	linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
	luminance = sum(channel * weight for channel, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
	font = openpyxl.styles.Font(color='FF000000' if luminance >= 0.179 else 'FFFFFFFF')
	return font


#============================================
def write_workbook(path: pathlib.Path, set_id: str, rows: list[DraftRow]) -> None:
	"""Write the typed, sortable XLSX draft."""
	workbook = openpyxl.Workbook()
	sheet = workbook.active
	sheet.title = f'Set {set_id}'
	sheet.freeze_panes = 'A2'
	sheet.sheet_view.showGridLines = False
	sheet.column_dimensions['J'].hidden = True
	for index, width in enumerate((8, 18, 13, 25, 54, 32, 14, 14, 24), 1):
		column = openpyxl.utils.get_column_letter(index)
		sheet.column_dimensions[column].width = width

	sheet.append(HEADERS)
	sheet.row_dimensions[1].height = 24
	header_fill = openpyxl.styles.PatternFill('solid', fgColor='FF26374A')
	header_font = openpyxl.styles.Font(bold=True, color='FFFFFFFF')
	for cell in sheet[1]:
		cell.fill = header_fill
		cell.font = header_font
		cell.alignment = openpyxl.styles.Alignment(vertical='center')

	name_alignment = openpyxl.styles.Alignment(vertical='center', wrap_text=True)
	cell_alignment = openpyxl.styles.Alignment(vertical='center')
	for row in sorted(rows, key=row_order):
		# shortcut: Excel IMAGE rendering is unverified, retain its URL for later use.
		sheet.append((row.lot.quantity, row.lot.item_id, None, row.color, row.lot.name,
			row.category, row.lot_value, row.unit_price, row.mass, row.image_url))
		cells = sheet[sheet.max_row]
		sheet.row_dimensions[sheet.max_row].height = 45
		for cell in cells:
			cell.alignment = cell_alignment
		for index in (1, 3, 4, 5, 9):
			cell = cells[index]
			if cell.value is not None:
				# Catalog text can begin with '=' or match an Excel error literal.
				cell.data_type = 's'
		cells[4].alignment = name_alignment
		for cell in cells[6:8]:
			cell.number_format = CURRENCY_FORMAT
		cells[8].number_format = '0.00'
		if row.color_code:
			rgb = row.color_code.removeprefix('#')
			if re.fullmatch(r'[0-9A-Fa-f]{6}', rgb):
				fill = openpyxl.styles.PatternFill('solid', fgColor=f'FF{rgb.upper()}')
				font = contrast_font(rgb)
				for cell in cells[3:5]:
					cell.fill = fill
					cell.font = font
	sheet.auto_filter.ref = f'A1:J{sheet.max_row}'
	path.parent.mkdir(parents=True, exist_ok=True)
	with tempfile.TemporaryDirectory(dir=path.parent) as directory:
		staged_path = pathlib.Path(directory) / path.name
		workbook.save(staged_path)
		staged_path.replace(path)


#============================================
def main() -> None:
	"""Read the selected set and print the completed workbook path."""
	args = parse_args()
	set_id = args.setid if args.setid is not None else f'{args.legoid}-1'
	path = args.output
	if path is None:
		directory = pathlib.Path(libbrick.path_utils.get_output_dir(subdir='print_out'))
		timestamp = libbrick.common.make_big_timestamp()
		path = directory / f'set-draft-{set_id}-{timestamp}.xlsx'

	client = bricklink_wrapper.BrickLink()
	try:
		lots = collect_lots(client.getPartsFromSet(set_id, verbose=False))
		rows = [resolve_row(client, lot) for lot in lots]
	finally:
		client.close()
	write_workbook(path, set_id, rows)
	print(path)


if __name__ == '__main__':
	main()
