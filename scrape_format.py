#!/usr/bin/env python3
"""ONE-TIME photo seeding script — NOT part of the ongoing build pipeline.

Scrapes the live Format site (portfolio.emptysqua.re) to populate photos/<slug>/
with the current full-size JPEGs, preserving Format's display order via a NNN-
filename prefix. Run once with `.venv/bin/python scrape_format.py` before the
first build. Later, photos come from Lightroom exports instead.

Format embeds a `var _4ORMAT_DATA = {...}` blob whose page.assets array is the
gallery in display order; each image asset carries `image_url_2500x0` (the
largest variant Format serves, long side capped at 2500px) plus its exact
`image_dimensions_2500x0`. We use that instead of scraping every resize URL.
"""
import json
import re
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
PHOTOS = ROOT / "photos"
BASE = "https://portfolio.emptysqua.re"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) portfolio-seed/1.0"

# Titles for each set's set.toml (from the site nav).
TITLES = {
    "rock-climbing": "Rock Climbing",
    "hudson-valley-spirituality": "Hudson Valley Spirituality",
    "transitional-housing": "Transitional Housing",
    "new-york-zen": "New York Zen",
    "vietnam-veteran": "Vietnam Veteran",
    "downtown": "Downtown",
}


def fetch(url: str, binary: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    return data if binary else data.decode("utf-8", "replace")


def extract_assets(html: str):
    """Return the ordered list of image assets from _4ORMAT_DATA."""
    m = re.search(r"var _4ORMAT_DATA = (\{.*?\});\s*\n", html, re.S)
    if not m:
        raise RuntimeError("could not find _4ORMAT_DATA in page")
    data = json.loads(m.group(1))
    page = data["page"]
    assets = [a for a in page.get("assets", []) if a.get("type") == "image"]
    return page, assets


def scrape_set(slug: str):
    print(f"\n=== {slug} ===")
    html = fetch(f"{BASE}/{slug}")
    page, assets = extract_assets(html)
    set_dir = PHOTOS / slug
    set_dir.mkdir(parents=True, exist_ok=True)

    # Clear any prior scraped jpgs so re-runs don't leave stale files.
    for old in set_dir.glob("*.jpg"):
        old.unlink()

    count = 0
    for i, a in enumerate(assets):
        url = a.get("image_url_2500x0")
        if not url:
            print(f"  [{i}] SKIP: no image_url_2500x0")
            continue
        orig_name = url.split("/")[-1].split("?")[0].lower()
        dims = a.get("image_dimensions_2500x0")
        out = set_dir / f"{i:03d}-{orig_name}"
        img = fetch(url, binary=True)
        out.write_bytes(img)
        count += 1
        print(f"  [{i:2d}] {out.name:48s} {dims} {len(img)//1024:5d} KB")
        time.sleep(0.4)  # be polite: sequential, throttled

    title = TITLES.get(slug, page.get("name") or slug)
    (set_dir / "set.toml").write_text(f'title = "{title}"\n')
    print(f"  -> {count} photos, title={title!r}")
    return count


def main():
    site = tomllib.loads((ROOT / "site.toml").read_text())
    slugs = site["sets"]
    totals = {}
    for slug in slugs:
        totals[slug] = scrape_set(slug)
    print("\n=== SUMMARY ===")
    for slug in slugs:
        print(f"  {slug:32s} {totals[slug]:3d} photos")
    print(f"  TOTAL: {sum(totals.values())} photos")


if __name__ == "__main__":
    main()
