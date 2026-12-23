# strip-ai-meta

Zero-dependency tool to strip AI-generation metadata (`EXIF`, `XMP`, `IPTC`, `C2PA`/`JUMBF`, PNG `tEXt`/`iTXt`/`caBX`) from JPEG, PNG, and WebP images.

Includes:
- **Lossless Python CLI** (`strip_ai_meta.py`) — removes metadata chunks without re-encoding pixels or stripping color profiles (`APP2` ICC, `iCCP`, `sRGB`).
- **Static Web UI** (`public/index.html`) — runs 100% client-side in the browser, configured for **Cloudflare Workers Static Assets** (`wrangler.jsonc`).

## Deploy to Cloudflare

```powershell
npx wrangler login
npx wrangler deploy
```

Or connect the repo in **Cloudflare Dashboard → Workers & Pages → Create → Import a repository** (build command: none, deploy command: `npx wrangler deploy`).

## CLI Install & Usage

```bash
pip install .
strip-ai-meta photo.jpg
```

Or run directly without installing:

```bash
# Write photo_clean.jpg alongside photo.jpg
python strip_ai_meta.py photo.jpg

# Process a folder in-place
python strip_ai_meta.py ./photos --inplace
```

## Limitations

- Only removes file-level metadata and content credentials (`C2PA`, `DigitalSourceType`, `EXIF`, `XMP`, `IPTC`).
- Cannot remove invisible pixel-level watermarks (such as SynthID) or prevent platform-side visual AI classifiers.
