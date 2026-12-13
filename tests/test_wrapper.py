import os
import pty
import select
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "upstream" / "examples" / "example_m686.ini"
WRAPPER = ROOT / "m686ctl"


class WrapperTests(unittest.TestCase):
    def test_apply_is_blocked_without_explicit_flag(self):
        result = subprocess.run(
            [str(WRAPPER), "--binary", "/usr/bin/echo", "apply", str(CONFIG)],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Refusing to write", result.stderr)

    def test_read_dispatch_always_selects_m686(self):
        result = subprocess.run(
            [str(WRAPPER), "--binary", "/usr/bin/echo", "read"],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "-R - -M 686")

    def test_output_file_is_not_overwritten_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "existing.ini"
            output.write_text("keep me", encoding="utf-8")
            result = subprocess.run(
                [str(WRAPPER), "--binary", "/usr/bin/echo", "read", "--output", str(output)],
                cwd=ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(output.read_text(encoding="utf-8"), "keep me")

    def test_apply_requires_typed_confirmation_before_dispatch(self):
        master, slave = pty.openpty()
        proc = subprocess.Popen(
            [str(WRAPPER), "--binary", "/usr/bin/echo", "apply", str(CONFIG), "--confirm-write"],
            cwd=ROOT, stdin=slave, stdout=slave, stderr=slave, close_fds=True,
        )
        os.close(slave)
        output = bytearray()
        try:
            deadline = time.monotonic() + 5
            while b"Type WRITE M686 to continue:" not in output:
                remaining = deadline - time.monotonic()
                self.assertGreater(remaining, 0, "confirmation prompt did not appear")
                ready, _, _ = select.select([master], [], [], remaining)
                self.assertTrue(ready, "confirmation prompt did not appear")
                output.extend(os.read(master, 4096))
            os.write(master, b"WRITE M686\n")
            proc.wait(timeout=5)
            while True:
                ready, _, _ = select.select([master], [], [], 0.1)
                if not ready:
                    break
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
            self.assertEqual(proc.returncode, 0)
            self.assertIn(b"-c", output)
            self.assertIn(b"-M 686", output)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            os.close(master)


if __name__ == "__main__":
    unittest.main()
