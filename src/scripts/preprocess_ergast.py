import time

import fastf1
import pandas as pd
import requests
from fastf1.ergast import Ergast
from fastf1.exceptions import ErgastError, RateLimitExceededError
from utils.data_utils import get_path, save_json, ensure_directory_exists
from services import ergast_service

OUTPUT_DIR = get_path("data_cache", "ergast")
CACHE_DIR = get_path("data", "fastf1_cache")


class StandingsFetchError(Exception):
    """Un appel Ergast a échoué : on ne doit pas écraser les fichiers existants."""


def fetch_df(fetch, retries=3, expect_data=False, **kwargs):
    """Appelle l'API Ergast/Jolpica et renvoie le premier DataFrame (ou None si
    aucune donnée, ex: round pas encore couru).

    - 429 / erreur réseau : on réessaie avec un délai croissant.
    - RateLimitExceededError (limite FastF1 de 200 appels/h) : propagée, inutile
      de réessayer avant une heure.
    """
    for attempt in range(retries + 1):
        try:
            res = fetch(**kwargs)
            break
        except RateLimitExceededError:
            raise
        except (ErgastError, requests.RequestException) as e:
            if attempt == retries:
                raise
            wait = 10 * 2 ** attempt
            print(f"      ⚠️ Requête Ergast échouée ({e.__class__.__name__}), nouvel essai dans {wait}s...")
            time.sleep(wait)

    if isinstance(res, pd.DataFrame):
        df = res
    else:
        content = getattr(res, 'content', None)
        df = content[0] if content else None

    if expect_data and (df is None or df.empty):
        # Course déjà courue mais réponse vide : c'est sûrement une vieille
        # réponse du cache HTTP FastF1 (réutilisée en cas d'erreur 429).
        # On redemande sans cache.
        print(f"      ↻ Réponse vide pour {kwargs}, nouvelle requête sans cache...")
        with fastf1.Cache.disabled():
            return fetch_df(fetch, retries=retries, expect_data=False, **kwargs)
    return df


def process_standings(fetch, year, rounds, subfolder, file_suffix, init_empty, api, past_rounds=()):
    """Génère les classements round par round + le classement courant.
    Renvoie le dernier round couru, ou None si une erreur API a empêché la
    mise à jour (les fichiers existants sont alors conservés)."""
    last_valid, last_round = [], 0

    for r in rounds:
        try:
            df = fetch_df(fetch, season=year, round=r, expect_data=r in past_rounds)
        except RateLimitExceededError:
            raise
        except Exception as e:
            print(f"      ❌ Échec de récupération du classement R{r} : {e}")
            print(f"      ⚠️ {year}_{file_suffix}.json conservé tel quel (pas de réinitialisation à 0).")
            return None

        if df is None or df.empty:
            if r in past_rounds:
                print(f"      ⚠️ R{r} déjà courue mais pas encore publiée par Jolpica : classement arrêté à R{last_round}.")
            break  # round pas encore couru : fin de la progression

        last_valid = ergast_service.clean_and_convert_df(df, year)
        save_json(OUTPUT_DIR, year, f"{year}_R{r}_{file_suffix}.json", last_valid, subfolder)
        last_round = r

    if not last_valid:
        print(f"      ℹ️ Aucun classement trouvé. Initialisation à 0 pts...")
        last_valid = init_empty(api, year)
        last_round = 0

    if last_valid:
        save_json(OUTPUT_DIR, year, f"{year}_{file_suffix}.json",
                  {"season": year, "round": last_round, "standings": last_valid}, subfolder)
    return last_round



def preprocess_season_ergast(year: int):
    """
    Ingestion complète des données Ergast pour une saison donnée.
    Gère le calendrier, l'évolution des classements et les résultats de sessions.
    """
    api = Ergast(result_type='pandas')
    print(f"\n=== 📥 Ingestion des données Ergast pour {year} ===")

    # 1. CALENDRIER ET CARTE DES CIRCUITS
    try:
        schedule_resp = fastf1.get_event_schedule(year, include_testing=False)
        schedule = schedule_resp[schedule_resp['EventName'].notna()]

        print(f"   ⏳ Récupération de la carte des circuits...")
        # On récupère la map brute d'Ergast
        raw_circuit_map = ergast_service.get_official_circuit_map(api, year)

        # Correction spécifique pour 2026 :
        # Si FastF1 et Ergast sont décalés, on utilise une logique de repli par localisation
        # pour éviter que Bahrain n'affiche le circuit de Miami.
        rounds_info = {}
        formatted_schedule = []

        for _, row in schedule.iterrows():
            r_num = int(row['RoundNumber'])

            # On tente de récupérer le nom officiel via la map,
            # mais on vérifie la cohérence avec la localisation de FastF1
            location = str(row.get('Location', '')).lower()
            event_name = str(row.get('EventName', '')).lower()

            # Logique de sécurité pour les noms de circuits 2026
            official_circuit_name = raw_circuit_map.get(r_num)

            # Si c'est 2026 et que le nom semble décalé (ex: Bahrain avec Miami)
            # On force le nom basé sur la localisation de FastF1 qui est plus fiable
            if year == 2026:
                if "sakhir" in location or "bahrain" in event_name:
                    official_circuit_name = "Bahrain International Circuit"
                elif "jeddah" in location or "saudi" in event_name:
                    official_circuit_name = "Jeddah Corniche Circuit"
                elif "melbourne" in location:
                    official_circuit_name = "Albert Park Grand Prix Circuit"
                elif "shanghai" in location:
                    official_circuit_name = "Shanghai International Circuit"
                elif "suzuka" in location:
                    official_circuit_name = "Suzuka Circuit"
                elif "miami" in location:
                    official_circuit_name = "Miami International Autodrome"
                elif "monaco" in location:
                    official_circuit_name = "Circuit de Monaco"
                elif "barcelona" in location:
                    official_circuit_name = "Circuit de Barcelona-Catalunya"
                elif "montréal" in location or "montreal" in location:
                    official_circuit_name = "Circuit Gilles Villeneuve"
                elif "spielberg" in location:
                    official_circuit_name = "Red Bull Ring"
                elif "silverstone" in location:
                    official_circuit_name = "Silverstone Circuit"
                elif "budapest" in location:
                    official_circuit_name = "Hungaroring"
                elif "spa" in location:
                    official_circuit_name = "Circuit de Spa-Francorchamps"
                elif "zandvoort" in location:
                    official_circuit_name = "Circuit Zandvoort"
                elif "monza" in location:
                    official_circuit_name = "Autodromo Nazionale di Monza"
                elif "baku" in location:
                    official_circuit_name = "Baku City Circuit"
                elif "singapore" in location:
                    official_circuit_name = "Marina Bay Street Circuit"
                elif "austin" in location:
                    official_circuit_name = "Circuit of the Americas"
                elif "mexico" in location:
                    official_circuit_name = "Autódromo Hermanos Rodríguez"
                elif "são paulo" in location or "interlagos" in location:
                    official_circuit_name = "Autódromo José Carlos Pace"
                elif "las vegas" in location:
                    official_circuit_name = "Las Vegas Strip Street Circuit"
                elif "lusail" in location or "qatar" in location:
                    official_circuit_name = "Lusail International Circuit"
                elif "yas marina" in location or "abu dhabi" in location:
                    official_circuit_name = "Yas Marina Circuit"

            # Si on n'a toujours rien, on utilise le formateur générique avec la map (corrigée ou non)
            temp_map = {r_num: official_circuit_name} if official_circuit_name else raw_circuit_map
            event_info = ergast_service.format_event_info(row, year, temp_map)

            # On s'assure que le circuit_name final est bien celui qu'on a validé
            if official_circuit_name:
                event_info['circuit_name'] = official_circuit_name

            formatted_schedule.append(event_info)
            rounds_info[r_num] = {
                'gpName': event_info['short_name'],
                'country': event_info['country'],
                'date': row.get('EventDate')
            }

        save_json(OUTPUT_DIR, year, f"{year}_schedule.json", formatted_schedule)
        rounds = sorted(list(rounds_info.keys()))
        # Manches dont la course a eu lieu (avec 1 jour de marge pour la publication)
        limit = pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
        past_rounds = {r for r, info in rounds_info.items()
                       if pd.notna(info['date']) and pd.Timestamp(info['date']) <= limit}

    except Exception as e:
        print(f"❌ Erreur lors de la génération du calendrier : {e}")
        return

    # 2. CLASSEMENT PILOTES (ÉVOLUTION ROUND PAR ROUND)
    print(f"   ⏳ Traitement du Championnat Pilotes...")
    last_driver_round = process_standings(
        api.get_driver_standings, year, rounds, "driver", "driver_standings",
        ergast_service.initialize_empty_driver_standings, api, past_rounds
    )

    # 3. CLASSEMENT ÉQUIPES (ÉVOLUTION ROUND PAR ROUND)
    print(f"   ⏳ Traitement du Championnat Équipes...")
    last_team_round = process_standings(
        api.get_constructor_standings, year, rounds, "team", "constructor_standings",
        ergast_service.initialize_empty_team_standings, api, past_rounds
    )

    # 4. RÉSULTATS DES SESSIONS (POUR LES ROUNDS TERMINÉS)
    max_round_played = max(last_driver_round or 0, last_team_round or 0)

    if max_round_played > 0:
        print(f"   ⏳ Téléchargement des résultats de sessions jusqu'au Round {max_round_played}...")
        collected = {"race": [], "qualifying": [], "sprint": []}
        fetchers = {
            "race": api.get_race_results,
            "qualifying": api.get_qualifying_results,
            "sprint": api.get_sprint_results,
        }
        failed = set()

        for r in rounds:
            if r > max_round_played:
                continue

            meta = rounds_info.get(r, {'gpName': 'Unknown', 'country': 'Unknown'})

            for kind, fetch in fetchers.items():
                if kind in failed:
                    continue
                try:
                    # Le sprint n'existe pas à chaque manche : réponse vide normale
                    df = fetch_df(fetch, season=year, round=r,
                                  expect_data=(kind != "sprint" and r in past_rounds))
                except RateLimitExceededError:
                    raise
                except Exception as e:
                    print(f"      ❌ Résultats {kind} R{r} indisponibles : {e}")
                    failed.add(kind)
                    continue
                if df is not None and not df.empty:
                    df['round'], df['raceName'], df['country'] = r, meta['gpName'], meta['country']
                    collected[kind].extend(ergast_service.clean_and_convert_df(df, year))

        for kind, rows in collected.items():
            if kind in failed:
                print(f"      ⚠️ {year}_{kind}_results.json non mis à jour (données incomplètes).")
            elif rows:
                save_json(OUTPUT_DIR, year, f"{year}_{kind}_results.json", rows, "results")
    else:
        print(f"   ℹ️ Aucun résultat de session à télécharger.")


def preprocess_all_ergast(start_year=2022, end_year=2026):
    ensure_directory_exists(OUTPUT_DIR)
    ensure_directory_exists(CACHE_DIR)
    fastf1.Cache.enable_cache(CACHE_DIR)

    try:
        for year in range(start_year, end_year + 1):
            preprocess_season_ergast(year)
    except RateLimitExceededError as e:
        print(f"\n❌ Limite d'appels Jolpica/Ergast atteinte ({e}).\n"
              f"   Les fichiers non traités ont été conservés. Relance le script dans une heure.")
        return
    print("\n🎉 Prétraitement Ergast terminé avec succès !")


if __name__ == "__main__":
    preprocess_all_ergast(2026, 2026)