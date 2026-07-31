#!/usr/bin/env python3

"""
Probe every LEGO image CDN this repo uses and report status, size, and type.

CDN paths, hotlink policy, and image sizes change without notice. This tool
re-measures the numbers recorded in docs/IMAGE_CDN_SOURCES.md so that doc can
be kept honest instead of drifting.

Each URL is fetched twice: once with the Google Sheets fetcher User-Agent and
once with the browser headers that bricklink_wrapper.image_exists() sends.
The difference between the two columns is what separates a
spreadsheet-usable source from a server-side-only one.

The Sheets User-Agent is sent explicitly rather than letting requests send its
own default. Several of these hosts key their bot rules on the exact agent
string, so a default python-requests probe measures the wrong thing: BrickLink
403s both python-requests and Sheets, while rondotruck 406s python-requests but
serves Sheets perfectly well. Guessing from a python-requests result would have
declared a usable source dead.
"""

# Standard Library
import time
import random
import argparse
import urllib.parse

# PIP3 modules
import requests

# Browser headers matching libbrick/wrappers/bricklink_wrapper.py image_exists()
USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
USER_AGENT += '(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36'
BROWSER_HEADERS = {
	'User-Agent': USER_AGENT,
	'Accept': 'image/webp,*/*',
	'Accept-Encoding': 'gzip, deflate, br',
	'Accept-Language': 'en-US,en;q=0.5',
}

# Approximation of the agent the Google Sheets IMAGE() fetcher presents.
# Google does not publish the exact string, but sending something in this
# shape is far closer than letting requests announce itself as a script:
# several hosts key bot rules on the exact agent, so a python-requests probe
# reports failures a spreadsheet would never see.
SHEETS_USER_AGENT = 'Mozilla/5.0 (compatible; GoogleDocs; apps-spreadsheets; '
SHEETS_USER_AGENT += '+http://docs.google.com)'
SHEETS_HEADERS = {
	'User-Agent': SHEETS_USER_AGENT,
	'Accept': 'image/webp,image/*,*/*',
}

# Applied at every proxy level so a fallthrough is visually seamless.
#
# trim alone, with no fit or canvas background. Trimming is what actually
# converges the sources: each CDN pads differently (Rebrickable to a square,
# Brickset barely at all), and stripping that padding leaves content-tight
# images whose aspect ratios agree closely.
#
# Deliberately no w/h/fit/cbg. Forcing a fixed box requires padding, and
# padding has to be some color: an opaque canvas paints visible bars over the
# cell background on any image whose aspect does not match the box.
NORMALIZE_PARAMS = '&trim=10'

# Sample items used for the size measurements in docs/IMAGE_CDN_SOURCES.md
SAMPLE_SET_ID = '75387-1'
SAMPLE_ELEMENT_ID = '300126'
SAMPLE_PART_ID = '3001'
SAMPLE_COLOR_ID = '11'
SAMPLE_MINIFIG_ID = 'sw1333'

# Set IDs that previously rendered as broken cells in a real Google Sheet
COVERAGE_SET_IDS = (
	'10497-1', '21326-1', '42063-1', '42105-1', '42127-1', '42136-1',
	'42137-1', '42143-1', '42154-1', '42164-1', '42620-1', '43027-1',
	'43215-1', '43216-1', '43246-1', '60293-1', '60417-1', '60459-1',
	'60470-1', '70420-1', '70431-1', '71437-1', '71440-1', '71765-1',
	'75257-1', '75308-1', '75341-1', '75362-1', '75366-1', '75378-1',
	'75383-1', '75387-1', '75389-1', '75398-1', '75403-1', '75408-1',
	'75573-1', '75955-1', '75969-1', '75973-1', '76191-1', '76204-1',
	'76254-1', '76262-1', '76267-1', '76273-1', '76274-1', '76290-1',
	'76321-1', '76416-1', '76418-1', '76423-1', '76424-1', '76430-1',
	'76431-1', '76780-1', '76832-1', '76909-1', '76910-1', '76917-1',
	'76920-1', '76921-1', '76922-1',
)

# Sources usable from a Google Sheets IMAGE() call, best first
SHEETS_SET_SOURCES = {
	'brickset small': 'https://images.brickset.com/sets/small/{set_id}.jpg',
	'brickset full': 'https://images.brickset.com/sets/images/{set_id}.jpg',
	'rebrickable thumb': 'https://cdn.rebrickable.com/media/thumbs/sets/{set_id}.jpg/256x256p.jpg',
}

#============================================
def build_probe_table() -> list:
	"""
	Build the full list of (category, label, url) probes.

	Ordering within each category is best-first by the doc's rules:
	no custom headers needed, then smaller payload, then JPEG over PNG.

	Returns:
		list: tuples of (category, label, url).
	"""
	set_id = SAMPLE_SET_ID
	element_id = SAMPLE_ELEMENT_ID
	minifig_id = SAMPLE_MINIFIG_ID

	probes = [
		('set', 'brickset thumb',
			f'https://images.brickset.com/sets/small/{set_id}.jpg'),
		('set', 'brickset full',
			f'https://images.brickset.com/sets/images/{set_id}.jpg'),
		('set', 'rebrickable thumb',
			f'https://cdn.rebrickable.com/media/thumbs/sets/{set_id}.jpg/256x256p.jpg'),
		('set', 'rebrickable full',
			f'https://cdn.rebrickable.com/media/sets/{set_id}.jpg'),
		('set', 'bricklink SN',
			f'https://img.bricklink.com/ItemImage/SN/0/{set_id}.png'),

		('part', 'lego',
			'https://www.lego.com/cdn/product-assets/'
			f'element.img.lod5photo.192x192/{element_id}.jpg'),
		('part', 'rebrickable',
			'https://cdn.rebrickable.com/media/thumbs/parts/elements/'
			f'{element_id}.jpg/256x256p.jpg'),
		('part', 'bricklink PN',
			f'https://img.bricklink.com/ItemImage/PN/{SAMPLE_COLOR_ID}/{SAMPLE_PART_ID}.png'),

		('minifig', 'bricklink plain',
			f'https://img.bricklink.com/ItemImage/MN/0/{minifig_id}.png'),
		('minifig', 'bricklink original',
			f'https://img.bricklink.com/ItemImage/MN/0/{minifig_id}.original.png'),
		# Rebrickable DOES carry minifig images, but keys them by its own
		# fig-NNNNNN number rather than the BrickLink id, so this probe uses a
		# Rebrickable id and cannot be driven from a BrickLink one without a
		# mapping the repo does not have.
		('minifig', 'rebrickable fig',
			'https://cdn.rebrickable.com/media/sets/fig-000001.jpg'),

		# element-keyed only; 404s on every set-ID form, so it cannot join
		# the set fallback chain
		('element', 'rondotruck',
			f'https://rondotruck.com/parts/{element_id}.jpg'),
	]
	return probes

#============================================
def wrap_proxy(url: str, fallback: str | None) -> str:
	"""
	Wrap one source URL in a normalizing wsrv.nl proxy call.

	The normalize parameters matter as much as the fallback: the sources
	disagree on framing (square-padded, tight crop, large PNG), so an
	un-normalized fallthrough looks like a broken row even when the image
	loaded correctly. Trimming and fitting every level makes the chain fall
	through invisibly.

	Args:
		url (str): Source image URL.
		fallback (str | None): URL to serve when the source fails.

	Returns:
		str: Proxy URL.
	"""
	# urllib.parse.quote with safe='' matches Google Sheets ENCODEURL()
	out = 'https://wsrv.nl/?url=' + urllib.parse.quote(url, safe='')
	out += NORMALIZE_PARAMS
	if fallback is not None:
		out += '&default=' + urllib.parse.quote(fallback, safe='')
	return out

#============================================
def build_fallback_chain(set_id: str) -> str:
	"""
	Build the wsrv.nl proxy chain used by the spreadsheet formula.

	Each level falls through to the next when its source fails, which is
	the fallback behavior IFERROR cannot provide inside a formula.

	Args:
		set_id (str): Item ID with variant suffix, for example 75387-1.

	Returns:
		str: Fully assembled proxy URL.
	"""
	lower_id = set_id.lower()

	rebrickable = (
		f'https://cdn.rebrickable.com/media/thumbs/sets/{lower_id}.jpg/256x256p.jpg'
	)
	brickset = f'https://images.brickset.com/sets/small/{set_id}.jpg'
	bricklink = f'https://img.bricklink.com/ItemImage/SN/0/{set_id}.png'

	level3 = wrap_proxy(bricklink, None)
	level2 = wrap_proxy(brickset, level3)
	level1 = wrap_proxy(rebrickable, level2)
	return level1

#============================================
def build_parts_chain(element_id: str) -> str:
	"""
	Build the parts/element proxy chain: rondotruck, LEGO, then Rebrickable.

	rondotruck leads on image quality preference despite being the least
	durable source; the depth behind it is what makes that safe.

	Args:
		element_id (str): LEGO element ID.

	Returns:
		str: Fully assembled proxy URL.
	"""
	rondotruck = f'https://rondotruck.com/parts/{element_id}.jpg'
	lego = (
		'https://www.lego.com/cdn/product-assets/'
		f'element.img.lod5photo.192x192/{element_id}.jpg'
	)
	rebrickable = (
		'https://cdn.rebrickable.com/media/thumbs/parts/elements/'
		f'{element_id}.jpg/256x256p.jpg'
	)

	level3 = wrap_proxy(rebrickable, None)
	level2 = wrap_proxy(lego, level3)
	level1 = wrap_proxy(rondotruck, level2)
	return level1

#============================================
def probe_color_handling(polite: bool) -> None:
	"""
	Verify that part color is honored and that a bad color fails loudly.

	A wrong-color brick on a label is worse than a missing image, because it
	looks authoritative. This check confirms two things: different color IDs
	really do return different renders, and an absent or invalid color
	returns nothing rather than a default-color image.

	Args:
		polite (bool): Sleep briefly between requests to spare the CDNs.
	"""
	print('')
	print('== part color handling (BrickLink PN, part 3001)')

	# BrickLink color ids: 5 Red, 11 Black, 1 White, 3 Yellow
	digests = {}
	for name, color_id in (('red', 5), ('black', 11), ('white', 1), ('yellow', 3)):
		url = f'https://img.bricklink.com/ItemImage/PN/{color_id}/3001.png'
		status, size, content_type = fetch_once(url, BROWSER_HEADERS)
		state = 'ok' if is_image_hit(status, content_type) else 'FAIL'
		digests[name] = size
		print(f'{name:8s} color={color_id:<5d} {state:5s} {status}  {size / 1024.0:7.1f} KB')
		if polite:
			time.sleep(random.random())

	distinct = len(set(digests.values()))
	verdict = 'ok' if distinct == len(digests) else 'SUSPECT: colors not distinct'
	print(f'distinct payload sizes: {distinct}/{len(digests)}  {verdict}')

	# a bad color must not silently yield a default-color brick
	print('')
	print('== bad color must fail, not substitute')
	for label, url in (
		('color 0 placeholder', 'https://img.bricklink.com/ItemImage/PN/0/3001.png'),
		('color 9999 bogus', 'https://img.bricklink.com/ItemImage/PN/9999/3001.png'),
		('no color segment', 'https://img.bricklink.com/ItemImage/PN/3001.png'),
	):
		status, _size, content_type = fetch_once(url, BROWSER_HEADERS)
		served = is_image_hit(status, content_type)
		state = 'BAD: served an image' if served else 'ok (no image)'
		print(f'{label:22s} {status}  {state}')
		if polite:
			time.sleep(random.random())

#============================================
def probe_parts_chain(polite: bool) -> None:
	"""
	Verify the parts fallback chain, including a known rondotruck gap.

	Args:
		polite (bool): Sleep briefly between requests to spare the CDNs.
	"""
	print('')
	print('== parts fallback chain via wsrv.nl (rondotruck first)')

	# 6093459 serves from rondotruck; 4649765 is a real rondotruck gap and
	# must fall through to LEGO
	for element_id in (SAMPLE_ELEMENT_ID, '6093459', '4649765'):
		url = build_parts_chain(element_id)
		status, size, content_type = fetch_once(url, SHEETS_HEADERS)
		state = 'ok' if is_image_hit(status, content_type) else 'FAIL'
		print(f'{element_id:10s} {state:5s} {status}  {size / 1024.0:8.1f} KB  {content_type}')
		if polite:
			time.sleep(random.random())

#============================================
def probe_fallback_chain(polite: bool) -> None:
	"""
	Verify the proxy fallback chain, including a forced first-source failure.

	Args:
		polite (bool): Sleep briefly between requests to spare the CDNs.
	"""
	print('')
	print('== spreadsheet fallback chain via wsrv.nl')

	for set_id in (SAMPLE_SET_ID, '75573-1', '60441-1'):
		url = build_fallback_chain(set_id)
		# wsrv.nl rejects non-browser user agents, same trap as BrickLink
		status, size, content_type = fetch_once(url, BROWSER_HEADERS)
		state = 'ok' if is_image_hit(status, content_type) else 'FAIL'
		print(f'{set_id:10s} {state:5s} {status}  {size / 1024.0:8.1f} KB  {content_type}')
		if polite:
			time.sleep(random.random())

	# a deliberately dead first source proves fallthrough actually happens
	broken = build_fallback_chain(SAMPLE_SET_ID)
	dead = 'https://cdn.rebrickable.com/media/thumbs/sets/00000-0.jpg/256x256p.jpg'
	live = f'https://cdn.rebrickable.com/media/thumbs/sets/{SAMPLE_SET_ID}.jpg/256x256p.jpg'
	broken = broken.replace(
		urllib.parse.quote(live, safe=''),
		urllib.parse.quote(dead, safe=''),
	)
	status, size, content_type = fetch_once(broken, BROWSER_HEADERS)
	state = 'ok' if is_image_hit(status, content_type) else 'FAIL'
	print(f'{"forced-miss":10s} {state:5s} {status}  {size / 1024.0:8.1f} KB  {content_type}')

#============================================
def fetch_once(url: str, headers: dict | None) -> tuple:
	"""
	Fetch a URL and summarize the response.

	Args:
		url (str): URL to fetch.
		headers (dict | None): Request headers, or None for a bare request.

	Returns:
		tuple: (status_code, size_in_bytes, content_type).
	"""
	response = requests.get(url, timeout=15, headers=headers)
	content_type = response.headers.get('content-type', '?')
	result = (response.status_code, len(response.content), content_type)
	return result

#============================================
def is_image_hit(status_code: int, content_type: str) -> bool:
	"""
	Decide whether a response is a real image rather than an error page.

	A 403 hotlink block and a 404 both return small HTML bodies, so the
	content type is checked alongside the status code.

	Args:
		status_code (int): HTTP status code.
		content_type (str): Response content-type header.

	Returns:
		bool: True when the response carries an image payload.
	"""
	hit = status_code == 200 and content_type.startswith('image/')
	return hit

#============================================
def probe_all_sources(polite: bool) -> None:
	"""
	Probe every known CDN pattern bare and with browser headers.

	Args:
		polite (bool): Sleep briefly between requests to spare the CDNs.
	"""
	probes = build_probe_table()
	current_category = None

	for category, label, url in probes:
		# print a heading whenever the item type changes
		if category != current_category:
			print('')
			print(f'== {category} images')
			header = f'{"source":20s} {"sheets UA":>14s} {"browser hdrs":>14s}  type'
			print(header)
			current_category = category

		bare_status, bare_size, bare_type = fetch_once(url, SHEETS_HEADERS)
		if polite:
			time.sleep(random.random())

		full_status, full_size, full_type = fetch_once(url, BROWSER_HEADERS)
		if polite:
			time.sleep(random.random())

		# report kilobytes; raw byte counts are noisy at this scale
		bare_text = f'{bare_status}/{bare_size / 1024.0:.1f}KB'
		full_text = f'{full_status}/{full_size / 1024.0:.1f}KB'
		shown_type = full_type if is_image_hit(full_status, full_type) else bare_type
		line = f'{label:20s} {bare_text:>14s} {full_text:>14s}  {shown_type}'
		print(line)

#============================================
def probe_coverage(polite: bool) -> None:
	"""
	Check the spreadsheet-usable set sources against a batch of set IDs.

	Requests carry the Sheets-style agent so the result reflects what
	Google Sheets IMAGE() can actually retrieve.

	Args:
		polite (bool): Sleep briefly between requests to spare the CDNs.
	"""
	print('')
	print(f'== coverage over {len(COVERAGE_SET_IDS)} set IDs (sheets UA)')

	for label, pattern in SHEETS_SET_SOURCES.items():
		hit_count = 0
		misses = []
		for set_id in COVERAGE_SET_IDS:
			url = pattern.format(set_id=set_id.lower())
			status_code, _size, content_type = fetch_once(url, SHEETS_HEADERS)
			if is_image_hit(status_code, content_type):
				hit_count += 1
			else:
				misses.append(f'{set_id}:{status_code}')
			if polite:
				time.sleep(random.random() * 0.3)

		print(f'{label:20s} {hit_count}/{len(COVERAGE_SET_IDS)}')
		if misses:
			miss_text = ' '.join(misses)
			print(f'    misses: {miss_text}')

#============================================
def parse_args() -> argparse.Namespace:
	"""
	Parse command-line arguments.

	Returns:
		argparse.Namespace: Parsed arguments.
	"""
	description = 'Probe LEGO image CDNs and report status, size, and type.'
	parser = argparse.ArgumentParser(description=description)
	parser.add_argument(
		'-c', '--coverage', dest='coverage', action='store_true',
		help='also check a batch of set IDs against spreadsheet-usable sources',
	)
	parser.add_argument(
		'-f', '--fast', dest='polite', action='store_false',
		help='skip the inter-request sleep',
	)
	parser.add_argument(
		'-p', '--polite', dest='polite', action='store_true',
		help='sleep between requests (default)',
	)
	parser.set_defaults(polite=True)
	args = parser.parse_args()
	return args

#============================================
def main() -> None:
	"""
	Probe the CDNs and print a report suitable for updating the docs.
	"""
	args = parse_args()
	probe_all_sources(args.polite)
	probe_fallback_chain(args.polite)
	probe_parts_chain(args.polite)
	probe_color_handling(args.polite)
	if args.coverage:
		probe_coverage(args.polite)
	print('')
	print('Update docs/IMAGE_CDN_SOURCES.md when these numbers move.')

#============================================
if __name__ == '__main__':
	main()
