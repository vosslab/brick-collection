import libbrick.wrappers.bricklink_wrapper as bricklink_wrapper

#============================
#============================
def test_normalize_element_map_collapses_int_str_duplicates():
	"""
	Collapses an element stored under both an int and a str key.

	The int-keyed lookup in elementIDtoPartIDandColorID misses a str-keyed
	entry, so the same element accumulated two copies in the cache.
	"""
	cache = {
		300526: ['3005', 11],
		'300526': [3005, 11],
	}
	normalized = bricklink_wrapper.normalize_element_map_cache(cache)

#============================

def test_normalize_element_map_pins_value_types():
	"""
	Keeps part IDs as strings and color IDs as integers.
	"""
	cache = {'243126': [2431, '11']}
	normalized = bricklink_wrapper.normalize_element_map_cache(cache)
<<<<<<< Updated upstream
	assert normalized[243126] == ['2431', 11]
=======
	part_id, color_id = normalized[243126]
	assert isinstance(part_id, str)
	assert isinstance(color_id, int)
>>>>>>> Stashed changes

#============================

def test_normalize_element_map_keeps_suffixed_part_ids():
	"""
	Leaves alphanumeric part IDs intact.

	Many part IDs carry a print or mould suffix such as '11477pb179', so
	part IDs cannot be coerced to int the way element and color IDs are.
	"""
	cache = {6099893: ['11477pb179', 26]}
	normalized = bricklink_wrapper.normalize_element_map_cache(cache)
	assert normalized[6099893][0] == '11477pb179'

#============================

def test_normalize_element_map_handles_reverse_entries():
	"""
	Normalizes the reverse "partID,colorID" entries without mangling them.

	The reverse key embeds a part ID that may itself contain characters, so
	the color ID is split off the right-hand side.
	"""
	cache = {'3005,11': '300526', '11477pb179,26': 6099893}
	normalized = bricklink_wrapper.normalize_element_map_cache(cache)
	assert normalized['3005,11'] == 300526
	assert normalized['11477pb179,26'] == 6099893

#============================

def test_prefer_current_mould_keeps_later_suffix():
	"""
	Keeps the suffixed part ID, which is the later mould in production.

	BrickLink element 306826 appears in the cache as both '3068' and '3068b'.
	"""
	assert bricklink_wrapper.prefer_current_mould('3068', '3068b') == '3068b'
	assert bricklink_wrapper.prefer_current_mould('3068b', '3068') == '3068b'

#============================

def test_prefer_current_mould_leaves_unrelated_ids_alone():
	"""
	Keeps the existing part ID when the two are not a mould pair.

	A print suffix such as 'pb179' is more than one trailing letter, so it
	must not be mistaken for a mould revision.
	"""
	assert bricklink_wrapper.prefer_current_mould('3001', '3002') == '3001'
	assert bricklink_wrapper.prefer_current_mould('11477', '11477pb179') == '11477'
<<<<<<< Updated upstream
=======
	assert bricklink_wrapper.prefer_current_mould('3001', '3001') == '3001'
>>>>>>> Stashed changes

#============================

def test_normalize_element_map_resolves_mould_collision_either_order():
	"""
	Resolves a duplicated element to the production mould regardless of order.
	"""
	forward = {306826: ['3068', 11], '306826': ['3068b', 11]}
	reverse = {'306826': ['3068b', 11], 306826: ['3068', 11]}
	assert bricklink_wrapper.normalize_element_map_cache(forward)[306826][0] == '3068b'
	assert bricklink_wrapper.normalize_element_map_cache(reverse)[306826][0] == '3068b'

#============================

def test_normalize_element_map_is_idempotent():
	"""
	Produces the same dict when applied to already-normalized data.
	"""
	cache = {300526: ['3005', 11], '3005,11': 300526}
	once = bricklink_wrapper.normalize_element_map_cache(cache)
	twice = bricklink_wrapper.normalize_element_map_cache(once)
	assert twice == once
