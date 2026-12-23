#!/usr/bin/env python3
"""Losslessly strip AI-generation metadata (EXIF, XMP, IPTC, C2PA/JUMBF) from JPEG, PNG, and WebP images."""

import argparse
import struct
import sys
import zlib
from pathlib import Path

AI_HINTS = (
    b"c2pa",
    b"jumbf",
    b"contentcredentials",
    b"digitalsourcetype",
    b"algorithmicmedia",
    b"trainedalgorithmicmedia",
    b"compositewithtrainedalgorithmicmedia",
    b"firefly",
    b"generative fill",
    b"gemini",
    b"imagen",
    b"synthid",
    b"openai",
    b"chatgpt",
    b"dall-e",
    b"midjourney",
    b"stable diffusion",
    b"flux",
    b"comfyui",
    b"automatic1111",
    b"parameters",
)

# JPEG markers that have no 2-byte length field
JPEG_STANDALONE = {0x00, 0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8, 0xD9}
# APP1 (EXIF/XMP), APP3 (Meta), APP11 (JUMBF/C2PA), APP12 (Ducky), APP13 (IPTC/Photoshop), COM
JPEG_DROP = {
    0xE1: "APP1(EXIF/XMP)",
    0xE3: "APP3(Meta)",
    0xEB: "APP11(C2PA/JUMBF)",
    0xEC: "APP12(Ducky)",
    0xED: "APP13(IPTC)",
    0xFE: "COM",
}

PNG_SIG = b"\x89PNG\r\n\x1a\n"
PNG_DROP = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"caBX", b"tIME"}

WEBP_DROP = {b"EXIF", b"XMP ", b"C2PA", b"JUMB"}


def _detect_hints(blob: bytes) -> list[str]:
    low = blob.lower()
    return [h.decode("ascii") for h in AI_HINTS if h in low]


def strip_jpeg(data: bytes) -> tuple[bytes, list[str], list[str]]:
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Not a valid JPEG file")
    out = bytearray(b"\xff\xd8")
    removed, hints = [], []
    i = 2
    n = len(data)
    while i < n:
        if data[i] != 0xFF:
            raise ValueError(f"Invalid JPEG marker at offset {i}")
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in JPEG_STANDALONE:
            out.extend((0xFF, marker))
            if marker == 0xD9:  # EOI
                break
            continue
        if i + 2 > n:
            raise ValueError("Truncated JPEG segment length")
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            raise ValueError("Invalid JPEG segment length")
        seg = data[i + 2 : i + seg_len]
        if marker == 0xDA:  # SOS: copy header + entropy-coded scan to EOF
            out.extend((0xFF, marker))
            out.extend(data[i:])
            break
        if marker == 0xE2 and not seg.startswith(b"ICC_PROFILE\x00"):
            removed.append("APP2(Meta)")
            hints.extend(_detect_hints(seg))
        elif marker in JPEG_DROP:
            removed.append(JPEG_DROP[marker])
            hints.extend(_detect_hints(seg))
        else:
            out.extend((0xFF, marker))
            out.extend(data[i : i + seg_len])
        i += seg_len
    return bytes(out), removed, sorted(set(hints))


def _png_chunk_text(ctype: bytes, payload: bytes) -> bytes:
    if ctype == b"zTXt":
        sep = payload.find(b"\x00")
        if sep != -1 and sep + 2 <= len(payload) and payload[sep + 1] == 0:
            try:
                return payload[:sep] + b" " + zlib.decompress(payload[sep + 2 :])
            except zlib.error:
                pass
    elif ctype == b"iTXt":
        sep = payload.find(b"\x00")
        if sep != -1 and sep + 3 <= len(payload) and payload[sep + 1] == 1 and payload[sep + 2] == 0:
            # Skip language tag and translated keyword (two null-terminated strings)
            p = payload.find(b"\x00", sep + 3)
            if p != -1:
                p2 = payload.find(b"\x00", p + 1)
                if p2 != -1:
                    try:
                        return payload[:sep] + b" " + zlib.decompress(payload[p2 + 1 :])
                    except zlib.error:
                        pass
    return payload


def strip_png(data: bytes) -> tuple[bytes, list[str], list[str]]:
    if not data.startswith(PNG_SIG):
        raise ValueError("Not a valid PNG file")
    out = bytearray(PNG_SIG)
    removed, hints = [], []
    i = len(PNG_SIG)
    n = len(data)
    while i < n:
        if i + 8 > n:
            raise ValueError("Truncated PNG chunk header")
        length = struct.unpack(">I", data[i : i + 4])[0]
        ctype = data[i + 4 : i + 8]
        total = 12 + length
        if i + total > n:
            raise ValueError("Truncated PNG chunk body")
        if ctype in PNG_DROP:
            removed.append(ctype.decode("ascii"))
            hints.extend(_detect_hints(_png_chunk_text(ctype, data[i + 8 : i + 8 + length])))
        else:
            out.extend(data[i : i + total])
        i += total
        if ctype == b"IEND":
            break
    return bytes(out), removed, sorted(set(hints))


def strip_webp(data: bytes) -> tuple[bytes, list[str], list[str]]:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("Not a valid WebP file")
    body = bytearray()
    removed, hints = [], []
    i = 12
    n = len(data)
    while i < n:
        if i + 8 > n:
            raise ValueError("Truncated WebP chunk header")
        fourcc = data[i : i + 4]
        size = struct.unpack("<I", data[i + 4 : i + 8])[0]
        padded = size + (size & 1)
        if i + 8 + padded > n:
            raise ValueError("Truncated WebP chunk body")
        payload = data[i + 8 : i + 8 + size]
        if fourcc in WEBP_DROP:
            removed.append(fourcc.decode("ascii").strip())
            hints.extend(_detect_hints(payload))
        else:
            if fourcc == b"VP8X" and size >= 1:
                # Clear EXIF (0x08) and XMP (0x04) feature bits so header matches remaining chunks
                flags = payload[0] & ~0x0C
                payload = bytes([flags]) + payload[1:]
            body.extend(fourcc)
            body.extend(struct.pack("<I", size))
            body.extend(payload)
            if size & 1:
                body.append(0)
        i += 8 + padded
    out = b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + bytes(body)
    return out, removed, sorted(set(hints))


def clean_bytes(data: bytes) -> tuple[bytes, list[str], list[str]]:
    if data.startswith(b"\xff\xd8"):
        return strip_jpeg(data)
    if data.startswith(PNG_SIG):
        return strip_png(data)
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return strip_webp(data)
    raise ValueError("Unsupported image format (only JPEG, PNG, and WebP are supported)")


def process_file(src: Path, inplace: bool) -> bool:
    data = src.read_bytes()
    cleaned, removed, hints = clean_bytes(data)
    dst = src if inplace else src.with_stem(f"{src.stem}_clean")
    dst.write_bytes(cleaned)
    tag = ", ".join(removed) if removed else "none"
    extra = f" | AI markers found: {', '.join(hints)}" if hints else ""
    print(f"{src.name} -> {dst.name} | stripped {len(removed)} chunk(s) [{tag}]{extra}")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Losslessly remove AI-generation metadata (EXIF, XMP, IPTC, C2PA) from JPEG/PNG/WebP images."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="Image file(s) or directories")
    parser.add_argument("-i", "--inplace", action="store_true", help="Overwrite original files instead of writing *_clean")
    args = parser.parse_args(argv)

    exts = {".jpg", ".jpeg", ".png", ".webp"}
    targets: list[Path] = []
    for p in args.paths:
        if p.is_dir():
            targets.extend(f for f in sorted(p.iterdir()) if f.is_file() and f.suffix.lower() in exts)
        elif p.is_file():
            targets.append(p)
        else:
            print(f"Skipping missing path: {p}", file=sys.stderr)

    if not targets:
        print("No matching image files found.", file=sys.stderr)
        return 1

    ok = True
    for t in targets:
        try:
            process_file(t, args.inplace)
        except Exception as exc:
            print(f"Error processing {t}: {exc}", file=sys.stderr)
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
