"""Exporte chaque réponse de l'API en fichier JSON statique, servi par Hostinger
à côté du front : plus de serveur à réveiller en production.

Une URL /races/2026/1/Q-results devient le fichier races/2026/1/Q-results.json ;
le front ajoute « .json » à ses requêtes en production.
Usage : python export_static_api.py [dossier de sortie, par défaut dist/api]
"""
import os
import shutil
import sys

from utils.data_utils import get_path

sys.path.insert(0, get_path(".."))  # app.py est à la racine du dépôt
from app import app  # noqa: E402

DEFAULT_OUTPUT = get_path("..", "dist", "api")
# Code de séance utilisé par le front dans /<code>-results
SESSION_CODES = {
    "Practice 1": "FP1", "Practice 2": "FP2", "Practice 3": "FP3",
    "Qualifying": "Q", "Sprint Qualifying": "SQ", "Sprint Shootout": "SQ",
    "Sprint": "S", "Race": "R",
}


def seasons():
    ergast_dir = get_path("data_cache", "ergast")
    return sorted(int(d) for d in os.listdir(ergast_dir) if d.isdigit())


def export(output_dir=DEFAULT_OUTPUT):
    """Écrit tous les fichiers et renvoie la liste des URL en erreur."""
    shutil.rmtree(output_dir, ignore_errors=True)
    client = app.test_client()
    failed = []

    def save(path):
        resp = client.get("/" + path)
        if resp.status_code != 200:
            failed.append(f"{path} : HTTP {resp.status_code}")
            return None
        file = os.path.join(output_dir, *path.split("/")) + ".json"
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "wb") as f:
            f.write(resp.data)
        return resp.get_json()

    for year in seasons():
        for driver in save(f"drivers/{year}") or []:
            save(f"drivers/{year}/{driver['driverId']}/detail")
            save(f"drivers/{year}/{driver['driverId']}/season-results")
        for team in save(f"teams/{year}") or []:
            save(f"teams/{year}/{team['constructorId']}")
            save(f"teams/{year}/{team['constructorId']}/stats")
        for kind in ("drivers", "teams"):
            save(f"{kind}/{year}/standings")
            save(f"{kind}/{year}/championship-evolution")

        for race in save(f"races/{year}") or []:
            gp_round = race["round"]
            save(f"races/{year}/{gp_round}")
            save(f"races/{year}/{gp_round}/track-dominance")
            for code in {SESSION_CODES[s["name"]] for s in race.get("sessions", []) if s["name"] in SESSION_CODES}:
                save(f"races/{year}/{gp_round}/{code}-results")

    # Hostinger renvoie index.html (200) pour un chemin absent : ici, un fichier manquant doit être une 404
    with open(os.path.join(output_dir, ".htaccess"), "w", encoding="utf-8") as f:
        f.write("RewriteEngine Off\n")
        # Fichier de suivi de FTP-Deploy-Action : liste tout le serveur, ne doit pas être public
        f.write('<Files ".ftp-deploy-sync-state.json">\n  Require all denied\n</Files>\n')
    return failed


if __name__ == "__main__":
    output = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUTPUT
    errors = export(output)
    count = sum(len(files) for _, _, files in os.walk(output))
    print(f"{count} fichiers exportés dans {output}")
    for error in errors:
        print(f"⚠️ {error}")
