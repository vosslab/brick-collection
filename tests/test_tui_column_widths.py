"""Tests for column width layout math in libbrick.tui.compute_column_widths."""

import libbrick.tui


#============================================
def test_fixed_columns_keep_their_width():
	col_order = ["a", "b"]
	col_modes = {"a": 5, "b": 8}
	content_widths = {"a": 99, "b": 1}
	widths = libbrick.tui.compute_column_widths(col_order, col_modes,
		content_widths, avail=100, pad=2)
	assert widths["a"] == 5
	assert widths["b"] == 8


#============================================
def test_flex_clamps_content_between_bounds():
	col_modes = {"c": ("flex", 6, 20)}
	# Content below the floor clamps up to the low bound.
	low = libbrick.tui.compute_column_widths(["c"], col_modes,
		{"c": 3}, avail=100, pad=2)
	# Content above the ceiling clamps down to the high bound.
	high = libbrick.tui.compute_column_widths(["c"], col_modes,
		{"c": 50}, avail=100, pad=2)
	# Content inside the range is used as-is.
	mid = libbrick.tui.compute_column_widths(["c"], col_modes,
		{"c": 12}, avail=100, pad=2)
	assert low["c"] == 6
	assert high["c"] == 20
	assert mid["c"] == 12


#============================================
def test_fill_absorbs_remaining_width():
	col_order = ["id", "name"]
	col_modes = {"id": 7, "name": "fill"}
	content_widths = {"id": 7, "name": 200}
	avail = 50
	pad = 2
	widths = libbrick.tui.compute_column_widths(col_order, col_modes,
		content_widths, avail, pad)
	# id uses 7 + pad, name fill consumes the rest minus its own pad.
	assert widths["name"] == avail - (7 + pad) - pad


#============================================
def test_fill_never_drops_below_floor():
	# A tiny terminal should still leave the fill column a usable minimum.
	col_modes = {"id": 40, "name": "fill"}
	widths = libbrick.tui.compute_column_widths(["id", "name"], col_modes,
		{"id": 40}, avail=10, pad=2)
	assert widths["name"] == 10
