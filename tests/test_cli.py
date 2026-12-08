"""Verify field-photo-safe-upload through its installed CLI."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path



def command(*args, expected=0, input=None, cwd=None):
    """Run the installed command and require the expected exit status."""
    result = subprocess.run(["field-photo-safe-upload", *args], input=input, text=True, cwd=cwd,
                            capture_output=True, timeout=12)
    if result.returncode != expected:
        raise AssertionError(f"status {result.returncode}: {result.stderr}")
    return result


class CommandTests(unittest.TestCase):
    """Exercise the external command and its resulting state."""


    def test_conflict_retry_and_unavailable_inventory(self):
        """Keep originals intact across a failed upload, retry, and unavailable inventory."""
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            local, server = folder / "field", folder / "archive"
            local.mkdir()
            for name, body in {"same.jpg": b"same", "conflict.jpg": b"new", "new.jpg": b"photo"}.items():
                (local / name).write_bytes(body)
            failed = command(local, server, expected=2)
            self.assertIn("server inventory unavailable", failed.stderr)
            self.assertFalse(server.exists())
            server.mkdir()
            (server / "same.jpg").write_bytes(b"same")
            (server / "conflict.jpg").write_bytes(b"old")
            expected = {"identical": ["same.jpg"], "conflicts": ["conflict.jpg"],
                        "uploaded": [], "pending": ["new.jpg"]}
            self.assertEqual(json.loads(command(local, server, "--simulate-failure", "new.jpg").stdout), expected)
            self.assertFalse((server / "new.jpg").exists())
            result = json.loads(command(local, server).stdout)
            self.assertEqual(result, expected | {"uploaded": ["new.jpg"], "pending": []})
            self.assertEqual((server / "conflict.jpg").read_bytes(), b"old")
            self.assertEqual((server / "new.jpg").read_bytes(), b"photo")
            self.assertEqual(json.loads(command(local, server).stdout)["uploaded"], [])


if __name__ == "__main__":
    unittest.main()
