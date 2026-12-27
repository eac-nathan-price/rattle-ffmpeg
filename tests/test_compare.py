"""Check the comparison harness without building Rattle."""
from contextlib import redirect_stdout
from io import StringIO
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import compare


class ComparisonTests(unittest.TestCase):
    def result_for(self, ref, ours, *args):
        def run(command, cwd):
            code = ours if "build/ffmpeg" in command else ref
            return subprocess.CompletedProcess(command, code, "0,0,0,1,4,hash\n", "diagnostic" if code else "")

        empty = dict.fromkeys(["SETUP", "LISTS", "FILE", "BACK", "NEAR", "PROBE", "COPY", "H264", "VP8", "VP9"], {})
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(compare, run=run, SAME={"case": ""}, **empty), \
                patch("sys.argv", ["compare", "--ours", "build", "--work", tmp, *args]), \
                redirect_stdout(StringIO()) as log, self.assertRaises(SystemExit) as exit_info:
            compare.main()
        return exit_info.exception.code, log.getvalue()

    def test_matching_success(self):
        self.assertEqual(self.result_for(0, 0)[0], 0)

    def test_matching_output_on_failure(self):
        self.assertEqual(self.result_for(0, 1)[0], 1)

    def test_unavailable_reference(self):
        code, log = self.result_for(1, 0, "--strict")
        self.assertEqual(code, 1)
        self.assertIn("1 skipped", log)

    def test_unknown_selection(self):
        self.assertEqual(self.result_for(0, 0, "typo")[0], 1)
