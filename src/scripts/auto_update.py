"""Mise à jour automatique des données, lancée toutes les 30 min par GitHub Actions
(.github/workflows/auto-update.yml).

1 h après la fin d'une séance, on génère son fichier. Après une qualification,
une qualification sprint, un sprint ou une course, on met aussi à jour Ergast
(classements, résultats), les statistiques et la liste des pilotes et écuries,
plus la track dominance après une qualification. Une donnée encore indisponible
est retentée au passage suivant, pendant 3 jours au plus.
"""
import json
import os

import fastf1
import pandas as pd

from utils.data_utils import get_path, ensure_directory_exists
import preprocess_fastf1_sessions as sessions
import preprocess_ergast as ergast
import preprocess_drivers_and_teams as static_data
import preprocess_stats as stats
import preprocess_track_dominance as dominance

DELAY = pd.Timedelta(hours=1)
RETRY_WINDOW = pd.Timedelta(days=3)
DURATIONS = {"Race": pd.Timedelta(hours=2)}  # les autres séances : 1 h
COMPETITIVE = {"Qualifying", "Sprint Qualifying", "Sprint Shootout", "Sprint", "Race"}
# Séances dont Ergast publie les résultats (pas de résultats de qualification sprint)
ERGAST_KIND = {"Qualifying": "qualifying", "Sprint": "sprint", "Race": "race"}
CACHE_DIR = get_path("data", "fastf1_cache")


def due_sessions(schedule, now):
    """[(manche, séance, date de début)] des séances finies depuis plus d'1 h et depuis moins de 3 jours."""
    due = []
    for _, event in schedule.iterrows():
        for i in range(1, 6):
            name, start = event.get(f"Session{i}"), event.get(f"Session{i}DateUtc")
            if not isinstance(name, str) or pd.isna(start):
                continue
            ready = pd.Timestamp(start) + DURATIONS.get(name, pd.Timedelta(hours=1)) + DELAY
            if ready <= now < ready + RETRY_WINDOW:
                due.append((int(event["RoundNumber"]), name, pd.Timestamp(start)))
    return due


def ergast_has_round(year, kind, gp_round):
    path = get_path("data_cache", "ergast", str(year), "results", f"{year}_{kind}_results.json")
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as f:
        return any(str(row.get("round")) == str(gp_round) for row in json.load(f))


def run(now=None):
    now = now or pd.Timestamp.now(tz="UTC").tz_localize(None)
    year = now.year
    ensure_directory_exists(CACHE_DIR)
    fastf1.Cache.enable_cache(CACHE_DIR)

    schedule = fastf1.get_event_schedule(year, include_testing=False)
    due = due_sessions(schedule[schedule["EventName"].notna()], now)
    if not due:
        print("Aucune séance à traiter.")
        return

    use_f1tv = sessions.has_f1tv_token()
    need_ergast = need_dominance = False
    for gp_round, name, start in due:
        path = sessions.session_path(year, gp_round, name)
        if not os.path.exists(path):
            print(f"R{gp_round} {name} : génération de la séance")
            sessions.preprocess_session(year, gp_round, name, start, use_f1tv)
            if not os.path.exists(path):
                continue  # pas encore de données : retenté au prochain passage
            need_ergast |= name in COMPETITIVE
        kind = ERGAST_KIND.get(name)
        need_ergast |= bool(kind) and not ergast_has_round(year, kind, gp_round)
        need_dominance |= name == "Qualifying"

    if need_dominance:
        dominance.run_season(year)  # ne traite que les qualifications sans fichier
    if need_ergast:
        ergast.preprocess_all_ergast(year, year)
        stats.process_year(year)
        try:  # nouveau pilote en cours de saison ; une erreur ici ne doit pas bloquer le push du reste
            static_data.preprocess_static_data(year)
        except Exception as e:
            print(f"⚠️ Pilotes et écuries non mis à jour : {type(e).__name__}: {e}")


if __name__ == "__main__":
    run()
