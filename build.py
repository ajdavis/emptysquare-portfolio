#!/usr/bin/env python3
"""Static site generator for A. Jesse Jiryu Davis's photo portfolio.

Run with `.venv/bin/python build.py`. Reads site.toml + photos/<slug>/set.toml,
renders one horizontally-scrolling gallery page per set into dist/, and serves
the first set at the site root "/".
"""
import re
import shutil
import sys
import tomllib
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image

ROOT = Path(__file__).parent
PHOTOS = ROOT / "photos"
STATIC = ROOT / "static"
TEMPLATES = ROOT / "templates"
DIST = ROOT / "dist"
IMAGE_EXTS = {".jpg", ".jpeg"}
# EXIF orientation values 5-8 rotate by 90/270 degrees -> swap width/height.
SWAP_ORIENTATIONS = {5, 6, 7, 8}


def die(msg: str):
    sys.exit(f"build.py: ERROR: {msg}")


def natural_key(name: str):
    """Sort key so photo-2 < photo-10 even without zero-padding."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def image_dimensions(path: Path):
    with Image.open(path) as im:
        w, h = im.size
        orientation = im.getexif().get(0x0112, 1)
    if orientation in SWAP_ORIENTATIONS:
        w, h = h, w
    return w, h


def collect_images(slug: str):
    set_dir = PHOTOS / slug
    files = []
    for p in set_dir.iterdir():
        if p.name.startswith("."):  # skip dotfiles / .DS_Store / sidecars
            continue
        if p.suffix.lower() not in IMAGE_EXTS:
            continue
        files.append(p)
    files.sort(key=lambda p: natural_key(p.name))
    if not files:
        die(f"set '{slug}' has zero images in {set_dir}")
    images = []
    for p in files:
        if p.name != p.name.lower():
            print(f"  WARNING: uppercase in filename '{p.name}' "
                  f"(Netlify CDN is case-sensitive)")
        w, h = image_dimensions(p)
        images.append({"src": f"/photos/{slug}/{p.name}", "width": w, "height": h,
                       "path": p})
    return images


def main():
    if not (ROOT / "site.toml").exists():
        die("site.toml not found")
    site = tomllib.loads((ROOT / "site.toml").read_text())

    for key in ("title", "home_url"):
        if not site.get(key):
            die(f"site.toml is missing '{key}'")
    slugs = site.get("sets") or []
    if not slugs:
        die("site.toml 'sets' is empty")

    # Validate each listed slug has a set.toml.
    for slug in slugs:
        if not (PHOTOS / slug / "set.toml").exists():
            die(f"listed set '{slug}' has no photos/{slug}/set.toml")

    # Warn about photo dirs not listed in nav (forgot to add to sets?).
    if PHOTOS.exists():
        for d in sorted(PHOTOS.iterdir()):
            if d.is_dir() and d.name not in slugs:
                print(f"  WARNING: photos/{d.name}/ is not listed in site.toml 'sets'")

    # Gather every set's data.
    sets = []
    for slug in slugs:
        cfg = tomllib.loads((PHOTOS / slug / "set.toml").read_text())
        title = cfg.get("title") or slug
        images = collect_images(slug)
        sets.append({"slug": slug, "title": title, "images": images})

    # Clean rebuild.
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir(parents=True)

    # Copy image files into dist/photos/<slug>/.
    for s in sets:
        out_dir = DIST / "photos" / s["slug"]
        out_dir.mkdir(parents=True, exist_ok=True)
        for img in s["images"]:
            shutil.copy2(img["path"], out_dir / img["path"].name)

    # Copy static assets.
    if STATIC.exists():
        shutil.copytree(STATIC, DIST / "static")

    # Render templates.
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(),
    )
    set_tmpl = env.get_template("set.html.j2")
    notfound_tmpl = env.get_template("404.html.j2")

    nav = [{"slug": s["slug"], "title": s["title"]} for s in sets]
    common = {"site_title": site["title"], "home_url": site["home_url"], "nav": nav}

    for s in sets:
        html = set_tmpl.render(
            **common,
            title=s["title"],
            slug=s["slug"],
            images=s["images"],
            page_title=f"{s['title']} - {site['title']}",
            active_slug=s["slug"],
            is_root=False,
            canonical=None,
        )
        out = DIST / s["slug"] / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")

    # Root = first set, plain site title, canonical -> its real URL.
    first = sets[0]
    root_html = set_tmpl.render(
        **common,
        title=first["title"],
        slug=first["slug"],
        images=first["images"],
        page_title=site["title"],
        active_slug=first["slug"],
        is_root=True,
        canonical=f"/{first['slug']}/",
    )
    (DIST / "index.html").write_text(root_html, encoding="utf-8")

    # 404 page (Netlify serves it automatically).
    (DIST / "404.html").write_text(
        notfound_tmpl.render(**common, page_title=f"Not Found - {site['title']}"),
        encoding="utf-8",
    )

    # Summary.
    def dir_size(path: Path):
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())

    print("\nBuilt site:")
    for s in sets:
        print(f"  {s['slug']:32s} {len(s['images']):3d} images")
    total = dir_size(DIST)
    print(f"  output: {total/1_048_576:.1f} MB in {DIST}")


if __name__ == "__main__":
    main()
