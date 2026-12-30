from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.config import Settings  # noqa: E402
from parakh_api.storage import (  # noqa: E402
    InvalidObjectKey, LocalObjectStore, ObjectExists, ObjectNotFound, build_store, new_object_key, validate_key,
)

SIGNING = "s" * 40


class LocalObjectStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.now = [1_000_000.0]
        self.store = LocalObjectStore(self.tmp.name, signing_key=SIGNING, clock=lambda: self.now[0])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_roundtrip_exists_and_idempotent_delete(self) -> None:
        key = new_object_key("original")
        self.assertFalse(self.store.exists(key))
        self.store.put(key, b"pixels")
        self.assertTrue(self.store.exists(key))
        self.assertEqual(self.store.get(key), b"pixels")
        self.assertTrue(self.store.delete(key))
        self.assertFalse(self.store.delete(key))  # already gone: not an error
        with self.assertRaises(ObjectNotFound):
            self.store.get(key)

    def test_put_never_overwrites(self) -> None:
        key = new_object_key("original")
        self.store.put(key, b"first")
        with self.assertRaises(ObjectExists):
            self.store.put(key, b"second")
        self.assertEqual(self.store.get(key), b"first")

    def test_generated_keys_are_unique_and_valid(self) -> None:
        keys = {new_object_key(kind) for kind in ("original", "derived", "temp") for _ in range(200)}
        self.assertEqual(len(keys), 600)
        for key in keys:
            validate_key(key)

    def test_path_traversal_and_malformed_keys_are_rejected_everywhere(self) -> None:
        hostile = ["../etc/passwd", "original/../../x", "/abs/path", "original/ab/" + "a" * 31, "original/AB/" + "a" * 32, "original/ab/" + "a" * 32 + "/x",
                   "original\\ab\\" + "a" * 32, "unknown/ab/" + "a" * 32, "original/ab/" + "a" * 32 + ".jpg", "", "original/ab/../" + "a" * 32, "C:/windows/x"]
        for key in hostile:
            for operation in (lambda k: self.store.put(k, b"x"), self.store.get, self.store.exists, self.store.delete):
                with self.assertRaises(InvalidObjectKey, msg=key):
                    operation(key)
        outside = Path(self.tmp.name).parent / "escaped"
        self.assertFalse(outside.exists())

    def test_files_are_created_inside_root_only(self) -> None:
        key = new_object_key("temp")
        self.store.put(key, b"x")
        for path in Path(self.tmp.name).rglob("*"):
            self.assertTrue(path.resolve().is_relative_to(Path(self.tmp.name).resolve()))

    def test_list_entries_ignores_foreign_files(self) -> None:
        key = new_object_key("original")
        self.store.put(key, b"abc")
        (Path(self.tmp.name) / "notes.txt").write_text("not ours")
        (Path(self.tmp.name) / "original" / "ab").mkdir(parents=True, exist_ok=True)
        (Path(self.tmp.name) / "original" / "ab" / "stray.tmp").write_text("not ours")
        entries = list(self.store.list_entries())
        self.assertEqual([entry.key for entry in entries], [key])
        self.assertEqual(entries[0].size, 3)

    def test_failed_write_leaves_no_partial_file(self) -> None:
        key = new_object_key("original")
        with patch("parakh_api.storage.local.os.fsync", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.store.put(key, b"data")
        self.assertFalse(self.store.exists(key))
        self.assertEqual(list(self.store.list_entries()), [])

    def test_signed_access_token_lifecycle(self) -> None:
        key = new_object_key("original")
        url = self.store.access_url(key, subject="obj-1", expires_in=60)
        self.assertTrue(url.startswith("/media/"))
        token = url.removeprefix("/media/")
        self.assertEqual(self.store.verify_access_token(token), "obj-1")
        self.now[0] += 61
        self.assertIsNone(self.store.verify_access_token(token))  # expired

    def test_tampered_foreign_and_garbage_tokens_are_rejected(self) -> None:
        token = self.store.access_url(new_object_key("original"), subject="obj-1", expires_in=60).removeprefix("/media/")
        body, signature = token.split(".")
        self.assertIsNone(self.store.verify_access_token(body + "." + signature[:-2] + "AA"))
        self.assertIsNone(self.store.verify_access_token(token + "x"))
        other = LocalObjectStore(self.tmp.name, signing_key="z" * 40, clock=lambda: self.now[0])
        self.assertIsNone(other.verify_access_token(token))  # different key: not valid
        for garbage in ("", "abc", ".", "a.b", "%%%.%%%", "e30.e30"):
            self.assertIsNone(self.store.verify_access_token(garbage))

    def test_short_signing_key_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            LocalObjectStore(self.tmp.name, signing_key="short")

    def test_build_store_follows_configuration(self) -> None:
        settings = Settings.from_environment()
        import dataclasses
        built = build_store(dataclasses.replace(settings, storage_dir=self.tmp.name))
        self.assertIsInstance(built, LocalObjectStore)
        self.assertEqual(built.root, Path(self.tmp.name).resolve())

    def test_unsupported_backend_and_missing_prod_key_are_rejected(self) -> None:
        with patch.dict(os.environ, {"PARAKH_STORAGE_BACKEND": "s3"}):
            with self.assertRaisesRegex(ValueError, "STORAGE_BACKEND"):
                Settings.from_environment()
        with patch.dict(os.environ, {"PARAKH_ENV": "production"}):
            os.environ.pop("PARAKH_STORAGE_SIGNING_KEY", None)
            with self.assertRaisesRegex(ValueError, "SIGNING_KEY"):
                Settings.from_environment()

    def test_default_storage_dir_is_not_a_served_directory(self) -> None:
        directory = Path(Settings.from_environment().storage_dir)
        self.assertNotIn("apps", directory.parts[-4:])
        self.assertNotIn("dist", directory.parts)


if __name__ == "__main__":
    unittest.main()
