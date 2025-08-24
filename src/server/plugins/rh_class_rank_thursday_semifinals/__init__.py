''' Class ranking method: Cumulative points from all heats '''

import logging
import RHUtils
from eventmanager import Evt
from RHRace import StartBehavior
from Results import RaceClassRankMethod
from RHUI import UIField, UIFieldType, UIFieldSelectOption

logger = logging.getLogger(__name__)

def rank_thursdayrace(rhapi, race_class, args):

    # Extract qualifier class name from arguments
    if "qualifier_class" not in args:
        logger.warning("qualifier class is not specified")
        return False, {}

    # Find class by name by case insensitive name search
    qualifier_class = None
    for rh_class in rhapi.db.raceclasses:
        logger.info(f"Considering {rh_class.name} for qualifier class")
        if args["qualifier_class"].lower() in rh_class.name.lower():
            qualifier_class = rh_class
    if qualifier_class is None:
        logger.warning("qualifier class was not found")
        return False, {}

    # Build pilot->qualifying ranking pos map
    qualifier_ranking = rhapi.db.raceclass_results(qualifier_class)
    pilot_qualifying_positions = {}
    for entry in qualifier_ranking["by_consecutives"]:
        consecutives_base = entry["consecutives_base"]
        consecutives_time = entry["consecutives"]
        qualifying_time_str = f"{consecutives_base}/{consecutives_time}"
        pilot_qualifying_positions[entry["pilot_id"]] = {
                "position": entry["position"],
                "qualifying_time": qualifying_time_str,
            }

    # It is possible, that pilot will join after race qualifying,
    # hence he/she will have no qualifying ranking.
    # Fill them in in the last positions in arbitrary order
    heats = rhapi.db.heats_by_class(race_class.id)
    for heat in heats:
        races = rhapi.db.races_by_heat(heat.id)
        for race in races:
            race_result = rhapi.db.race_results(race)
            if race_result:
                for pilotresult in race_result[race_result['meta']['primary_leaderboard']]:
                    pilot_id = pilotresult['pilot_id']
                    if pilot_id not in pilot_qualifying_positions:
                        pilot_qualifying_positions[pilot_id] = {
                                    "position": len(pilot_qualifying_positions) + 1,
                                    "qualifying_time": "N/A",
                                }

                    if pilot_qualifying_positions[pilot_id]["position"] is None:
                        pilot_qualifying_positions[pilot_id]["position"] = len(pilot_qualifying_positions) + 1

    pilotresults = {}
    pilot_pos_in_heat = {}
    for heat in heats:
        races = rhapi.db.races_by_heat(heat.id)

        pilot_points_in_heat = {}
        for race in races:
            race_result = rhapi.db.race_results(race)

            if race_result:
                for pilotresult in race_result[race_result['meta']['primary_leaderboard']]:
                    pilot_id = pilotresult['pilot_id']
                    if pilot_id not in pilotresults:
                        pilotresults[pilot_id] = []
                    pilotresults[pilot_id].append(pilotresult)

                    if pilot_id not in pilot_points_in_heat:
                        pilot_points_in_heat[pilot_id] = 0
                    if 'points' in pilotresult:
                        pilot_points_in_heat[pilot_id] += pilotresult['points']
            else:
                logger.warning("Failed building ranking, race result not available")
                return False, {}

        # sort pilot_points_in_heat by points and qualifying rank
        pilot_points_in_heat = {
                k: v for k, v in sorted(
                    pilot_points_in_heat.items(),
                    key=lambda item: (item[1], -pilot_qualifying_positions[item[0]]["position"]),
                    reverse=True)
            }
        for pos, pilot_id in enumerate(pilot_points_in_heat.keys(), start=1):
            pilot_pos_in_heat[pilot_id] = pos

    leaderboard = []
    for pilotresultlist in pilotresults:
        pilot_result = pilotresults[pilotresultlist]
        pilot_id = pilot_result[0]['pilot_id']

        new_pilot_result = {}
        new_pilot_result['pilot_id'] = pilot_id
        new_pilot_result['callsign'] = pilot_result[0]['callsign']
        new_pilot_result['team_name'] = pilot_result[0]['team_name']
        new_pilot_result['rank_in_heat'] = pilot_pos_in_heat[pilot_id]
        new_pilot_result['qualifying_time'] = None
        new_pilot_result['points'] = 0
        new_pilot_result['qualifying_time'] = pilot_qualifying_positions[pilot_id]["qualifying_time"]
        new_pilot_result['qualifying_rank'] = pilot_qualifying_positions[pilot_id]["position"]

        for race in pilot_result:
            if 'points' in race:
                new_pilot_result['points'] += race['points']

        leaderboard.append(new_pilot_result)

    # Sort by points
    leaderboard = sorted(leaderboard, key = lambda x: (
        x['rank_in_heat'],
        x['qualifying_rank']
    ))

    # determine ranking
    last_rank = None
    last_rank_points = 0
    for i, row in enumerate(leaderboard, start=1):
        pos = i
        if last_rank_points == row['points']:
            pos = last_rank
        last_rank = pos
        last_rank_points = row['points']

        row['position'] = pos

    meta = {
        'rank_fields': [{
            'name': 'points',
            'label': "Points"
        },
        {
            'name': 'rank_in_heat',
            'label': "Position"
        },
        {
            'name': 'qualifying_time',
            'label': "Qualifying Time"
        }]
    }

    return leaderboard, meta

def register_handlers(args):
    args['register_fn'](
        RaceClassRankMethod(
            "Thursday SemiFinals Ranking",
            rank_thursdayrace,
            {
                'qualifier_class': "Qualifiers"
            },
            [
                UIField('qualifier_class', "Qualifier class name", UIFieldType.TEXT, value="Qualifiers"),
            ]
        )
    )

def initialize(rhapi):
    rhapi.events.on(Evt.CLASS_RANK_INITIALIZE, register_handlers)

