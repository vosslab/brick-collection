import pathlib
import sys
import urllib.parse
import unittest.mock

import openpyxl
import pytest

import set_draft_spreadsheet


#============================================
def test_set_draft_workbook_round_trip(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
	bricklink = unittest.mock.create_autospec(set_draft_spreadsheet.bricklink_wrapper.BrickLink)
	monkeypatch.setattr(set_draft_spreadsheet.bricklink_wrapper, 'BrickLink', bricklink)
	client = bricklink.return_value
	brick = {'no': '3005', 'type': 'PART', 'name': 'Brick 1 x 1', 'category_id': 5}
	unknown = {'no': '3003', 'type': 'PART', 'name': 'Brick 2 x 2', 'category_id': 5}
	minifig = {'no': 'twn001', 'type': 'MINIFIG', 'name': 'Town Figure', 'category_id': 1}
	client.getPartsFromSet.return_value = [
		{'entries': [
			{'item': brick, 'color_id': 5, 'quantity': 2, 'extra_quantity': 1},
			{'item': brick, 'color_id': 5, 'quantity': 100, 'is_alternate': True},
			{'item': brick, 'color_id': 5, 'quantity': 200, 'is_counterpart': True},
		]},
		{'entries': [{'item': brick, 'color_id': 5, 'quantity': 1, 'extra_quantity': 1}]},
		{'entries': [{'item': brick, 'color_id': 11, 'quantity': 3}]},
		{'entries': [{'item': unknown, 'color_id': 0, 'quantity': 1}]},
		{'entries': [{'item': minifig, 'color_id': 0, 'quantity': 2}]},
	]
	client.getCategoryName.side_effect = {5: 'Brick', 1: 'Town'}.get
	client.getColorDataFromColorID.side_effect = {
		5: {'color_name': 'Red', 'color_code': '#FF0000'},
		11: {'color_name': 'Black', 'color_code': '#000000'},
	}.get
	def get_part_data(part_id: str, **kwargs: object) -> dict[str, str]:
		return {'3005': {'weight': '0.5'}, '3003': {'weight': ''}}[part_id]

	def get_part_price_data(part_id: str, color_id: int) -> dict[str, int] | None:
		prices = {('3005', 5): 25, ('3005', 11): -1}
		price = prices.get((part_id, color_id))
		return None if price is None else {'new_median_sale_price': price}

	def get_element_id(part_id: str, color_id: int, **kwargs: object) -> int | None:
		return {('3005', 5): 300521, ('3005', 11): 300511}.get((part_id, color_id))

	client.getPartData.side_effect = get_part_data
	client.getMinifigData.return_value = {'weight': '0'}
	client.getPartPriceData.side_effect = get_part_price_data
	client.getMinifigPriceData.return_value = {'new_median_sale_price': 0}
	client.partIDandColorIDtoElementID.side_effect = get_element_id
	checked_urls = []
	valid_urls = {
		'https://rondotruck.com/parts/300521.jpg',
		'https://cdn.rebrickable.com/media/thumbs/parts/elements/300511.jpg/256x256p.jpg',
		'https://www.brickeconomy.com/resources/images/minifigs/twn001_large.jpg',
	}
	def sheets_image_exists(url: str) -> bool:
		checked_urls.append(url)
		return url in valid_urls

	monkeypatch.setattr(set_draft_spreadsheet, 'sheets_image_exists', sheets_image_exists)

	output = tmp_path / 'draft.xlsx'
	monkeypatch.setattr(sys, 'argv', ['set_draft_spreadsheet.py', '--setid', '1234-2', '--output', str(output)])
	set_draft_spreadsheet.main()

	workbook = openpyxl.load_workbook(output)
	sheet, = workbook.worksheets
	columns, *rows = sheet.values
	assert columns == (
		'Qty', 'Item ID', 'Image', 'Color', 'Name', 'Category', 'Lot Value', 'Unit Price',
		'Total Lot Mass (g)', 'Image URL',
	)
	assert (sheet.freeze_panes, sheet.auto_filter.ref, sheet.column_dimensions['J'].hidden) == (
		'A2', 'A1:J5', True,
	)
	assert all((cell.font.name, cell.font.sz, cell.font.bold, cell.alignment.wrap_text) == (
		'PT Sans Narrow', 12, True, True,
	) for cell in sheet[1])
	assert all(sheet.row_dimensions[row].height == 54 for row in range(2, 6))
	assert (sheet['A2'].font.name, sheet['A2'].font.sz) == ('Roboto Mono', 16)
	assert (sheet['B2'].alignment.horizontal, sheet['C2'].alignment.horizontal) == ('right', 'center')
	border_color = sheet['A1'].border.left.color.rgb
	for row in sheet.iter_rows(min_row=1, max_row=5, min_col=1, max_col=10):
		for cell in row:
			assert all((side.style, side.color.rgb) == ('thin', border_color)
				for side in (cell.border.left, cell.border.right, cell.border.top, cell.border.bottom))
	assert all(sheet.cell(2, column).alignment.wrap_text for column in (4, 5, 6))
	assert all(sheet.cell(2, column).font.sz == 16 for column in (7, 8, 9))
	red_row = next(cell.row for cell in sheet['D'] if cell.value == 'Red')
	assert (sheet.cell(red_row, 4).font.name, sheet.cell(red_row, 5).font.name) == (
		'PT Sans Narrow', 'PT Sans Narrow',
	)
	assert (sheet.cell(red_row, 4).fill.fgColor.rgb, sheet.cell(red_row, 5).fill.fgColor.rgb) == (
		'FFFF0000', 'FFFF0000',
	)
	rules = {str(conditional_range.sqref): conditional_range.rules
		for conditional_range in sheet.conditional_formatting}
	assert set(rules) == {'G2:G5', 'H2:H5', 'I2:I5'}
	for rule_set in rules.values():
		rule, = rule_set
		assert rule.type == 'colorScale'
		assert [(point.type, point.val) for point in rule.colorScale.cfvo] == [
			('percentile', 90), ('max', None),
		]
		assert [color.rgb for color in rule.colorScale.color] == ['FFFFFFFF', 'FFA9D18E']
	assert {row[:9] for row in rows} == {
		(5, '3005', None, 'Red', 'Brick 1 x 1', 'Brick', 1.25, 0.25, 2.5),
		(3, '3005', None, 'Black', 'Brick 1 x 1', 'Brick', None, None, 1.5),
		(1, '3003', None, None, 'Brick 2 x 2', 'Brick', None, None, None),
		(2, 'twn001', None, None, 'Town Figure', 'Town', 0, 0, None),
	}
	assert {(row[1], row[3]): row[9] for row in rows} == {
		('3005', 'Red'): 'https://rondotruck.com/parts/300521.jpg',
		('3005', 'Black'): 'https://cdn.rebrickable.com/media/thumbs/parts/elements/300511.jpg/256x256p.jpg',
		('3003', None): None,
		('twn001', None): 'https://www.brickeconomy.com/resources/images/minifigs/twn001_large.jpg',
	}
	row_by_item_and_color = {(sheet.cell(row, 2).value, sheet.cell(row, 4).value): row
		for row in range(2, 6)}
	for color, color_id in (('Red', '5'), ('Black', '11')):
		link = sheet.cell(row_by_item_and_color[('3005', color)], 2).hyperlink.target
		parsed_link = urllib.parse.urlsplit(link)
		assert (parsed_link.scheme, parsed_link.netloc, parsed_link.path) == (
			'https', 'www.bricklink.com', '/v2/catalog/catalogitem.page',
		)
		assert urllib.parse.parse_qs(parsed_link.query) == {'P': ['3005']}
		assert urllib.parse.parse_qs(parsed_link.fragment)['T'] == ['S']
		assert urllib.parse.parse_qs(parsed_link.fragment)['C'] == [color_id]
	unknown_link = urllib.parse.urlsplit(sheet.cell(row_by_item_and_color[('3003', None)], 2).hyperlink.target)
	assert urllib.parse.parse_qs(unknown_link.query) == {'P': ['3003']}
	assert unknown_link.fragment == ''
	minifig_link = urllib.parse.urlsplit(sheet.cell(row_by_item_and_color[('twn001', None)], 2).hyperlink.target)
	assert urllib.parse.parse_qs(minifig_link.query) == {'M': ['twn001']}
	assert minifig_link.fragment == ''
	assert checked_urls == [
		'https://rondotruck.com/parts/300521.jpg',
		'https://rondotruck.com/parts/300511.jpg',
		'https://www.lego.com/cdn/product-assets/element.img.lod5photo.192x192/300511.jpg',
		'https://cdn.rebrickable.com/media/thumbs/parts/elements/300511.jpg/256x256p.jpg',
		'https://www.brickeconomy.com/resources/images/minifigs/twn001_large.jpg',
	]


#============================================
def test_sheets_image_exists_rejects_non_images_and_request_failures(monkeypatch: pytest.MonkeyPatch) -> None:
	response = unittest.mock.MagicMock(status_code=200, headers={'Content-Type': 'image/jpeg; charset=binary'})
	response.__enter__.return_value = response
	monkeypatch.setattr(set_draft_spreadsheet.requests, 'get', unittest.mock.Mock(return_value=response))
	monkeypatch.setattr(set_draft_spreadsheet.time, 'sleep', unittest.mock.Mock())
	assert set_draft_spreadsheet.sheets_image_exists('https://example.invalid/image.jpg') is True
	response.headers = {'Content-Type': 'text/html'}
	assert set_draft_spreadsheet.sheets_image_exists('https://example.invalid/not-an-image') is False
	response.status_code = 404
	response.headers = {'Content-Type': 'image/jpeg'}
	assert set_draft_spreadsheet.sheets_image_exists('https://example.invalid/missing.jpg') is False
	monkeypatch.setattr(set_draft_spreadsheet.requests, 'get',
		unittest.mock.Mock(side_effect=set_draft_spreadsheet.requests.Timeout))
	assert set_draft_spreadsheet.sheets_image_exists('https://example.invalid/timeout.jpg') is False
