#!/usr/bin/env python3
"""Create a draft spreadsheet of a LEGO set's BrickLink lots."""

# Standard Library
import re
import sys
import html
import math
import random
import pathlib
import argparse
import dataclasses
import tempfile
import time
import urllib.parse

# PIP3 modules
import openpyxl
import openpyxl.formatting.rule
import openpyxl.styles
import openpyxl.utils
import requests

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
IMAGE_REQUEST_DELAY_SECONDS = 0.2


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
def sheets_image_exists(url: str) -> bool:
	"""Check a direct URL with a Sheets-style request."""
	headers = {
		'User-Agent': 'Mozilla/5.0 (compatible; GoogleDocs; apps-spreadsheets; +http://docs.google.com)',
		'Accept': 'image/webp,image/png,image/jpeg,image/gif,*/*;q=0.8',
	}
	try:
		if 'www.lego.com' not in url:
			time.sleep(random.uniform(0, IMAGE_REQUEST_DELAY_SECONDS))
		with requests.get(url, headers=headers, stream=True, timeout=5) as response:
			content_type = response.headers.get('Content-Type', '').split(';', 1)[0].lower()
			return response.status_code == 200 and content_type in {
				'image/gif', 'image/jpeg', 'image/png', 'image/webp',
			}
	except requests.RequestException:
		return False


#============================================
def image_url_for_lot(lot: Lot, element_id: int | None) -> str:
	"""Select a prevalidated, direct, exact-identity image URL for a lot."""
	if lot.item_type == 'MINIFIG':
		item_id = urllib.parse.quote(lot.item_id, safe='')
		candidates = (f'https://www.brickeconomy.com/resources/images/minifigs/{item_id}_large.jpg',)
	else:
		color_id = lot.color_id if lot.color_id > 0 else None
		urls = libbrick.price_export.build_image_urls(element_id, lot.item_id, color_id,
			lot.item_type, lot.item_id)
		rondotruck = f'https://rondotruck.com/parts/{element_id}.jpg' if element_id else ''
		candidates = (rondotruck, urls['lego_image_url'], urls['rebrickable_image_url'])
	return libbrick.price_export.pick_valid_image_url(
		None, candidates, image_exists=sheets_image_exists)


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
	image_url = image_url_for_lot(lot, element_id)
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
	font = openpyxl.styles.Font(
		name='PT Sans Narrow', size=12,
		color='FF000000' if luminance >= 0.179 else 'FFFFFFFF',
	)
	return font


#============================================
def bricklink_item_url(lot: Lot) -> str:
	"""Link to the BrickLink item and select its color when known."""
	item_param = 'M' if lot.item_type == 'MINIFIG' else 'P'
	query = urllib.parse.urlencode({item_param: lot.item_id})
	url = f'https://www.bricklink.com/v2/catalog/catalogitem.page?{query}'
	if lot.item_type == 'PART' and lot.color_id > 0:
		url += f'#T=S&C={lot.color_id}'
	return url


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
	sheet.row_dimensions[1].height = 36
	border_side = openpyxl.styles.Side(style='thin', color='FF9E9E9E')
	cell_border = openpyxl.styles.Border(
		left=border_side, right=border_side, top=border_side, bottom=border_side,
	)
	header_fill = openpyxl.styles.PatternFill('solid', fgColor='FF26374A')
	header_font = openpyxl.styles.Font(
		name='PT Sans Narrow', size=12, bold=True, color='FFFFFFFF',
	)
	header_alignment = openpyxl.styles.Alignment(horizontal='center', vertical='center', wrap_text=True)
	for cell in sheet[1]:
		cell.border = cell_border
		cell.fill = header_fill
		cell.font = header_font
		cell.alignment = header_alignment
	sheet['B1'].alignment = openpyxl.styles.Alignment(horizontal='right', vertical='center', wrap_text=True)

	default_font = openpyxl.styles.Font(name='PT Sans Narrow', size=12)
	quantity_font = openpyxl.styles.Font(name='Roboto Mono', size=16)
	metric_font = openpyxl.styles.Font(name='PT Sans Narrow', size=16)
	link_font = openpyxl.styles.Font(
		name='PT Sans Narrow', size=12, color='FF1F4E79', underline='single',
	)
	wrapped_alignment = openpyxl.styles.Alignment(vertical='center', wrap_text=True)
	cell_alignment = openpyxl.styles.Alignment(vertical='center')
	centered_alignment = openpyxl.styles.Alignment(horizontal='center', vertical='center')
	right_alignment = openpyxl.styles.Alignment(horizontal='right', vertical='center')
	for row in sorted(rows, key=row_order):
		# shortcut: Excel IMAGE rendering is unverified, retain its URL for later use.
		sheet.append((row.lot.quantity, row.lot.item_id, None, row.color, row.lot.name,
			row.category, row.lot_value, row.unit_price, row.mass, row.image_url))
		cells = sheet[sheet.max_row]
		sheet.row_dimensions[sheet.max_row].height = 54
		for cell in cells:
			cell.border = cell_border
			cell.font = default_font
			cell.alignment = cell_alignment
		for index in (1, 3, 4, 5, 9):
			cell = cells[index]
			if cell.value is not None:
				# Catalog text can begin with '=' or match an Excel error literal.
				cell.data_type = 's'
		cells[0].font = quantity_font
		for index in (6, 7, 8):
			cells[index].font = metric_font
		for index in (3, 4, 5):
			cells[index].alignment = wrapped_alignment
		cells[1].alignment = right_alignment
		cells[1].hyperlink = bricklink_item_url(row.lot)
		cells[1].font = link_font
		cells[2].alignment = centered_alignment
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
	if sheet.max_row > 1:
		for column in ('G', 'H', 'I'):
			sheet.conditional_formatting.add(
				f'{column}2:{column}{sheet.max_row}',
				openpyxl.formatting.rule.ColorScaleRule(
					start_type='percentile', start_value=90, start_color='FFFFFFFF',
					end_type='max', end_color='FFA9D18E',
				),
			)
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
