from drivers.models.driver import Driver
from cache_reader import load_json_file, cached_list


def format_driver(row: dict) -> Driver:
    """Pilote d'une ligne Ergast (statique ou classement), avec sa dernière écurie de la saison."""
    def clean_val(val):
        return None if val == "nan" or val is None else val

    driver_number = clean_val(row.get("driverNumber"))
    driver_code = clean_val(row.get("code")) or clean_val(row.get("driverCode"))

    return Driver(
        driverId=str(row.get("driverId")),
        driverNumber=int(float(driver_number)) if driver_number else None,
        code=str(driver_code) if driver_code else None,
        fullName=f"{row.get('givenName')} {row.get('familyName')}",
        familyName=row.get('familyName'),
        givenName=row.get('givenName'),
        nationality=str(row.get("driverNationality")),
        birthday=str(row.get("dateOfBirth")),
        team=(cached_list(row.get("constructorNames")) or ["Inconnu"])[-1],
        team_id=(cached_list(row.get("constructorIds")) or [None])[-1]
    )


class DriverService:
    def __init__(self, year: int):
        self.year = year

    def list_drivers(self) -> list[Driver]:
        filename = f"{self.year}_drivers.json"
        data = load_json_file(f'data_cache/static/{self.year}', filename)

        if not data:
            return []

        drivers = []
        for row in data:
            driver = format_driver(row)
            drivers.append(driver)

        team_standings = load_json_file(f'data_cache/ergast/{self.year}/team', f"{self.year}_constructor_standings.json")

        team_rank_map = {}
        if team_standings:
            t_list = team_standings.get("standings", []) if isinstance(team_standings, dict) else team_standings

            for rank, team in enumerate(t_list, start=1):
                c_id = team.get('constructorId')
                if c_id:
                    team_rank_map[c_id] = rank

        def sort_key(d):
            team_rank = team_rank_map.get(d.team_id, 999)
            driver_num = d.driverNumber if d.driverNumber is not None else 999
            return (team_rank, driver_num)

        drivers.sort(key=sort_key)

        return drivers

    def get_driver(self, id_driver: str) -> Driver | dict:
        drivers_list = self.list_drivers()
        if not drivers_list:
            return {"error": f"Aucun classement disponible pour {self.year}"}
        found_driver = next((d for d in drivers_list if d.driverId == id_driver), None)
        if found_driver:
            return found_driver
        return {"error": f"Pilote '{id_driver}' non trouve pour {self.year}"}