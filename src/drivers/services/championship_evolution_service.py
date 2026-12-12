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
        main_data = load_json_file(
            f'data_cache/ergast/{self.year}/driver',
            f'{self.year}_driver_standings.json'
        ) or {}

        max_round = int(main_data.get("round", 0))
        if max_round == 0:
            return {"rounds": [], "drivers": []}

        # Pilotes dans l'ordre du classement actuel
        drivers = [
            {
                "driverId": row.get("driverId"),
                "fullName": f"{row.get('givenName')} {row.get('familyName')}",
                "code": row.get("code") or row.get("driverCode"),
                "team": self._last_value(row.get("constructorNames")),
                "team_id": self._last_value(row.get("constructorIds")),
                "points": [],
            }
            for row in main_data.get("standings", [])
        ]

        for r in range(1, max_round + 1):
            round_data = load_json_file(
                f'data_cache/ergast/{self.year}/driver',
                f'{self.year}_R{r}_driver_standings.json'
            ) or []
            points = {row.get("driverId"): float(row.get("points", 0)) for row in round_data}

            for driver in drivers:
                # None (et pas 0) tant que le pilote n'est pas encore apparu
                driver["points"].append(points.get(driver["driverId"]))

        return {"rounds": self._get_rounds(max_round), "drivers": drivers}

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
