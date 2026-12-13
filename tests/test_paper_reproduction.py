"""Offline integration checks for the submitted paper, using only the standard library."""
import csv
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PaperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = Path(tmp.name)
        subprocess.run([sys.executable, "-S", str(ROOT / "scripts/reproduce_paper.py"),
                        "--out", tmp.name], cwd=tmp.name, check=True)

    def table(self, name):
        with (self.out / (name + ".csv")).open(encoding="utf8") as f:
            return list(csv.DictReader(f))

    def test_complete_report(self):
        self.assertTrue((self.out / "index.html").is_file())
        for n in range(1, 14):
            self.assertEqual(len(list(self.out.glob(f"{n:02}_*.csv"))), 1)
        for n in range(1, 8):
            self.assertTrue(ET.parse(self.out / f"figure{n}.svg").getroot().tag.endswith("svg"))

    def test_main_seed_zero(self):
        rows = self.table("seed0_selected")
        self.assertEqual([(int(r["syn_pass"]), int(r["py_pass"]), int(r["both"])) for r in rows],
                         [(0,111,0), (12,83,11), (7,72,6), (7,90,5), (0,0,0), (11,92,10), (18,23,5)])
        self.assertEqual([int(r["valid"]) for r in self.table("07_valid_pairs")],
                         [16,2,45,133,18,72])
        self.assertAlmostEqual(float(self.table("main_tests")[0]["exact_p"]), .286279, places=5)
        self.assertEqual([int(r["both_limits"]) for r in self.table("12_budget")],
                         [20,132,6,4,114,100])

    def test_original_three_seeds(self):
        gaps = self.table("three_seed_contrasts")
        self.assertEqual([int(r["ICL_both"]) for r in gaps[::2]], [20, 17, 23])
        self.assertEqual([float(r["gap_pp"]) for r in gaps[::2]], [2.24, 4.47, 3.05])
        self.assertEqual([int(r["extraction"]) for r in self.table("08_extraction")],
                         [0,22,22,28,21,44,49])
        self.assertEqual(sum(int(r["correct"]) for r in self.table("11_recovery")), 187)
        self.assertEqual(sum(int(r["rejected"]) for r in self.table("10_failures")), 2736)
        self.assertAlmostEqual(float(self.table("09_paired")[0]["grouped_p"]), .042776, places=5)


if __name__ == "__main__":
    unittest.main()
