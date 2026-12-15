import unittest

from races.race_service import RaceService


def lap(number, stint, compound, life):
    return {"LapNumber": f"{number}.0", "Stint": stint, "Compound": compound, "TyreLife": life}


class BuildStintsTest(unittest.TestCase):
    def setUp(self):
        self.build = RaceService(2025, 1)._build_stints

    def test_tyre_change_opens_a_stint_even_on_the_same_compound(self):
        laps = [lap(1, "1.0", "SOFT", "1.0"), lap(2, "1.0", "SOFT", "2.0"), lap(3, "2.0", "SOFT", "1.0")]
        self.assertEqual(self.build(laps, 3), [
            {"compound": "SOFT", "start": 1, "end": 2},
            {"compound": "SOFT", "start": 3, "end": 3},
        ])

    def test_pit_lane_drive_through_is_not_a_stop(self):
        laps = [lap(1, "1.0", "HARD", "1.0"), lap(2, "2.0", "HARD", "2.0")]
        self.assertEqual(self.build(laps, 2), [{"compound": "HARD", "start": 1, "end": 2}])

    def test_incomplete_last_lap_is_ignored_and_missing_compound_is_unknown(self):
        laps = [lap(1, "nan", "nan", "nan"), lap(2, "nan", "", "nan")]
        self.assertEqual(self.build(laps, 1), [{"compound": "UNKNOWN", "start": 1, "end": 1}])

    def test_disqualified_driver_keeps_his_laps(self):
        self.assertEqual(len(self.build([lap(1, "1.0", "SOFT", "1.0")], 0)), 1)


if __name__ == "__main__":
    unittest.main()
