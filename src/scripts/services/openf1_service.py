"""Source de repli OpenF1 (https://api.openf1.org) pour les sessions.

Depuis octobre 2026, les données live timing de la F1 (utilisées par FastF1)
exigent un compte F1TV Access. OpenF1 est gratuit et sans compte : ce module
reconstruit les fichiers de session au MÊME format que ceux générés à partir de
FastF1 (results / laps / stints), pour que le reste de l'appli ne voie aucune
différence.

Limites connues par rapport à FastF1 :
- TrackStatus n'est pas disponible par tour (laissé vide).
- IsPersonalBest est recalculé (meilleur tour personnel au moment du tour).
- GridPosition vient des résultats Ergast déjà téléchargés
  (preprocess_ergast.py), OpenF1 ne fournissant pas toujours la grille.
"""
import glob
import hashlib
import json
import os
import time

import pandas as pd
import requests

from utils.data_utils import get_path, ensure_directory_exists
from services.session_service import generate_id, normalize_team_id

BASE_URL = "https://api.openf1.org/v1"
CACHE_DIR = get_path("data", "openf1_cache")
MIN_INTERVAL_S = 2.1          # OpenF1 gratuit : 3 req/s et ~30 req/min
MAX_RETRIES = 7

_last_request_ts = 0.0
_sessions_by_year = {}


# --------------------------------------------------------------------------
# Accès API (throttle + retry + cache disque)
# --------------------------------------------------------------------------

def _cache_path(endpoint, params):
    key = endpoint + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
    return os.path.join(CACHE_DIR, hashlib.sha1(key.encode()).hexdigest() + ".json")


def _get(endpoint, use_cache=True, **params):
    """GET sur OpenF1. Renvoie une liste (vide si aucune donnée)."""
    global _last_request_ts
    path = _cache_path(endpoint, params)
    if use_cache and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    for attempt in range(MAX_RETRIES):
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_request_ts)
        if wait > 0:
            time.sleep(wait)
        _last_request_ts = time.monotonic()

        resp = requests.get(f"{BASE_URL}/{endpoint}", params=params, timeout=60)
        if resp.status_code == 429:
            wait = min(60, 5 * 2 ** attempt)
            print(f"      ⏳ OpenF1 : limite atteinte, nouvel essai dans {wait}s...")
            time.sleep(wait)
            continue
        if resp.status_code == 404:
            return []  # {"detail": "No results found."}
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            return []
        if use_cache and data:
            ensure_directory_exists(CACHE_DIR)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        return data

    raise RuntimeError(f"OpenF1 : trop de requêtes refusées (429) sur /{endpoint}")


def find_session_key(year, session_name, session_date_utc):
    """Trouve la session OpenF1 correspondant à une session FastF1 (même nom,
    même jour à ±1 jour)."""
    if year not in _sessions_by_year:
        # Pas de cache disque : la liste s'enrichit au fil de la saison.
        _sessions_by_year[year] = _get("sessions", use_cache=False, year=year)

    target = pd.Timestamp(session_date_utc)
    if target.tzinfo is None:
        target = target.tz_localize("UTC")

    for s in _sessions_by_year[year]:
        if s.get("is_cancelled") or s.get("session_name") != session_name:
            continue
        if abs(pd.Timestamp(s["date_start"]) - target) <= pd.Timedelta(days=1):
            return s["session_key"]
    return None


# --------------------------------------------------------------------------
# Formatage (identique aux fichiers FastF1 existants)
# --------------------------------------------------------------------------

def _num(val, as_float=False):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "nan"
    return str(float(val)) if as_float else str(int(round(float(val))))


def _ms(seconds):
    return "nan" if seconds is None else str(int(round(seconds * 1000)))


def _td(seconds):
    """Même rendu que str(pd.Timedelta) dans les fichiers FastF1 :
    '0 days 00:01:36.477000'."""
    return "NaT" if seconds is None else str(pd.Timedelta(seconds=round(seconds, 3)))


def _load_reference_data(year, gp_round, session_name):
    """Infos qu'OpenF1 ne fournit pas : DriverId (format Ergast) et grille."""
    driver_ids = {}

    # 1) Fichiers de session déjà générés (les plus récents écrasent les anciens)
    sessions_dir = get_path("data_cache", "sessions", str(year))
    for f in sorted(glob.glob(os.path.join(sessions_dir, "*.json")), key=os.path.getmtime):
        try:
            with open(f, encoding="utf-8") as fh:
                for r in json.load(fh).get("results", []):
                    if r.get("DriverNumber") and r.get("DriverId"):
                        driver_ids[str(r["DriverNumber"])] = r["DriverId"]
        except (OSError, ValueError):
            continue

    # 2) Classement pilotes Ergast (prioritaire : ids officiels)
    ergast_dir = get_path("data_cache", "ergast", str(year))
    standings_path = os.path.join(ergast_dir, "driver", f"{year}_driver_standings.json")
    if os.path.exists(standings_path):
        with open(standings_path, encoding="utf-8") as fh:
            for d in json.load(fh).get("standings", []):
                if d.get("driverNumber") and d.get("driverId"):
                    driver_ids[str(d["driverNumber"])] = d["driverId"]

    # 3) Grille de départ depuis les résultats Ergast
    grid = {}
    kind = "sprint" if session_name == "Sprint" else "race" if session_name == "Race" else None
    if kind:
        results_path = os.path.join(ergast_dir, "results", f"{year}_{kind}_results.json")
        if os.path.exists(results_path):
            with open(results_path, encoding="utf-8") as fh:
                for r in json.load(fh):
                    if str(r.get("round")) == str(gp_round) and r.get("grid") not in (None, ""):
                        grid[str(r.get("driverNumber") or r.get("number"))] = r["grid"]

    return driver_ids, grid


def _driver_fields(drv, driver_ids):
    num = str(drv["driver_number"])
    first, last = drv.get("first_name") or "", drv.get("last_name") or ""
    team_name = drv.get("team_name") or ""
    return {
        "DriverNumber": num,
        "BroadcastName": drv.get("broadcast_name") or "",
        "Abbreviation": drv.get("name_acronym") or "",
        "DriverId": driver_ids.get(num) or generate_id(last or drv.get("name_acronym")),
        "TeamName": team_name,
        "TeamColor": drv.get("team_colour") or "",
        "TeamId": normalize_team_id(None, team_name),
        "FirstName": first,
        "LastName": last,
        "FullName": f"{first} {last}".strip(),
        "HeadshotUrl": drv.get("headshot_url") or "",
        "CountryCode": drv.get("country_code") or "",
    }


def _stint_for_lap(stints, lap_number):
    for s in stints:
        start, end = s.get("lap_start"), s.get("lap_end")
        if start is not None and start <= lap_number and (end is None or lap_number <= end):
            return s
    return None


def _lap_ends(laps_raw, session_start):
    """Heure de séance (ms) à la fin de chaque tour, comme Time chez FastF1. Le 1er tour n'a pas
    toujours de date_start : sa fin est alors le début du tour suivant."""
    starts = {(lap["driver_number"], lap["lap_number"]): lap.get("date_start") for lap in laps_raw}
    ends = {}
    for lap in laps_raw:
        key = (lap["driver_number"], lap["lap_number"])
        if lap.get("date_start") and lap.get("lap_duration") is not None:
            end = pd.Timestamp(lap["date_start"]) + pd.Timedelta(seconds=lap["lap_duration"])
        elif starts.get((key[0], key[1] + 1)):
            end = pd.Timestamp(starts[(key[0], key[1] + 1)])
        else:
            continue
        ends[key] = (end - pd.Timestamp(session_start)).total_seconds()
    return ends


def _build_laps_and_stints(laps_raw, stints_raw, abbr, session_start):
    stints_by_drv = {}
    for s in sorted(stints_raw, key=lambda x: (x["driver_number"], x.get("stint_number") or 0)):
        stints_by_drv.setdefault(s["driver_number"], []).append(s)

    laps, best_lap_compound = [], {}
    best_so_far = {}
    lap_ends = _lap_ends(laps_raw, session_start)
    for lap in sorted(laps_raw, key=lambda x: (x["driver_number"], x["lap_number"])):
        num, lap_no = lap["driver_number"], lap["lap_number"]
        duration = lap.get("lap_duration")
        stint = _stint_for_lap(stints_by_drv.get(num, []), lap_no)

        is_pb = False
        if duration is not None and (num not in best_so_far or duration < best_so_far[num]):
            best_so_far[num] = duration
            is_pb = True
            best_lap_compound[num] = stint.get("compound") if stint else None

        tyre_life = None
        if stint and stint.get("lap_start") is not None:
            tyre_life = (stint.get("tyre_age_at_start") or 0) + lap_no - stint["lap_start"] + 1

        laps.append({
            "Driver": abbr.get(num, str(num)),
            "LapNumber": _num(lap_no, as_float=True),
            "IsPersonalBest": str(is_pb),
            "Compound": (stint or {}).get("compound") or "",
            "TyreLife": _num(tyre_life, as_float=True),
            "Stint": _num((stint or {}).get("stint_number"), as_float=True),
            "Time_ms": _ms(lap_ends.get((num, lap_no))),
            "LapTime_ms": _ms(duration),
            "Sector1Time_ms": _ms(lap.get("duration_sector_1")),
            "Sector2Time_ms": _ms(lap.get("duration_sector_2")),
            "Sector3Time_ms": _ms(lap.get("duration_sector_3")),
            "TrackStatus": "",
        })

    stints = []
    for num, drv_stints in stints_by_drv.items():
        for s in drv_stints:
            stints.append({
                "Driver": abbr.get(num, str(num)),
                "Stint": _num(s.get("stint_number"), as_float=True),
                "Compound": s.get("compound") or "",
                "TyreLife": _num((s.get("tyre_age_at_start") or 0) + 1, as_float=True),
            })
    stints.sort(key=lambda x: (x["Driver"], float(x["Stint"]) if x["Stint"] != "nan" else 0))

    last_compound = {num: (s[-1].get("compound") or "") for num, s in stints_by_drv.items()}
    return laps, stints, best_lap_compound, last_compound


def _ordered(results_raw):
    """Classés d'abord, puis non classés (plus de tours d'abord), comme FastF1."""
    def has_pos(r):  # OpenF1 peut renvoyer None ou un texte ("RT") pour les non classés
        return isinstance(r.get("position"), int)
    classified = sorted([r for r in results_raw if has_pos(r)], key=lambda r: r["position"])
    others = sorted([r for r in results_raw if not has_pos(r)],
                    key=lambda r: -(r.get("number_of_laps") or 0))
    return classified + others


def _race_rows(results_raw, drivers, driver_ids, grid, last_compound):
    rows = []
    for pos, r in enumerate(_ordered(results_raw), start=1):
        num = r["driver_number"]
        gap = r.get("gap_to_leader")
        lapped = isinstance(gap, str) and "LAP" in gap.upper()

        if r.get("dsq"):
            status, classified = "Disqualified", "D"
        elif r.get("dns"):
            status, classified = "Did not start", "W"
        elif r.get("dnf"):
            # Abandon après 90 % de la course : toujours classé (ex: PIA sprint Singapour)
            status = "Retired"
            classified = str(pos) if isinstance(r.get("position"), int) else "R"
        else:
            status, classified = ("Lapped" if lapped else "Finished"), str(pos)

        # FastF1 : Time = temps total pour le vainqueur, écart pour les autres
        if pos == 1 and r.get("duration") is not None:
            t = r["duration"]
        elif isinstance(gap, (int, float)) and not r.get("dnf"):
            t = gap
        else:
            t = None

        rows.append({
            **_driver_fields(drivers.get(num, {"driver_number": num}), driver_ids),
            "Position": _num(pos, as_float=True),
            "ClassifiedPosition": classified,
            "GridPosition": _num(grid.get(str(num)), as_float=True),
            "Q1": "NaT", "Q2": "NaT", "Q3": "NaT",
            "Time": _td(t),
            "Status": status,
            "Points": _num(r.get("points") or 0, as_float=True),
            "Laps": _num(r.get("number_of_laps"), as_float=True),
            "Time_ms": "nan" if t is None else str(float(round(t * 1000))),
            "Tyre": last_compound.get(num, ""),
        })
    return rows


def _qualifying_rows(results_raw, drivers, driver_ids, best_compound):
    rows = []
    for pos, r in enumerate(_ordered(results_raw), start=1):
        num = r["driver_number"]
        q = r.get("duration")
        q = q if isinstance(q, list) else [q]
        q = (q + [None, None, None])[:3]
        rows.append({
            **_driver_fields(drivers.get(num, {"driver_number": num}), driver_ids),
            "Position": _num(pos, as_float=True),
            "ClassifiedPosition": "",
            "GridPosition": "nan",
            "Q1": _td(q[0]), "Q2": _td(q[1]), "Q3": _td(q[2]),
            "Time": "NaT",
            "Status": "",
            "Points": "nan",
            "Laps": "nan",
            "Time_ms": "",
            "Tyre": best_compound.get(num) or "",
        })
    return rows


def _practice_rows(results_raw, drivers, driver_ids, best_compound):
    rows = []
    for pos, r in enumerate(_ordered(results_raw), start=1):
        num = r["driver_number"]
        laps = r.get("number_of_laps") or 0
        best = r.get("duration")
        rows.append({
            **_driver_fields(drivers.get(num, {"driver_number": num}), driver_ids),
            "Position": str(pos),
            "ClassifiedPosition": str(pos),
            "Status": "Finished" if laps > 0 else "No Time",
            "Laps": str(int(laps)),
            "Time_ms": "" if best is None else str(int(round(best * 1000))),
            "Tyre": best_compound.get(num) or "",
        })
    return rows


def _practice_results_from_laps(laps_raw):
    """Classement d'essais libres reconstruit depuis les tours (meilleur temps)."""
    by_drv = {}
    for lap in laps_raw:
        d = by_drv.setdefault(lap["driver_number"], {"laps": 0, "best": None})
        d["laps"] += 1
        dur = lap.get("lap_duration")
        if dur is not None and (d["best"] is None or dur < d["best"]):
            d["best"] = dur
    ranked = sorted(by_drv.items(), key=lambda kv: (kv[1]["best"] is None, kv[1]["best"] or 0))
    return [{"position": i, "driver_number": num, "number_of_laps": d["laps"], "duration": d["best"]}
            for i, (num, d) in enumerate(ranked, start=1)]


# --------------------------------------------------------------------------
# Point d'entrée
# --------------------------------------------------------------------------

def build_session_data(year, gp_round, session_name, session_date_utc, event_name, location):
    """Construit le dict de session (même format que FastF1) ou None si OpenF1
    n'a pas (encore) de données pour cette session."""
    session_key = find_session_key(year, session_name, session_date_utc)
    if session_key is None:
        print(f"      ⚠️ OpenF1 : session {session_name} introuvable.")
        return None

    results_raw = _get("session_result", session_key=session_key)
    drivers_raw = _get("drivers", session_key=session_key)
    is_practice = "Practice" in session_name
    if not drivers_raw or (not results_raw and not is_practice):
        print(f"      ⚠️ OpenF1 : pas encore de résultats pour {session_name}.")
        return None
    laps_raw = _get("laps", session_key=session_key)
    if not results_raw:
        # Essais libres sans classement officiel : on le reconstruit depuis les tours
        results_raw = _practice_results_from_laps(laps_raw)
        if not results_raw:
            print(f"      ⚠️ OpenF1 : pas de données pour {session_name}.")
            return None
    stints_raw = _get("stints", session_key=session_key)

    drivers = {d["driver_number"]: d for d in drivers_raw}
    abbr = {num: d.get("name_acronym") or str(num) for num, d in drivers.items()}
    driver_ids, grid = _load_reference_data(year, gp_round, session_name)
    session_start = next(s["date_start"] for s in _sessions_by_year[year] if s["session_key"] == session_key)
    laps, stints, best_compound, last_compound = _build_laps_and_stints(laps_raw, stints_raw, abbr, session_start)

    if session_name in ("Race", "Sprint"):
        results = _race_rows(results_raw, drivers, driver_ids, grid, last_compound)
    elif "Qualifying" in session_name or "Shootout" in session_name:
        results = _qualifying_rows(results_raw, drivers, driver_ids, best_compound)
    else:
        results = _practice_rows(results_raw, drivers, driver_ids, best_compound)

    return {
        "info": {
            "year": year,
            "round": gp_round,
            "name": event_name,
            "session_type": session_name,
            "location": location,
            "source": "openf1",
        },
        "results": results,
        "laps": laps,
        "stints": stints,
    }
