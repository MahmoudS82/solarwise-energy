"""Hosting runtime labels must never imply durable saves that do not exist."""
import os
import unittest
from unittest.mock import patch

from app.runtime import Runtime


class RuntimeTests(unittest.TestCase):
    def test_local_default_is_persistent_sqlite(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CHAMCHURI_DISK", None)
            os.environ.pop("VERCEL", None)
            snapshot = Runtime().snapshot()
        self.assertEqual(snapshot["hosting"], "local")
        self.assertEqual(snapshot["storage_mode"], "local_sqlite")
        self.assertIsNone(snapshot["durable_shared_storage"])

    def test_container_with_ephemeral_disk_is_labelled_and_fully_interactive(self):
        with patch.dict(os.environ, {"CHAMCHURI_DISK": "ephemeral"}):
            os.environ.pop("VERCEL", None)
            runtime = Runtime()
            snapshot = runtime.snapshot()
        self.assertEqual(snapshot["hosting"], "container")
        self.assertEqual(snapshot["storage_mode"], "container_ephemeral_sqlite")
        self.assertFalse(snapshot["durable_shared_storage"])
        self.assertTrue(snapshot["interactive_storage_enabled"])
        self.assertIn("reset", snapshot["message"])
        # A single container keeps every route available; nothing is blocked.
        self.assertIsNone(runtime.blocked("/api/scenarios", "POST"))


if __name__ == "__main__":
    unittest.main()
