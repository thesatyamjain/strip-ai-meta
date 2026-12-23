# Changelog

## 2026-12-23
### Changed
- Redesigned `public/index.html` with the Vantage design direction (blue-black instrument ground, Geologica display/body/tabular figures, corner-tick drop stage, and ruled scan log table).
- Moved `index.html` to `public/index.html` and added `wrangler.jsonc` for public hosting on Cloudflare Workers Static Assets.
### Added
- `pyproject.toml`, `LICENSE` (MIT), `.github/workflows/test.yml`, and client-side `index.html` for public hosting.
- Initial `strip_ai_meta.py` lossless metadata stripper for JPEG, PNG, and WebP, with `test_strip_ai_meta.py` unit tests.
