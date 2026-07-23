# portfolio.emptysqua.re

Static photo portfolio for A. Jesse Jiryu Davis. Custom Python generator
(Jinja2 + Pillow), deployed to Netlify. Dark, horizontally-scrolling galleries.

## Add or update photos (the normal workflow)

1. In Lightroom, export a set as sequentially-named JPEGs (e.g. `photo-01.jpg`,
   `photo-02.jpg`, …). Filename order = display order (natural sort, so no
   zero-padding needed).
2. Drop them in `photos/<slug>/` — the directory name IS the URL slug. Each set
   dir needs a `set.toml` with just `title = "…"`.
3. To add a *new* set to the nav, list its slug in `site.toml` (`sets` order =
   nav order; the first entry is also served at `/`).
4. Commit the photos + config and push. Netlify runs the build.

## Build locally

```sh
python3 -m venv .venv                       # once
.venv/bin/pip install -r requirements.txt   # once
.venv/bin/python build.py                   # -> dist/
python3 -m http.server -d dist 8000         # preview at localhost:8000
```

Note: the local `.venv/` is gitignored; Netlify builds in its own environment
via `requirements.txt` + `netlify.toml`.

## Image optimization

Sources in `photos/<slug>/` stay full-quality JPEGs (the archive). At build
time each image is re-encoded — orientation baked in, resized so its height is
≤ 1800px (900 CSS px on 2x retina), saved as WebP (quality 82). Derivatives are
cached in a gitignored `.cache/` so repeat local builds are fast; Netlify has
no cache and re-encodes every deploy (acceptable). Tweak the constants at the
top of `build.py` (`MAX_HEIGHT`, `WEBP_QUALITY`, `WEBP_METHOD`) and bump
`SETTINGS_VERSION` to invalidate the cache.

## Seeding photos (one-time, already done)

`scrape_format.py` pulled the initial full-size JPEGs from the old Format site
and wrote each `set.toml`. It is NOT part of the ongoing pipeline — Lightroom
exports replace it going forward.

## Escape hatch: deploy without committing photos

If the repo ever feels heavy, disable Netlify's build and deploy the built
output directly:

```sh
.venv/bin/python build.py
netlify deploy --prod --dir=dist
```
