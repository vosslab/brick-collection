import pathlib
import sys
import unittest.mock
import urllib.parse

import openpyxl
import pytest

import set_draft_spreadsheet


#============================================
def image_sources(url: str | None) -> list[str]:
	sources = []
	while url:
		query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
		sources.append(query['url'][0])
		url = query.get('default', [''])[0]
	return sources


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
		return 300521 if (part_id, color_id) == ('3005', 5) else None

	client.getPartData.side_effect = get_part_data
	client.getMinifigData.return_value = {'weight': '0'}
	client.getPartPriceData.side_effect = get_part_price_data
	client.getMinifigPriceData.return_value = {'new_median_sale_price': 0}
	client.partIDandColorIDtoElementID.side_effect = get_element_id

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
	assert {row[:9] for row in rows} == {
		(5, '3005', None, 'Red', 'Brick 1 x 1', 'Brick', 1.25, 0.25, 2.5),
		(3, '3005', None, 'Black', 'Brick 1 x 1', 'Brick', None, None, 1.5),
		(1, '3003', None, None, 'Brick 2 x 2', 'Brick', None, None, None),
		(2, 'twn001', None, None, 'Town Figure', 'Town', 0, 0, None),
	}
	assert {(row[1], row[3]): image_sources(row[9]) for row in rows} == {
		('3005', 'Red'): [
			'https://rondotruck.com/parts/300521.jpg',
			'https://www.lego.com/cdn/product-assets/element.img.lod5photo.192x192/300521.jpg',
			'https://cdn.rebrickable.com/media/thumbs/parts/elements/300521.jpg/256x256p.jpg',
			'https://img.bricklink.com/ItemImage/PN/5/3005.png',
		],
		('3005', 'Black'): ['https://img.bricklink.com/ItemImage/PN/11/3005.png'],
		('3003', None): [],
		('twn001', None): [
			'https://img.bricklink.com/ItemImage/MN/0/twn001.png',
			'https://img.bricklink.com/ItemImage/MN/0/twn001.original.png',
		],
	}
