import unittest

from preprocess_track_dominance import best_lap, lap_times, track_outline


class LapTimesTest(unittest.TestCase):
    def test_elapsed_time_follows_distance_and_skips_a_stop(self):
        # 36 km/h (10 m/s), arrêt complet de t=5,5 à t=6,5 ; le tour va de t=2 à t=9 (60 m)
        samples = [(t / 4, 0 if 5.5 < t / 4 < 6.5 else 36) for t in range(0, 45)]
        times = lap_times(samples, start=2, duration=7, n=6)
        # Tolérance : la vitesse est échantillonnée tous les 0,25 s
        for got, expected in zip(times, [0, 1, 2, 3, 5, 6, 7]):
            self.assertAlmostEqual(got, expected, delta=0.2)


class TrackOutlineTest(unittest.TestCase):
    def test_points_are_evenly_spaced_on_the_lap(self):
        points = [(t, t * 10, 0) for t in range(0, 12)]
        self.assertEqual([round(x) for x in track_outline(points, start=2, duration=6, n=3)[:, 0]], [20, 40, 60, 80])


class BestLapTest(unittest.TestCase):
    def test_deleted_lap_faster_than_official_time_is_skipped(self):
        laps = [{"lap_duration": 91.818}, {"lap_duration": 92.181}, {"lap_duration": 95.0}]
        row = {"Q1": "0 days 00:01:32.181000", "Q2": "NaT", "Q3": "NaT"}
        self.assertEqual(best_lap(laps, row)["lap_duration"], 92.181)

    def test_without_official_time_the_fastest_lap_is_kept(self):
        self.assertEqual(best_lap([{"lap_duration": 92.0}, {"lap_duration": 91.0}], {"Q1": "NaT"})["lap_duration"], 91.0)


if __name__ == "__main__":
    unittest.main()
