"""Run with python3 tests/output_safety.py build/ffmpeg on Linux."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave


class OutputSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "input.wav"
        with wave.open(str(self.source), "wb") as wav:
            wav.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            wav.writeframes(bytes(96000))
        self.original = self.source.read_bytes()

    def convert(self, *args):
        return subprocess.run([str(program), *args], cwd=self.root, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=30)

    def test_aliases(self):
        (self.root / "symbolic.wav").symlink_to(self.source)
        (self.root / "hard.wav").hardlink_to(self.source)
        for name in ["input.wav", "./input.wav", "file:input.wav", str(self.source),
                     "symbolic.wav", "hard.wav"]:
            with self.subTest(name=name):
                result = self.convert("-y", "-i", "input.wav", name)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"same as Input", result.stderr)
                self.assertEqual(self.source.read_bytes(), self.original)

    def test_literal_percent(self):
        out = self.root / "100%.wav"
        out.write_bytes(b"keep")
        result = self.convert("-n", "-i", "input.wav", out.name)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(out.read_bytes(), b"keep")

    def test_explicit_webm(self):
        result = self.convert("-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=1",
                              "-i", "input.wav", "-f", "webm", "-")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"V_VP8", result.stdout)
        self.assertIn(b"A_OPUS", result.stdout)


if __name__ == "__main__":
    program = Path(sys.argv.pop(1)).resolve()
    unittest.main()
