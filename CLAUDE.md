# RaceQuery — backend

API Flask du site de statistiques F1 (le front Angular est dans `C:/Users/Boubacar/WebstormProjects/RaceQuery-frontend`). L'API ne calcule presque rien à la volée : elle sert des fichiers JSON préparés à l'avance par des scripts.

## Organisation
- `app.py` : point d'entrée, enregistre les blueprints `drivers`, `teams` et `races` (dossiers `src/<domaine>/` avec contrôleur et service).
- `src/cache_reader.py` : lecture des JSON de `src/data_cache/`.
- `src/data_cache/` : données préparées, **versionnées dans git** (sessions, ergast, stats, track_dominance).
- `src/scripts/preprocess_*.py` : génération des données. FastF1 exige un compte F1TV depuis octobre 2026 ; sans compte, la source de repli est OpenF1 (`scripts/services/openf1_service.py`, limité à ~30 requêtes/min, d'où des scripts longs : ~15-20 min par saison).
- `src/data/fastf1_cache` et `src/data/openf1_cache` : caches non versionnés.
- En production, l'API n'est plus servie par Flask : `src/scripts/export_static_api.py` écrit la réponse de chaque route en fichier JSON, envoyé sur Hostinger (`racequery.fr/api/`) par `.github/workflows/deploy-api.yml`. **Toute nouvelle route doit être ajoutée à cet export**, sinon le front recevra une 404.
- `src/scripts/auto_update.py` : lancé toutes les 30 min par GitHub Actions (`.github/workflows/auto-update.yml`, qui doit être sur `master` pour être planifié). 1 h après chaque séance, il génère les données manquantes et les pousse sur `devlop`.

## Commandes
Le `.venv` n'a pas `fastf1` : utiliser le Python global (`~/AppData/Local/Programs/Python/Python311/python.exe`), avec `src` dans le `PYTHONPATH`.
- Tests du service des courses : `cd src && python -m unittest races.test_race_service`
- Tests des scripts : `cd src/scripts && PYTHONPATH=<chemin>/src python -m unittest test_preprocess_track_dominance`
- Lancer un script : `cd src/scripts && PYTHONPATH=<chemin>/src python preprocess_<nom>.py` (en arrière-plan, c'est long)
- L'API sur le port 5000 est lancée par l'utilisateur : ne jamais l'arrêter. Pour tester une nouvelle route, lancer une autre instance (`PORT=5001`).

## Git
- Branches `feature/<nom>` depuis `develop` (attention : la branche distante s'appelle `devlop`). Branche principale : `master`.
- Messages de commit en français : `type(scope): description`.
- Commits et PR uniquement au nom de l'utilisateur : aucune ligne `Co-Authored-By` ni mention de Claude.
- Ne jamais forcer un push sans accord explicite.
