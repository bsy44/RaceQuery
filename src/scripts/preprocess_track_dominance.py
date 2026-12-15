"""Track dominance des qualifications : tracé de la piste et temps de passage
de chaque pilote sur son meilleur tour, à chaque mini-secteur.

Source OpenF1 (disponible depuis 2023). La distance parcourue vient de la
vitesse intégrée (car_data) : les horodatages des positions X/Y sont trop
imprécis pour chronométrer un mini-secteur, ils ne servent qu'au tracé.
Le front compare deux pilotes : sur chaque mini-secteur, le plus rapide est
celui qui y a passé le moins de temps.
"""
import json
import os

import fastf1
import numpy as np
import pandas as pd

from utils.data_utils import get_path, save_json, ensure_directory_exists
from services import openf1_service

OUTPUT_DIR = get_path("data_cache", "track_dominance")
SESSIONS_DIR = get_path("data_cache", "sessions")
CACHE_DIR = get_path("data", "fastf1_cache")
N_POINTS = 300    # points du tracé de la piste
N_SEGMENTS = 25   # mini-secteurs comparés (N_POINTS doit en être un multiple)


def _fraction_grid(t, dist, start, duration, n):
    """Distances aux n+1 fractions égales du tour (de start à start+duration)."""
    d0, d1 = np.interp([start, start + duration], t, dist)
    return np.linspace(d0, d1, n + 1)


def lap_times(samples, start, duration, n=N_SEGMENTS):
    """samples : [(t_s, vitesse_kmh)] triés, couvrant le tour avec une marge.
    Renvoie le temps écoulé (s) à chacune des n+1 fractions du tour."""
    t = np.array([s[0] for s in samples], dtype=float)
    v = np.array([s[1] for s in samples], dtype=float) / 3.6
    dist = np.concatenate([[0.0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(t))])
    # Voiture arrêtée = distance constante : on garde le premier instant de chaque distance
    dist_u, idx = np.unique(dist, return_index=True)
    return np.interp(_fraction_grid(t, dist, start, duration, n), dist_u, t[idx]) - start


def track_outline(points, start, duration, n=N_POINTS):
    """points : [(t_s, x, y)] triés. Renvoie n+1 positions régulières sur le tour."""
    t = np.array([p[0] for p in points], dtype=float)
    xy = np.array([(p[1], p[2]) for p in points], dtype=float)
    dist = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
    d = _fraction_grid(t, dist, start, duration, n)
    return np.column_stack([np.interp(d, dist, xy[:, 0]), np.interp(d, dist, xy[:, 1])])


def _seconds(date):
    return pd.Timestamp(date).timestamp()


def _lap_window(session_key, endpoint, num, lap):
    """Échantillons OpenF1 du tour, avec 2 s de marge de chaque côté."""
    start, margin = pd.Timestamp(lap["date_start"]), pd.Timedelta(seconds=2)
    return openf1_service._get(endpoint, session_key=session_key, driver_number=num, **{
        "date>": (start - margin).isoformat(),
        "date<": (start + pd.Timedelta(seconds=lap["lap_duration"]) + margin).isoformat(),
    })


def best_lap(laps, row):
    """Meilleur tour du pilote. OpenF1 garde les tours annulés (limites de piste) : on écarte
    ceux plus rapides que son meilleur temps officiel en Q1/Q2/Q3 (à 1 ms près)."""
    official = [pd.Timedelta(row[q]).total_seconds() for q in ("Q1", "Q2", "Q3")
                if row.get(q) not in (None, "", "NaT", "nan")]
    floor = min(official) - 0.001 if official else 0
    return min((lap for lap in laps if lap["lap_duration"] >= floor), key=lambda lap: lap["lap_duration"], default=None)


def build_dominance(session_key, results):
    """results : lignes du fichier de session (ordre du classement)."""
    laps_by_driver = {}
    for lap in openf1_service._get("laps", session_key=session_key):
        if lap.get("lap_duration") and lap.get("date_start"):
            laps_by_driver.setdefault(lap["driver_number"], []).append(lap)

    drivers, track = [], None
    for row in results:
        num = int(float(row["DriverNumber"]))
        lap = best_lap(laps_by_driver.get(num, []), row)
        if not lap:
            continue
        start, duration = _seconds(lap["date_start"]), lap["lap_duration"]
        car = _lap_window(session_key, "car_data", num, lap)
        if len(car) < 30:
            continue
        if track is None:  # tracé du pilote le mieux classé
            loc = _lap_window(session_key, "location", num, lap)
            if len(loc) >= 30:
                points = [(_seconds(p["date"]), p["x"], p["y"]) for p in loc]
                track = track_outline(points, start, duration).round().astype(int).tolist()
        times = lap_times([(_seconds(c["date"]), c["speed"]) for c in car], start, duration)
        drivers.append({
            "code": row["Abbreviation"],
            "lap_ms": round(duration * 1000),
            "times_ms": (times * 1000).round().astype(int).tolist(),
        })

    return {"track": track, "drivers": drivers} if track else None


def run_season(year):
    ensure_directory_exists(CACHE_DIR)
    fastf1.Cache.enable_cache(CACHE_DIR)
    schedule = fastf1.get_event_schedule(year, include_testing=False)

    for _, event in schedule.iterrows():
        r_num = event["RoundNumber"]
        filename = f"{year}_R{r_num}_Qualifying.json"
        session_path = os.path.join(SESSIONS_DIR, str(year), filename)
        out_name = f"{year}_R{r_num}_TrackDominance.json"
        if not os.path.exists(session_path) or os.path.exists(os.path.join(OUTPUT_DIR, str(year), out_name)):
            continue

        q_date = next((event.get(f"Session{i}DateUtc") for i in range(1, 6)
                       if event.get(f"Session{i}") == "Qualifying"), None)
        session_key = openf1_service.find_session_key(year, "Qualifying", q_date) if q_date is not None else None
        if session_key is None:
            print(f"⚠️ R{r_num} : qualification introuvable sur OpenF1.")
            continue

        print(f"--- R{r_num} {event['EventName']} ---")
        with open(session_path, encoding="utf-8") as f:
            results = json.load(f)["results"]
        data = build_dominance(session_key, results)
        if data:
            save_json(OUTPUT_DIR, year, out_name, data)
        else:
            print(f"⚠️ R{r_num} : pas de positions disponibles.")


if __name__ == "__main__":
    run_season(2026)
