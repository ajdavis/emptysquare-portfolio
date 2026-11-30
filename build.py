#!/usr/bin/env python3
"""Static site generator for A. Jesse Jiryu Davis's photo portfolio.

Run with `.venv/bin/python build.py`. Reads site.toml + photos/<slug>/set.toml,
renders one horizontally-scrolling gallery page per set into dist/, and serves
the first set at the site root "/".
"""
import hashlib
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image, ImageOps

ROOT = Path(__file__).parent
PHOTOS = ROOT / "photos"
STATIC = ROOT / "static"
TEMPLATES = ROOT / "templates"
DIST = ROOT / "dist"
CACHE = ROOT / ".cache"
IMAGE_EXTS = {".jpg", ".jpeg"}

# --- Image optimization knobs (tweak these) ------------------------------
# Sources stay full-quality; the build resizes + re-encodes derivatives.
MAX_HEIGHT = 1800   # gallery shows images at a fixed height; cap the taller
                    # dimension to 1800px (900 CSS px * 2 for retina).
WEBP_QUALITY = 82
WEBP_METHOD = 6     # 0=fast/large .. 6=slow/small.
# Bump this whenever quality/height/format above change, to invalidate the
# on-disk derivative cache.
SETTINGS_VERSION = "v1-h1800-q82-webp"
# -------------------------------------------------------------------------


def die(msg: str):
    sys.exit(f"build.py: ERROR: {msg}")


def natural_key(name: str):
    """Sort key so photo-2 < photo-10 even without zero-padding."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def encode_image(src: Path, out: Path):
    """Resize + encode `src` as WebP at `out`. Returns (width, height)."""
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)  # bake in orientation
        if im.mode != "RGB":
            im = im.convert("RGB")
        w, h = im.size
        if h > MAX_HEIGHT:  # never upscale
            new_h = MAX_HEIGHT
            new_w = max(1, round(w * MAX_HEIGHT / h))
            im = im.resize((new_w, new_h), Image.LANCZOS)
            w, h = im.size
        out.parent.mkdir(parents=True, exist_ok=True)
        im.save(out, "WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
    return w, h


def derivative(src: Path, out: Path):
    """Return (width, height) for the WebP derivative of `src`, written to
    `out`. Uses a gitignored .cache/ keyed on source path + mtime/size +
    settings version, so repeat builds skip re-encoding."""
    st = src.stat()
    rel = src.relative_to(ROOT).as_posix()
    key = f"{rel}|{st.st_mtime_ns}|{st.st_size}|{SETTINGS_VERSION}"
    digest = hashlib.sha256(key.encode()).hexdigest()[:32]
    cached_webp = CACHE / f"{digest}.webp"
    cached_meta = CACHE / f"{digest}.json"

    if cached_webp.exists() and cached_meta.exists():
        try:
            meta = json.loads(cached_meta.read_text())
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cached_webp, out)
            return meta["width"], meta["height"]
        except (json.JSONDecodeError, KeyError):
            pass  # corrupt cache entry -> re-encode below

    w, h = encode_image(src, out)
    CACHE.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out, cached_webp)
    cached_meta.write_text(json.dumps({"width": w, "height": h}))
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
        # Output name (stem + content hash) is assigned after encoding.
        images.append({"path": p})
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

    # Encode images into dist/photos/<slug>/ as resized WebP (cached).
    for s in sets:
        out_dir = DIST / "photos" / s["slug"]
        out_dir.mkdir(parents=True, exist_ok=True)
        for img in s["images"]:
            # Encode to a temp name, then rename to stem.<content-hash>.webp
            # (e.g. 14.jpg -> 14.3f9a2c1d.webp). A re-export that changes a
            # photo changes its URL, so /photos/* can be cached as immutable.
            tmp = out_dir / (img["path"].stem + ".tmp.webp")
            w, h = derivative(img["path"], tmp)
            digest = hashlib.sha256(tmp.read_bytes()).hexdigest()[:8]
            out_name = f"{img['path'].stem}.{digest}.webp"
            tmp.rename(out_dir / out_name)
            img["src"] = f"/photos/{s['slug']}/{out_name}"
            img["width"], img["height"] = w, h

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
