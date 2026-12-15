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


class LapValuesTest(unittest.TestCase):
    def test_missing_lap_is_none_and_incomplete_last_lap_is_dropped(self):
        laps = [{"LapNumber": "2.0", "LapTime_ms": "nan"}, {"LapNumber": "1.0", "LapTime_ms": "90000.0"},
                {"LapNumber": "3.0", "LapTime_ms": "91000.0"}, {"LapNumber": "4.0", "LapTime_ms": "nan"}]
        self.assertEqual(RaceService(2025, 1)._lap_values(laps, 3, "LapTime_ms"), [90000.0, None, 91000.0])


if __name__ == "__main__":
    unittest.main()
