from drivers.models.driver_standing import DriverStanding
from drivers.services.driver_service import format_driver
from cache_reader import load_json_file


class DriverStandingService:
    def __init__(self, year: int):
        self.year = year


    def get_driver_standings(self) -> list[DriverStanding]:
        main_filename = f"{self.year}_driver_standings.json"
        main_data = load_json_file(f'data_cache/ergast/{self.year}/driver', main_filename)

        if not main_data or "standings" not in main_data:
            return []

        current_round = int(main_data.get("round", 0))
        current_standings = main_data.get("standings", [])

        prev_positions = {}
        if current_round > 1:
            prev_round = current_round - 1
            prev_filename = f"{self.year}_R{prev_round}_driver_standings.json"

            prev_data = load_json_file(f'data_cache/ergast/{self.year}/driver', prev_filename)

            if prev_data:
                for row in prev_data:
                    d_id = row.get('driverId')
                    pos_val = row.get('position', 0)
                    pos = int(float(pos_val)) if pos_val else 0

                    if d_id:
                        prev_positions[d_id] = pos

        results = []
        if not current_standings:
            return []

        leader_points = 0.0
        if current_standings:
            leader_points = float(current_standings[0].get('points', 0))

        for row in current_standings:
            current_points = float(row.get('points', 0))
            driver_id = row.get('driverId')
            current_pos = int(float(row.get('position', 0)))

            if driver_id in prev_positions:
                evolution = prev_positions[driver_id] - current_pos
            else:
                evolution = 0

            driver = format_driver(row)
            standing = DriverStanding(
                driver=driver,
                points=current_points,
                points_diff=round(leader_points - current_points, 1),
                position=current_pos,
                team=driver.team,
                team_id=driver.team_id or "Inconnu",
                evolution=evolution
            )

            results.append(standing)

        return results