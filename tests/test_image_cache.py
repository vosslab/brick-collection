import io
import os

import pytest
import PIL.Image

import libbrick.image_cache
import libbrick.path_utils

#============================
#============================
class _FakeResponse:
	"""Minimal stand-in for a requests response."""

	def __init__(self, status_code, content, content_type):
		self.status_code = status_code
		self.content = content
		self.headers = {"content-type": content_type}

#============================
#============================
def test_normalize_image_url():
	"""
	Normalizes image URLs with missing schemes.
	"""
	assert libbrick.image_cache.normalize_image_url("//img.example.com/x.jpg") == "https://img.example.com/x.jpg"
	assert libbrick.image_cache.normalize_image_url("https://example.com/x.jpg") == "https://example.com/x.jpg"
	assert libbrick.image_cache.normalize_image_url(None) is None

#============================

def test_prefer_print_resolution_upgrades_bricklink():
	"""
	Rewrites BrickLink image URLs to the higher-resolution original variant.
	"""
	plain = "https://img.bricklink.com/ItemImage/MN/0/sw1333.png"
	upgraded = libbrick.image_cache.prefer_print_resolution(plain)
	assert upgraded == "https://img.bricklink.com/ItemImage/MN/0/sw1333.original.png"

#============================

def test_prefer_print_resolution_is_idempotent():
	"""
	Leaves an already-upgraded BrickLink URL untouched.
	"""
	already = "https://img.bricklink.com/ItemImage/MN/0/sw1333.original.png"
	assert libbrick.image_cache.prefer_print_resolution(already) == already

#============================

def test_prefer_print_resolution_passes_through_other_hosts():
	"""
	Leaves non-BrickLink URLs and None unchanged.
	"""
	rebrickable = "https://cdn.rebrickable.com/media/sets/75387-1.jpg"
	assert libbrick.image_cache.prefer_print_resolution(rebrickable) == rebrickable
	assert libbrick.image_cache.prefer_print_resolution(None) is None

#============================

def test_print_url_candidates_orders_upgrade_first():
	"""
	Offers the high-resolution variant first and keeps the original as fallback.
	"""
	plain = "https://img.bricklink.com/ItemImage/MN/0/4j012.png"
	candidates = libbrick.image_cache.print_url_candidates(plain)
	assert candidates[0].endswith(".original.png")
	assert candidates[-1] == plain

#============================

def test_print_url_candidates_single_for_other_hosts():
	"""
	Offers one candidate when no upgrade is known, and none for missing URLs.
	"""
	url = "https://cdn.rebrickable.com/media/sets/75387-1.jpg"
	assert libbrick.image_cache.print_url_candidates(url) == [url]
	assert libbrick.image_cache.print_url_candidates(None) == []

#============================

def test_download_first_available_falls_back(monkeypatch, tmp_path):
	"""
	Falls through to the next candidate when the preferred URL is missing.

	Mirrors BrickLink minifig 4j012, which has a plain image but no
	.original variant.
	"""
	attempted = []

	def fake_get(url, **kwargs):
		attempted.append(url)
		# the upgraded variant is missing, the plain one works
		if ".original." in url:
			return _FakeResponse(404, b"", "text/html")
		return _FakeResponse(200, b"image-bytes", "image/png")

	monkeypatch.setattr(libbrick.image_cache.requests, "get", fake_get)
	monkeypatch.setattr(libbrick.image_cache.time, "sleep", lambda seconds: None)

	# both candidates should be tried, in order
	target = str(tmp_path / "out.png")
	plain = "https://img.bricklink.com/ItemImage/MN/0/4j012.png"
	candidates = libbrick.image_cache.print_url_candidates(plain)
	result = libbrick.image_cache.download_first_available(candidates, target)

	assert attempted[0].endswith(".original.png")
	assert os.path.exists(result)

#============================

def test_download_first_available_raises_when_all_fail(monkeypatch, tmp_path):
	"""
	Raises rather than silently producing no image when every candidate fails.
	"""
	def fake_get(url, **kwargs):
		return _FakeResponse(404, b"", "text/html")

	monkeypatch.setattr(libbrick.image_cache.requests, "get", fake_get)
	monkeypatch.setattr(libbrick.image_cache.time, "sleep", lambda seconds: None)

	target = str(tmp_path / "missing.png")
	urls = ["https://example.com/a.png", "https://example.com/b.png"]
	with pytest.raises(FileNotFoundError):
		libbrick.image_cache.download_first_available(urls, target)

#============================

def test_download_largest_available_picks_biggest(monkeypatch, tmp_path):
	"""
	Chooses the highest-resolution candidate rather than the first that works.

	No minifig source dominates: BrickEconomy is a consistent 400x600 while
	BrickLink ranges from 240x320 photographs to 602x801 catalog images, so
	first-available ordering would often keep a visibly worse print image.
	"""
	def encode(width, height):
		buffer = io.BytesIO()
		PIL.Image.new("RGB", (width, height), (200, 200, 200)).save(buffer, format="PNG")
		return buffer.getvalue()

	small = encode(240, 320)
	large = encode(400, 600)

	def fake_get(url, **kwargs):
		# the first candidate is small, the later one is larger
		if "bricklink" in url:
			return _FakeResponse(200, small, "image/png")
		return _FakeResponse(200, large, "image/png")

	monkeypatch.setattr(libbrick.image_cache.requests, "get", fake_get)
	monkeypatch.setattr(libbrick.image_cache.time, "sleep", lambda seconds: None)

	target = str(tmp_path / "best.png")
	urls = [
		"https://img.bricklink.com/ItemImage/MN/0/sw0450.png",
		"https://www.brickeconomy.com/resources/images/minifigs/sw0450_large.jpg",
	]
	libbrick.image_cache.download_largest_available(urls, target)

	with PIL.Image.open(target) as saved:
		assert saved.size == (400, 600)

#============================

def test_download_largest_available_rejects_soft_404(monkeypatch, tmp_path):
	"""
	Ignores a candidate that returns HTTP 200 with non-image content.

	BrickEconomy soft-404s this way; saving that HTML as a .jpg would fail
	later inside PIL with a confusing error.
	"""
	def encode(width, height):
		buffer = io.BytesIO()
		PIL.Image.new("RGB", (width, height), (10, 10, 10)).save(buffer, format="PNG")
		return buffer.getvalue()

	def fake_get(url, **kwargs):
		if "brickeconomy" in url:
			return _FakeResponse(200, b"<html>not found</html>", "text/html; charset=utf-8")
		return _FakeResponse(200, encode(259, 400), "image/png")

	monkeypatch.setattr(libbrick.image_cache.requests, "get", fake_get)
	monkeypatch.setattr(libbrick.image_cache.time, "sleep", lambda seconds: None)

	target = str(tmp_path / "soft.png")
	urls = [
		"https://www.brickeconomy.com/resources/images/minifigs/nope_large.jpg",
		"https://img.bricklink.com/ItemImage/MN/0/sw1333.png",
	]
	libbrick.image_cache.download_largest_available(urls, target)

	with PIL.Image.open(target) as saved:
		assert saved.size == (259, 400)

#============================

def test_brickeconomy_minifig_url_derives_from_bricklink_id():
	"""
	Derives a BrickEconomy URL from a BrickLink minifig URL, and only for minifigs.
	"""
	minifig = "https://img.bricklink.com/ItemImage/MN/0/sw1333.original.png"
	derived = libbrick.image_cache.brickeconomy_minifig_url(minifig)
	assert derived.endswith("/minifigs/sw1333_large.jpg")

	part = "https://img.bricklink.com/ItemImage/PN/11/3001.png"
	assert libbrick.image_cache.brickeconomy_minifig_url(part) is None

#============================

def test_has_usable_alpha_rejects_fully_opaque():
	"""
	Treats a fully opaque alpha channel as carrying no cutout information.

	BrickLink .original minifig PNGs are RGBA with every alpha value at 255,
	which would make an alpha-based trim a silent no-op.
	"""
	opaque = PIL.Image.new("RGBA", (10, 10), (255, 255, 255, 255))
	assert libbrick.image_cache._has_usable_alpha(opaque) is False

	cutout = PIL.Image.new("RGBA", (10, 10), (255, 255, 255, 255))
	cutout.putpixel((0, 0), (255, 255, 255, 0))
	assert libbrick.image_cache._has_usable_alpha(cutout) is True

#============================

def test_has_usable_alpha_rejects_missing_band():
	"""
	Treats an image with no alpha band at all as carrying no cutout.
	"""
	flat = PIL.Image.new("RGB", (10, 10), (255, 255, 255))
	assert libbrick.image_cache._has_usable_alpha(flat) is False

#============================

def test_get_cached_image_paths(monkeypatch, tmp_path):
	"""
	Builds cached image paths and returns repo-relative processed path.
	"""
	def fake_download(image_urls, filename):
		folder = os.path.dirname(filename)
		if not os.path.isdir(folder):
			os.makedirs(folder)
		with open(filename, "w") as f:
			f.write("x")
		return filename

	def fake_process(raw_filename, processed_filename):
		folder = os.path.dirname(processed_filename)
		if not os.path.isdir(folder):
			os.makedirs(folder)
		with open(processed_filename, "w") as f:
			f.write("y")
		return processed_filename

	monkeypatch.setattr(libbrick.path_utils, "get_git_root", lambda: str(tmp_path))
	monkeypatch.setattr(libbrick.image_cache, "download_largest_available", fake_download)
	monkeypatch.setattr(libbrick.image_cache, "process_image", fake_process)
	result = libbrick.image_cache.get_cached_image("https://example.com/x.jpg", "set", "123")
	assert result == os.path.join("images", "processed", "set_123.png")
