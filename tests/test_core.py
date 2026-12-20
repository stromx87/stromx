import unittest

from app.main import fmt_count, parse_range, valid_file_signature
from app.security import hash_password, verify_password
from app.db import normalize_database_url
from app import storage



class DatabaseUrlTests(unittest.TestCase):
    def test_postgres_legacy_scheme_is_normalized(self):
        self.assertEqual(
            normalize_database_url("postgres://user:pass@host/db"),
            "postgresql://user:pass@host/db",
        )

    def test_modern_postgres_scheme_is_unchanged(self):
        url = "postgresql://user:pass@host/db"
        self.assertEqual(normalize_database_url(url), url)

    def test_sqlite_url_is_unchanged(self):
        url = "sqlite:///./data/stromx.db"
        self.assertEqual(normalize_database_url(url), url)


class StorageModeTests(unittest.TestCase):
    def test_local_storage_is_default_without_r2_credentials(self):
        self.assertFalse(storage.R2_ENABLED)
        self.assertIsNone(storage.public_url("sample.mp4"))


class FormattingTests(unittest.TestCase):
    def test_count_formatting(self):
        self.assertEqual(fmt_count(0), "0")
        self.assertEqual(fmt_count(999), "999")
        self.assertEqual(fmt_count(1200), "1.2K")
        self.assertEqual(fmt_count(1_500_000), "1.5M")


class ByteRangeTests(unittest.TestCase):
    def test_full_range(self):
        self.assertEqual(parse_range("bytes=0-", 100), (0, 99))

    def test_bounded_range(self):
        self.assertEqual(parse_range("bytes=10-19", 100), (10, 19))

    def test_suffix_range(self):
        self.assertEqual(parse_range("bytes=-10", 100), (90, 99))

    def test_end_is_clamped_to_file_size(self):
        self.assertEqual(parse_range("bytes=90-200", 100), (90, 99))

    def test_missing_header(self):
        self.assertIsNone(parse_range(None, 100))

    def test_rejects_multiple_ranges(self):
        self.assertFalse(parse_range("bytes=0-1,4-5", 100))

    def test_rejects_unsatisfiable_ranges(self):
        for header in ("bytes=100-", "bytes=10-9", "bytes=-0", "items=0-1", "bytes=x-y"):
            with self.subTest(header=header):
                self.assertFalse(parse_range(header, 100))


class UploadSignatureTests(unittest.TestCase):
    def test_video_signatures(self):
        self.assertTrue(valid_file_signature(b"0000ftypisom", ".mp4"))
        self.assertTrue(valid_file_signature(b"\x1a\x45\xdf\xa3" + b"data", ".webm"))
        self.assertTrue(valid_file_signature(b"OggS" + b"data", ".ogv"))

    def test_image_signatures(self):
        self.assertTrue(valid_file_signature(b"\xff\xd8\xffdata", ".jpg", image=True))
        self.assertTrue(valid_file_signature(b"\x89PNG\r\n\x1a\n" + b"data", ".png", image=True))
        self.assertTrue(valid_file_signature(b"RIFFxxxxWEBP" + b"data", ".webp", image=True))

    def test_rejects_mismatched_signatures(self):
        self.assertFalse(valid_file_signature(b"not a video", ".mp4"))
        self.assertFalse(valid_file_signature(b"not an image", ".png", image=True))


class PasswordTests(unittest.TestCase):
    def test_password_round_trip(self):
        encoded = hash_password("correct horse battery staple")
        self.assertTrue(verify_password("correct horse battery staple", encoded))
        self.assertFalse(verify_password("wrong password", encoded))

    def test_malformed_hash_is_rejected(self):
        self.assertFalse(verify_password("anything", "invalid"))

if __name__ == "__main__":
    unittest.main()
