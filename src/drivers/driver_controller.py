from http import HTTPStatus
from flask import Blueprint, jsonify
from drivers.services.driver_service import DriverService
from drivers.services.driver_standing_service import DriverStandingService
from drivers.services.driver_stat_service import DriverStatService
from drivers.services.championship_evolution_service import ChampionshipEvolutionService

driver_bp = Blueprint('drivers', __name__, url_prefix='/drivers')


@driver_bp.get("/<int:year>")
def list_drivers(year):
    service = DriverService(year)
    drivers = service.list_drivers()

    drivers_dict = [d.to_dict() for d in drivers]
    return jsonify(drivers_dict), HTTPStatus.OK


@driver_bp.get("/<int:year>/standings")
def get_standings(year):
    service = DriverStandingService(year)
    standings = service.get_driver_standings()

    standings_dict = [s.to_dict() for s in standings]
    return jsonify(standings_dict), HTTPStatus.OK


@driver_bp.get("/<int:year>/<id_driver>/detail")
def detail_driver_stats(year, id_driver):
    service = DriverStatService(year)
    stats = service.get_driver_stats_summary(id_driver)

    if isinstance(stats, dict) and "error" in stats:
        return jsonify(stats), HTTPStatus.NOT_FOUND

    return jsonify(stats.to_dict()), HTTPStatus.OK


@driver_bp.get("/<int:year>/<id_driver>/season-results")
def get_driver_season_results(year, id_driver):
    service = DriverStatService(year)
    stats = service.get_driver_race_summary(id_driver)

    return jsonify(stats), HTTPStatus.OK

@driver_bp.get("/<int:year>/championship-evolution")
def get_championship_evolution(year):
    service = ChampionshipEvolutionService(year)
    data = service.get_driver_evolution()

    return jsonify(data), HTTPStatus.OK