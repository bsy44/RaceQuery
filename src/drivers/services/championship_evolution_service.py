from cache_reader import load_json_file

# Codes courts des Grands Prix. Un simple découpage des 3 premières lettres est
# ambigu (Australian / Austrian -> AUS).
GP_CODES = {
    "Abu Dhabi": "ABU",
    "Australian": "AUS",
    "Austrian": "AUT",
    "Azerbaijan": "AZE",
    "Bahrain": "BHR",
    "Barcelona": "BAR",
    "Belgian": "BEL",
    "British": "GBR",
    "Canadian": "CAN",
    "Chinese": "CHN",
    "Dutch": "NED",
    "Emilia Romagna": "EMI",
    "French": "FRA",
    "Hungarian": "HUN",
    "Italian": "ITA",
    "Japanese": "JPN",
    "Las Vegas": "LVG",
    "Mexico City": "MEX",
    "Miami": "MIA",
    "Monaco": "MON",
    "Qatar": "QAT",
    "Saudi Arabian": "KSA",
    "Singapore": "SIN",
    "Spanish": "ESP",
    "São Paulo": "SAO",
    "United States": "USA",
}


class ChampionshipEvolutionService:
    def __init__(self, year: int):
        self.year = year

    def get_driver_evolution(self) -> dict:
        rounds, drivers = self._get_evolution("driver", "driver_standings", "driverId", lambda row: {
            "driverId": row.get("driverId"),
            "fullName": f"{row.get('givenName')} {row.get('familyName')}",
            "code": row.get("code") or row.get("driverCode"),
            "team": self._last_value(row.get("constructorNames")),
            "team_id": self._last_value(row.get("constructorIds")),
        })
        return {"rounds": rounds, "drivers": drivers}

    def get_team_evolution(self) -> dict:
        rounds, teams = self._get_evolution("team", "constructor_standings", "constructorId", lambda row: {
            "team": row.get("constructorName"),
            "team_id": row.get("constructorId"),
        })
        return {"rounds": rounds, "teams": teams}

    def _get_evolution(self, folder: str, suffix: str, id_key: str, describe) -> tuple[list, list]:
        directory = f'data_cache/ergast/{self.year}/{folder}'
        main_data = load_json_file(directory, f'{self.year}_{suffix}.json') or {}

        max_round = int(main_data.get("round", 0))
        if max_round == 0:
            return [], []

        # Dans l'ordre du classement actuel
        standings = main_data.get("standings", [])
        entries = [{**describe(row), "points": []} for row in standings]

        for r in range(1, max_round + 1):
            round_data = load_json_file(directory, f'{self.year}_R{r}_{suffix}.json') or []
            points = {row.get(id_key): float(row.get("points", 0)) for row in round_data}

            for row, entry in zip(standings, entries):
                # None (et pas 0) tant que le pilote ou l'écurie n'est pas encore apparu
                entry["points"].append(points.get(row.get(id_key)))

        return self._get_rounds(max_round), entries

    def _get_rounds(self, max_round: int) -> list[dict]:
        schedule = load_json_file(f'data_cache/ergast/{self.year}', f'{self.year}_schedule.json') or []
        events = {int(event["round"]): event for event in schedule}

        rounds = []
        for r in range(1, max_round + 1):
            event = events.get(r, {})
            name = event.get("short_name") or f"R{r}"
            short = name.replace(" Grand Prix", "")
            rounds.append({
                "round": r,
                "name": name,
                "code": GP_CODES.get(short, short[:3].upper()),
                "country": event.get("country"),
            })
        return rounds

    @staticmethod
    def _last_value(value) -> str:
        """Dernière écurie de la saison. Le cache stocke les listes en texte : "['rb', 'red_bull']"."""
        if isinstance(value, str):
            value = [v.strip("'\" ") for v in value.strip("[] ").split(",")]
        return value[-1] if value else "Inconnu"
