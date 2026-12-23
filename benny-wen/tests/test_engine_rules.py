"""T2 part A: status rules on in-memory lists (no runner, no Terraform). Also the
Section 2.2 examples and T5 is in test_cli.py."""
import itertools, unittest
from helpers import *  # noqa  (sets sys.path)
from driftcheck import engine

N, C, F = "no_changes", "changes_present", "failed"   # 0, 2, failed (1 or timeout)

# Section 2.2 table and F3/F4 acceptance checks: (results, status, checks used)
EXAMPLES = [
    ([N, N], "in sync", 2), ([C], "drifted", 1), ([N, C], "unknown", 2),
    ([F, F, F], "unknown", 3), ([F, N, N], "in sync", 3), ([N, F, N, N], "in sync", 4),
    ([N, F, N, F, N, F], "unknown", 6),
]


class T2A(unittest.TestCase):
    def test_examples(self):
        for res, status, used in EXAMPLES:
            s, _, u = engine.decide(iter(res))
            self.assertEqual((s, u), (status, used), res)

    def test_every_sequence_up_to_length_6(self):
        total = ins = 0
        for n in range(1, 7):
            for seq in itertools.product([N, C, F, F], repeat=n):  # F twice = exit 1 and timeout
                try:
                    s, _, used = engine.decide(iter(seq))
                except ValueError:
                    continue   # sequence too short to decide; longer ones cover it
                total += 1
                self.assertLessEqual(used, 6)
                if s == "in sync":
                    ins += 1
                    self.assertEqual(seq[used - 2:used], (N, N), seq)
                if s == "drifted":
                    self.assertEqual(seq[used - 1], C)
        self.assertGreater(total, 0)
        print("T2A: decided sequences checked: %d, of which in sync: %d" % (total, ins))

    def test_never_asks_for_seventh(self):
        # 6 results alternating 0,failed always decides at 6
        s, _, u = engine.decide(iter([N, F, N, F, N, F]))
        self.assertEqual(u, 6)


if __name__ == "__main__":
    unittest.main()
