import struct
import unittest
import zlib

from strip_ai_meta import clean_bytes


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


class StripAiMetaTests(unittest.TestCase):
    def test_jpeg_strips_app1_app11_app13_keeps_app0_and_scan(self):
        app0 = b"\xff\xe0" + struct.pack(">H", 7) + b"JFIF\x00"
        app1 = b"\xff\xe1" + struct.pack(">H", 16) + b"DigitalSourceType"[:14]
        app11 = b"\xff\xeb" + struct.pack(">H", 6) + b"c2pa"
        app13 = b"\xff\xed" + struct.pack(">H", 6) + b"IPTC"
        sos = b"\xff\xda\x00\x04\x01\x02\xaa\xbb\xff\xd9"
        raw = b"\xff\xd8" + app0 + app1 + app11 + app13 + sos

        cleaned, removed, hints = clean_bytes(raw)
        self.assertEqual(cleaned, b"\xff\xd8" + app0 + sos)
        self.assertEqual(removed, ["APP1(EXIF/XMP)", "APP11(C2PA/JUMBF)", "APP13(IPTC)"])
        self.assertIn("c2pa", hints)

    def test_png_strips_text_exif_cabx_keeps_ihdr_idat_iend(self):
        sig = b"\x89PNG\r\n\x1a\n"
        ihdr = _png_chunk(b"IHDR", b"\x00" * 13)
        text = _png_chunk(b"tEXt", b"parameters\x00Gemini")
        cabx = _png_chunk(b"caBX", b"c2pa-manifest")
        idat = _png_chunk(b"IDAT", b"\x78\x9c\x03\x00\x00\x00\x00\x01")
        iend = _png_chunk(b"IEND", b"")
        raw = sig + ihdr + text + cabx + idat + iend

        cleaned, removed, hints = clean_bytes(raw)
        self.assertEqual(cleaned, sig + ihdr + idat + iend)
        self.assertEqual(removed, ["tEXt", "caBX"])
        self.assertEqual(hints, ["c2pa", "gemini", "parameters"])

    def test_webp_strips_exif_xmp_and_clears_vp8x_flags(self):
        vp8x = b"VP8X" + struct.pack("<I", 10) + bytes([0x0C]) + b"\x00" * 9
        vp8 = b"VP8 " + struct.pack("<I", 4) + b"\x01\x02\x03\x04"
        exif = b"EXIF" + struct.pack("<I", 4) + b"Exif"
        xmp = b"XMP " + struct.pack("<I", 4) + b"c2pa"
        body = vp8x + vp8 + exif + xmp
        raw = b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body

        cleaned, removed, hints = clean_bytes(raw)
        self.assertEqual(removed, ["EXIF", "XMP"])
        self.assertEqual(hints, ["c2pa"])
        # VP8X flags byte should now have EXIF (0x08) and XMP (0x04) cleared
        self.assertEqual(cleaned[20], 0x00)
        self.assertEqual(struct.unpack("<I", cleaned[4:8])[0], len(cleaned) - 8)


if __name__ == "__main__":
    unittest.main()
