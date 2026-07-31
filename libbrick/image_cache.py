# Standard Library
import io
import os
import fcntl
import time
import random
import shutil
import subprocess

# PIP3 modules
import requests
import PIL.Image
import PIL.ImageChops

# local repo modules
import libbrick.path_utils

#============================
#============================
REMBG_MODEL = 'isnet-general-use'
LABEL_IMAGE_WIDTH_IN = 1.45
LABEL_IMAGE_HEIGHT_IN = 1.95
LABEL_MAX_CROP_FRACTION = 0.10

HEADERS = {
	'User-Agent': (
		'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:150.0) '
		'Gecko/20100101 Firefox/150.0'
	),
	'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
}

#============================
#============================
def ensure_images_directory(base_dir: str) -> None:
	"""
	Creates an 'images' directory with raw and processed subfolders.
	"""
	if not os.path.isdir(base_dir):
		os.mkdir(base_dir)
	for subdir in ('raw', 'processed'):
		subdir_path = os.path.join(base_dir, subdir)
		if not os.path.isdir(subdir_path):
			os.mkdir(subdir_path)

#============================

def ensure_image_tools_installed() -> None:
	"""
	Ensures required image tools are installed and available in PATH.
	"""
	if shutil.which('rembg') is None:
		raise FileNotFoundError("rembg not found in PATH")

#============================

def normalize_image_url(image_url: str) -> str:
	"""
	Ensure image URLs use https when missing a scheme.
	"""
	if image_url is None:
		return None
	if image_url.startswith('//'):
		return 'https:' + image_url
	return image_url

#============================

def prefer_print_resolution(image_url: str) -> str:
	"""
	Upgrade a known image URL to its highest-resolution equivalent.

	Labels are printed, so the tradeoffs that govern spreadsheet images are
	inverted here: payload size does not matter and resolution does. See
	docs/IMAGE_CDN_SOURCES.md for the measured per-source resolutions.

	BrickLink serves a larger '.original' variant at the same path. For a
	minifig this can be the difference between 259x400 (about 179 dpi in the
	label box, below print standard) and 518x800 (about 357 dpi).

	The upgrade is not guaranteed to exist. Minifig '4j012' has a plain
	image but no '.original', so callers must fall back rather than trust
	this URL; use print_url_candidates() instead of calling this directly.

	Args:
		image_url (str): Source image URL, or None.

	Returns:
		str: Possibly upgraded URL, unchanged when no upgrade is known.
	"""
	if image_url is None:
		return None
	# only BrickLink publishes a parallel high-resolution variant
	if 'img.bricklink.com/ItemImage/' not in image_url:
		return image_url
	if '.original.' in image_url:
		return image_url
	root, extension = os.path.splitext(image_url)
	upgraded = f'{root}.original{extension}'
	return upgraded

#============================

def brickeconomy_minifig_url(image_url: str) -> str:
	"""
	Derive the BrickEconomy image URL for a BrickLink minifig image URL.

	BrickEconomy keys minifig images on the BrickLink minifig ID, so no ID
	mapping is needed. It is a useful companion to BrickLink because the two
	fail differently: BrickEconomy is a consistent 400x600 catalog render on
	white, while BrickLink ranges from 240x320 user photographs to 602x801
	catalog images. Neither dominates, so both belong in the candidate list.

	Args:
		image_url (str): BrickLink minifig image URL, or None.

	Returns:
		str: BrickEconomy URL, or None when one cannot be derived.
	"""
	if image_url is None:
		return None
	if 'img.bricklink.com/ItemImage/MN/' not in image_url:
		return None
	basename = os.path.basename(image_url)
	minifig_id = basename.split('.')[0]
	if not minifig_id:
		return None
	derived = (
		'https://www.brickeconomy.com/resources/images/minifigs/'
		f'{minifig_id}_large.jpg'
	)
	return derived

#============================

def print_url_candidates(image_url: str) -> list:
	"""
	Build the ordered URLs to try for a printed label image.

	Highest resolution first, then the original URL as a fallback. BrickLink
	publishes '.original' for many items but not all, and a missing variant
	returns 404 rather than degrading, so requesting only the upgrade would
	break items like minifig '4j012'.

	Args:
		image_url (str): Source image URL, or None.

	Returns:
		list: URLs to attempt in order; empty when image_url is None.
	"""
	if image_url is None:
		return []

	candidates = []
	upgraded = prefer_print_resolution(image_url)
	if upgraded != image_url:
		candidates.append(upgraded)

	# BrickEconomy covers minifigs BrickLink serves as small user photographs
	alternate = brickeconomy_minifig_url(image_url)
	if alternate is not None:
		candidates.append(alternate)

	candidates.append(image_url)
	return candidates

#============================

def download_first_available(image_urls: list, filename: str) -> str:
	"""
	Download the first URL that serves an image, trying candidates in order.

	Args:
		image_urls (list): Candidate URLs, best first.
		filename (str): Destination path.

	Returns:
		str: The destination path.

	Raises:
		ValueError: No candidates were supplied.
		FileNotFoundError: Every candidate failed.
	"""
	if not image_urls:
		raise ValueError('no image URL candidates supplied')
	if os.path.exists(filename):
		return filename

	statuses = []
	for candidate in image_urls:
		candidate = normalize_image_url(candidate)
		time.sleep(random.random())
		r = requests.get(candidate, timeout=15, headers=HEADERS)
		content_type = r.headers.get('content-type', '')
		# HTTP 200 is not proof of an image. BrickEconomy soft-404s with a
		# 200 and text/html, which would otherwise be saved as a .jpg and
		# fail later inside PIL with a confusing error.
		if r.status_code == 200 and content_type.startswith('image/'):
			with open(filename, 'wb') as f:
				f.write(r.content)
			print(f'.. image successfully downloaded: {filename}')
			return filename
		statuses.append(f'{candidate} -> HTTP {r.status_code} {content_type}')
		print(f'.. candidate unavailable, trying next: {candidate}')

	detail = '; '.join(statuses)
	raise FileNotFoundError(f'no image candidate available: {detail}')

#============================

def download_largest_available(image_urls: list, filename: str) -> str:
	"""
	Download whichever candidate carries the most pixels.

	Ordering cannot pick the best source here, because no source dominates.
	Measured across minifigs present on both, BrickEconomy wins about five
	times in seven (BrickLink serves small user photographs, for example
	240x320 for 'sw0450'), while BrickLink wins the rest with a large
	'.original' (518x800 for 'sw1333'). A fixed order would therefore choose
	a visibly worse print image much of the time.

	Every candidate is fetched once. That cost is paid a single time per
	item, because the caller caches the result on disk.

	Args:
		image_urls (list): Candidate URLs.
		filename (str): Destination path.

	Returns:
		str: The destination path.

	Raises:
		ValueError: No candidates were supplied.
		FileNotFoundError: Every candidate failed.
	"""
	if not image_urls:
		raise ValueError('no image URL candidates supplied')
	if os.path.exists(filename):
		return filename

	best_payload = None
	best_pixels = -1
	best_url = None
	statuses = []

	for candidate in image_urls:
		candidate = normalize_image_url(candidate)
		time.sleep(random.random())
		r = requests.get(candidate, timeout=15, headers=HEADERS)
		content_type = r.headers.get('content-type', '')
		# a soft-404 returns HTTP 200 with text/html, so check the type
		if r.status_code != 200 or not content_type.startswith('image/'):
			statuses.append(f'{candidate} -> HTTP {r.status_code} {content_type}')
			continue
		with PIL.Image.open(io.BytesIO(r.content)) as image:
			pixels = image.size[0] * image.size[1]
		if pixels > best_pixels:
			best_pixels = pixels
			best_payload = r.content
			best_url = candidate

	if best_payload is None:
		detail = '; '.join(statuses)
		raise FileNotFoundError(f'no image candidate available: {detail}')

	with open(filename, 'wb') as f:
		f.write(best_payload)
	print(f'.. image successfully downloaded: {filename} (from {best_url})')
	return filename

#============================

def download_image(image_url: str, filename: str) -> str:
	"""
	Download an image from a URL and save it locally.
	"""
	if image_url is None:
		raise TypeError
	if os.path.exists(filename):
		return filename
	image_url = normalize_image_url(image_url)
	time.sleep(random.random())
	r = requests.get(image_url, stream=True, timeout=15, headers=HEADERS)
	if r.status_code == 200:
		r.raw.decode_content = True
		with open(filename, 'wb') as f:
			shutil.copyfileobj(r.raw, f)
		print(f'.. image successfully downloaded: {filename}')
	else:
		print(f"!! image couldn't be retrieved: {image_url}")
		raise FileNotFoundError(f"image fetch HTTP {r.status_code} for {image_url}")
	return filename

#============================

def _get_background_color(image: PIL.Image.Image) -> tuple:
	"""
	Determine a likely background color by sampling corners.
	"""
	width, height = image.size
	max_x = max(0, width - 1)
	max_y = max(0, height - 1)
	x1 = min(1, max_x)
	y1 = min(1, max_y)
	x2 = max(0, max_x - 1)
	y2 = max(0, max_y - 1)
	sample_pixels = [
		image.getpixel((0, 0)), image.getpixel((x1, 0)),
		image.getpixel((0, y1)), image.getpixel((x1, y1)),
		image.getpixel((max_x, 0)), image.getpixel((x2, 0)),
		image.getpixel((max_x, y1)), image.getpixel((x2, y1)),
		image.getpixel((0, max_y)), image.getpixel((x1, max_y)),
		image.getpixel((0, y2)), image.getpixel((x1, y2)),
		image.getpixel((max_x, max_y)), image.getpixel((x2, max_y)),
		image.getpixel((max_x, y2)), image.getpixel((x2, y2)),
	]
	return max(set(sample_pixels), key=sample_pixels.count)

#============================

def _has_usable_alpha(image: PIL.Image.Image) -> bool:
	"""
	Report whether an alpha channel actually carries transparency.

	The presence of an 'A' band does not mean the image has a cutout.
	BrickLink's '.original' minifig PNGs are RGBA with every alpha value at
	255, so an alpha-based trim finds a bounding box covering the whole
	image and silently does nothing. Checking the channel range instead lets
	such images fall through to the background-color trim, which can
	actually find the edges.

	Args:
		image (PIL.Image.Image): Image to inspect.

	Returns:
		bool: True when the alpha channel has at least one non-opaque pixel.
	"""
	if 'A' not in image.getbands():
		return False
	alpha = image.split()[-1]
	minimum, _maximum = alpha.getextrema()
	# a fully opaque channel carries no cutout information
	usable = minimum < 255
	return usable

#============================

def _trim_image(image: PIL.Image.Image, tolerance: int = 3) -> PIL.Image.Image:
	"""
	Trim borders from an image based on alpha or background color.
	"""
	if _has_usable_alpha(image):
		alpha = image.split()[-1]
		bbox = alpha.getbbox()
		if bbox:
			return image.crop(bbox)
		return image
	bg_color = _get_background_color(image)
	bg = PIL.Image.new(image.mode, image.size, bg_color)
	diff = PIL.ImageChops.difference(image, bg)
	diff = PIL.ImageChops.add(diff, diff, 2.0, -tolerance)
	bbox = diff.getbbox()
	if bbox:
		return image.crop(bbox)
	return image

#============================

def _crop_to_aspect(image: PIL.Image.Image, target_ratio: float,
		max_crop_fraction: float) -> PIL.Image.Image:
	"""
	Crop the image toward a target width/height ratio with a max crop limit.
	"""
	width, height = image.size
	if width <= 0 or height <= 0:
		return image
	current_ratio = width / float(height)
	if abs(current_ratio - target_ratio) < 0.01:
		return image
	if current_ratio > target_ratio:
		new_width = int(height * target_ratio)
		excess = max(0, width - new_width)
		max_crop = int(width * max_crop_fraction)
		crop_total = min(excess, max_crop)
		left = crop_total // 2
		right = width - (crop_total - left)
		return image.crop((left, 0, right, height))
	new_height = int(width / target_ratio)
	excess = max(0, height - new_height)
	max_crop = int(height * max_crop_fraction)
	crop_total = min(excess, max_crop)
	top = crop_total // 2
	bottom = height - (crop_total - top)
	return image.crop((0, top, width, bottom))

#============================

def process_image(raw_filename: str, processed_filename: str, model: str = None) -> str:
	"""
	Remove background and trim the image for label use.

	A shared file lock at <cache_root>/.rembg.lock serializes rembg subprocess
	invocations across all callers (CLI label-makers, downstream webservers).
	The isnet-general-use model peaks ~1.5GB RAM per call; parallel jobs OOM
	small hosts. subprocess timeout=600 bounds a hung rembg so the lock cannot
	be pinned indefinitely.
	"""
	if os.path.exists(processed_filename):
		return processed_filename
	ensure_image_tools_installed()
	if model is None:
		model = REMBG_MODEL
	command = ['rembg', 'i']
	if model:
		command += ['-m', model]
	command += [raw_filename, processed_filename]
	# derive shared cache root from convention <cache>/processed/<file>
	cache_root = os.path.dirname(os.path.dirname(processed_filename))
	lock_path = os.path.join(cache_root, '.rembg.lock')
	with open(lock_path, 'w') as lock_f:
		fcntl.flock(lock_f, fcntl.LOCK_EX)
		subprocess.run(command, check=True, timeout=600)
	with PIL.Image.open(processed_filename) as image:
		trimmed = _trim_image(image)
		target_ratio = LABEL_IMAGE_WIDTH_IN / float(LABEL_IMAGE_HEIGHT_IN)
		trimmed = _crop_to_aspect(trimmed, target_ratio, LABEL_MAX_CROP_FRACTION)
		trimmed = trimmed.copy()
	trimmed.save(processed_filename)
	return processed_filename

#============================

def get_cached_image(image_url: str, image_prefix: str, item_id: str,
		raw_ext: str = 'jpg', processed_ext: str = 'png',
		relpath_from: str = None) -> str:
	"""
	Fetch, cache, and process an image, returning a path suitable for LaTeX.
	"""
	git_root = libbrick.path_utils.get_git_root()
	if git_root is None:
		images_dir = 'images'
	else:
		images_dir = os.path.join(git_root, 'images')
	ensure_images_directory(images_dir)
	raw_filename = os.path.join(images_dir, 'raw', f"{image_prefix}_{item_id}.{raw_ext}")
	processed_filename = os.path.join(
		images_dir, 'processed', f"{image_prefix}_{item_id}.{processed_ext}"
	)
	# labels are printed, so choose the highest-resolution candidate
	candidates = print_url_candidates(image_url)
	download_largest_available(candidates, raw_filename)
	process_image(raw_filename, processed_filename)
	if relpath_from is not None:
		return os.path.relpath(processed_filename, relpath_from)
	if git_root is None:
		return processed_filename
	return os.path.relpath(processed_filename, git_root)
