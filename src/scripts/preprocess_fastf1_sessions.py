import os

import fastf1
import pandas as pd
from fastf1.exceptions import DataNotLoadedError, F1AuthError, RateLimitExceededError
from fastf1.internals.f1account import token_manager
from utils.data_utils import get_path, save_json, ensure_directory_exists, clean_nat_values
from services import session_service, openf1_service


BASE_OUTPUT_DIR = get_path("data_cache", "sessions")
CACHE_DIR = get_path("data", "fastf1_cache")


def has_f1tv_token() -> bool:
    """True si un jeton F1TV valide est enregistré (python -m fastf1 auth f1tv --authenticate)."""
    token = token_manager.get_stored()
    return token is not None and token.is_valid()


def is_in_fastf1_cache(session) -> bool:
    """True si les données de timing de la session sont déjà dans le cache
    FastF1 local : elles se chargent alors sans compte F1TV."""
    rel_path = session.api_path.replace("/static/", "", 1).strip("/")
    return os.path.exists(os.path.join(CACHE_DIR, rel_path, "_extended_timing_data.ff1pkl"))


def _session_has_data(session) -> bool:
    """FastF1 ne lève pas d'exception quand le chargement échoue (ex: 401 sans
    authentification F1TV) : il log des warnings et laisse la session vide.
    On vérifie donc explicitement que les données sont bien présentes."""
    try:
        laps = session.laps
        results = session.results
    except DataNotLoadedError:
        return False
    return results is not None and not results.empty and laps is not None and not laps.empty


def _load_with_fastf1(session, year, gp_round, session_name):
    session.load(laps=True, telemetry=False, weather=False)
    if not _session_has_data(session):
        return None

    results = session_service.process_results(session, session_name, year)
    laps, stints = session_service.process_laps_and_stints(session)

    return {
        "info": clean_nat_values({
            "year": year,
            "round": gp_round,
            "name": session.event['EventName'] if hasattr(session, 'event') else "Unknown",
            "session_type": session_name,
            "location": session.event['Location'] if hasattr(session, 'event') else ""
        }),
        "results": results,
        "laps": laps,
        "stints": stints
    }


def session_path(year, gp_round, session_name):
    """Chemin du fichier JSON d'une séance (le Sprint Shootout de 2023 devient SprintQualifying)."""
    norm_name = "SprintQualifying" if "Shootout" in session_name else session_name.replace(' ', '')
    return os.path.join(BASE_OUTPUT_DIR, str(year), f"{year}_R{gp_round}_{norm_name}.json")


def preprocess_session(year, gp_round, session_name, session_date_utc, use_f1tv):
    print(f"   ⏳ Traitement de {session_name}...")
    try:
        session = fastf1.get_session(year, gp_round, session_name)
        session_data = None

        # FastF1 : si on a un compte F1TV, ou si la session est déjà en cache.
        # Sinon on ne l'appelle pas (il demanderait des identifiants F1TV).
        if use_f1tv or is_in_fastf1_cache(session):
            session_data = _load_with_fastf1(session, year, gp_round, session_name)

        if session_data is None:
            print(f"      ↪️ Source OpenF1 pour {session_name}")
            session_data = openf1_service.build_session_data(
                year, gp_round, session_name, session_date_utc,
                event_name=str(session.event['EventName']),
                location=str(session.event['Location']),
            )

        if session_data is None:
            print(f"      ⚠️ Aucune donnée disponible pour R{gp_round} {session_name} : fichier existant conservé.")
            return

        save_json(BASE_OUTPUT_DIR, year, os.path.basename(session_path(year, gp_round, session_name)), session_data)

    except (F1AuthError, RateLimitExceededError):
        # Erreurs bloquantes pour toutes les sessions suivantes : on arrête tout.
        raise
    except Exception as e:
        print(f"❌ Erreur critique R{gp_round} {session_name}: {type(e).__name__}: {e}")


def run_season(year):
    ensure_directory_exists(CACHE_DIR)
    fastf1.Cache.enable_cache(CACHE_DIR)

    use_f1tv = has_f1tv_token()
    print(f"\n=== 🏁 DÉMARRAGE DE LA SAISON {year} ===")
    if not use_f1tv:
        print("ℹ️ Pas de compte F1TV connecté : cache FastF1 local, sinon OpenF1.")

    schedule = fastf1.get_event_schedule(year, include_testing=False)
    schedule = schedule[schedule['EventName'].notna()].reset_index(drop=True)
    now_utc = pd.Timestamp.now(tz="UTC").tz_localize(None)

    try:
        for _, event in schedule.iterrows():
            r_num = event['RoundNumber']
            print(f"\n--- GP Manche {r_num} : {event['EventName']} ---")

            for i in range(1, 6):
                s_type = event.get(f"Session{i}")
                if not isinstance(s_type, str):
                    continue
                s_date = event.get(f"Session{i}DateUtc")
                if pd.notna(s_date) and pd.Timestamp(s_date) > now_utc:
                    print(f"   ⏭️ {s_type} pas encore disputée, ignorée.")
                    continue
                preprocess_session(year, r_num, s_type, s_date, use_f1tv)

    except F1AuthError as e:
        print(f"\n❌ Authentification F1TV impossible : {e}\n"
              f"   Reconnecte-toi avec : python -m fastf1 auth f1tv --authenticate")
    except RateLimitExceededError as e:
        print(f"\n❌ Limite d'appels API atteinte ({e}). Relance le script dans une heure.")


if __name__ == "__main__":
    run_season(2026)
