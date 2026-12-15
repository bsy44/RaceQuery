import unittest

from services.openf1_service import _lap_ends


class LapEndsTest(unittest.TestCase):
    def test_lap_end_is_session_time_and_first_lap_ends_when_the_second_starts(self):
        laps = [
            {"driver_number": 1, "lap_number": 1, "date_start": None, "lap_duration": None},
            {"driver_number": 1, "lap_number": 2, "date_start": "2026-05-03T13:03:10+00:00", "lap_duration": 90.5},
            {"driver_number": 1, "lap_number": 3, "date_start": None, "lap_duration": None},
        ]
        self.assertEqual(_lap_ends(laps, "2026-05-03T13:00:00+00:00"), {(1, 1): 190.0, (1, 2): 280.5})


if __name__ == "__main__":
    unittest.main()
