import unittest

import pandas as pd

from auto_update import due_sessions

T = pd.Timestamp


class DueSessionsTest(unittest.TestCase):
    def setUp(self):
        self.schedule = pd.DataFrame([{
            "RoundNumber": 5,
            "Session1": "Practice 1", "Session1DateUtc": T("2026-05-01 10:00"),
            "Session4": "Qualifying", "Session4DateUtc": T("2026-05-02 14:00"),
            "Session5": "Race", "Session5DateUtc": T("2026-05-03 13:00"),
        }])

    def names(self, now):
        return [name for _, name, _ in due_sessions(self.schedule, T(now))]

    def test_session_is_due_one_hour_after_its_end(self):
        self.assertEqual(self.names("2026-05-02 15:59"), ["Practice 1"])
        self.assertEqual(self.names("2026-05-02 16:00"), ["Practice 1", "Qualifying"])

    def test_race_lasts_two_hours(self):
        self.assertNotIn("Race", self.names("2026-05-03 15:59"))
        self.assertIn("Race", self.names("2026-05-03 16:00"))

    def test_retries_stop_after_three_days(self):
        self.assertEqual(self.names("2026-05-04 12:00"), ["Qualifying", "Race"])
        self.assertEqual(self.names("2026-05-04 12:01"), ["Qualifying", "Race"])
        self.assertNotIn("Practice 1", self.names("2026-05-04 12:00"))

    def test_missing_sessions_are_skipped(self):
        self.assertEqual(due_sessions(pd.DataFrame([{"RoundNumber": 1}]), T("2026-05-04")), [])


if __name__ == "__main__":
    unittest.main()
