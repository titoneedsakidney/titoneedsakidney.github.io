import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learner_core as core

RULES = dict(value_key="size", describe=lambda c: f"thing about {c['size']:.0f}", min_count=3, match=0.3, dormant_days=14, retire_days=60, assign_key="thing")


def ev(start, size):
    return {"start": start, "minutes": 1, "size": size, "thing": None}


class CoreTests(unittest.TestCase):
    def test_a_repeating_value_gets_an_id_that_stays_and_an_owner_name(self):
        state = core.load_state(Path("/nonexistent"), "s1")
        events = core.adapt([ev(1000 * i, 50) for i in range(1, 5)], "a", state, 5000, **RULES)
        self.assertEqual({"a-01"}, {e["thing"] for e in events})
        core.apply_owner_names(state, [{"channel": "a", "size": 52, "name": "Kettle"}], value_key="size", match=0.3)
        later = core.adapt([ev(6000, 55)], "a", state, 7000, **RULES)
        self.assertEqual(("a-01", "Kettle", "owner_confirmed"), (later[0]["thing"], later[0]["label"], later[0]["confidence"]))

    def test_state_round_trips(self):
        with tempfile.TemporaryDirectory() as d:
            core.save_state({"schema": "s1", "next": {"a": 1}, "clusters": {}}, Path(d) / "x.json")
            self.assertEqual(1, core.load_state(Path(d) / "x.json", "s1")["next"]["a"])


if __name__ == "__main__":
    unittest.main()
