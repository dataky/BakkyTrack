"""Regression scenarios for automatic results without Rocket League/GUI."""
from copy import deepcopy
import json
import unittest

from services.match import MatchService
from services.match_result import MatchResultTracker


def snapshot(guid="match-a", scores=(0, 0), seconds=180, winner=None,
             replay=False, team_names=("Blue", "Orange"), players=None):
    return {
        "MatchGuid": guid,
        "Game": {
            "Teams": [{"TeamNum": i, "Score": scores[i], "Name": team_names[i]}
                      for i in (0, 1)],
            "TimeSeconds": seconds, "PlaylistId": 11,
            "bReplay": replay, "bHasWinner": winner is not None,
            "Winner": team_names[winner] if winner is not None else "",
        },
        "Players": players if players is not None else [
            {"Name": "Me", "PrimaryId": "Epic|local|0", "TeamNum": 0},
            {"Name": "Other", "PrimaryId": "Epic|other|0", "TeamNum": 1},
        ],
    }


class Recorder:
    def __init__(self):
        self.values = []

    def emit(self, *args):
        self.values.append(args)


class FakeSignals:
    def __init__(self, reports=True):
        for name in ("log_event", "status_changed", "players_updated",
                     "ball_speed_updated", "trigger_sound", "player_detected",
                     "player_detected_with_id", "game_phase_changed", "match_result"):
            setattr(self, name, Recorder())
        if reports:
            self.match_completed = Recorder()


class ResultTrackerTests(unittest.TestCase):
    def setUp(self):
        self.tracker = MatchResultTracker()

    def live(self, data=None, team=0):
        data = data or snapshot()
        self.tracker.observe("MatchCreated", {"MatchGuid": data["MatchGuid"]})
        self.tracker.observe("UpdateState", data, team, "Me", "Epic|local|0")

    def finish(self, winner, guid="match-a"):
        return self.tracker.observe("MatchEnded", {
            "MatchGuid": guid, "WinnerTeamNum": winner})

    def test_forfeit_while_leading_uses_winner(self):
        self.live(snapshot(scores=(4, 1)))
        self.assertEqual(self.finish(1)["result"], "loss")

    def test_opponent_forfeit_while_leading_is_win(self):
        self.live(snapshot(scores=(1, 5)))
        self.assertEqual(self.finish(0)["result"], "win")

    def test_zero_zero_forfeit_after_start_is_counted(self):
        self.live(snapshot(seconds=300))
        self.tracker.observe("RoundStarted", {"MatchGuid": "match-a"})
        self.assertEqual(self.finish(1)["result"], "loss")

    def test_pre_start_cancel_with_valid_winner_is_ignored(self):
        self.live(snapshot(seconds=300))
        self.tracker.observe("MatchInitialized", {"MatchGuid": "match-a"})
        self.tracker.observe("CountdownBegin", {"MatchGuid": "match-a"})
        self.assertIsNone(self.finish(0))
        self.assertIsNone(self.tracker.observe("MatchDestroyed", {"MatchGuid": "match-a"}))

    def test_cancelled_snapshot_with_winner_does_not_count(self):
        self.live(snapshot(seconds=300, winner=0))
        self.assertIsNone(self.finish(0))

    def test_empty_clock_on_cancelled_lobby_is_not_activity(self):
        self.live(snapshot(seconds=0, winner=0))
        self.assertIsNone(self.finish(0))

    def test_invalid_winner_does_not_become_a_loss(self):
        self.live()
        for value in (-1, 2, 255, "0", True, False, None):
            with self.subTest(winner=value):
                self.assertIsNone(self.finish(value))
        self.assertEqual(self.finish(0)["result"], "win")

    def test_departure_while_leading_counts_score_at_departure(self):
        self.live(snapshot(scores=(4, 0)))
        report = self.tracker.observe("MatchDestroyed", {"MatchGuid": "match-a"})
        self.assertEqual((report["result"], report["result_source"]), ("win", "score au départ"))
        self.assertIsNone(self.tracker.observe("MatchCreated", {"MatchGuid": "match-b"}))

    def test_departure_while_behind_counts_loss(self):
        self.live(snapshot(scores=(1, 3)))
        self.assertEqual(self.tracker.observe("MatchDestroyed", {"MatchGuid": "match-a"})["result"], "loss")

    def test_departure_tie_is_not_counted(self):
        self.live(snapshot(scores=(2, 2)))
        self.assertIsNone(self.tracker.observe("MatchDestroyed", {"MatchGuid": "match-a"}))

    def test_winner_snapshot_recovers_missing_match_ended(self):
        self.live()
        report = self.tracker.observe("UpdateState", snapshot(scores=(4, 1), winner=1), 0)
        self.assertEqual(report["result"], "loss")
        self.assertEqual(report["result_source"], "UpdateState.bHasWinner")
        self.assertIsNone(self.finish(1))

    def test_snapshot_uses_custom_team_names(self):
        self.live()
        report = self.tracker.observe("UpdateState", snapshot(
            team_names=("Club A", "Club B"), winner=1), 0)
        self.assertEqual(report["result"], "loss")

    def test_unknown_winner_name_is_not_guessed_from_score(self):
        data = snapshot(scores=(3, 0), winner=0)
        data["Game"]["Winner"] = "Unknown team"
        self.live(data)
        self.assertIsNone(self.tracker.observe("MatchDestroyed", {"MatchGuid": "match-a"}))

    def test_late_end_after_departure_keeps_departure_result_and_players(self):
        self.live(snapshot(scores=(5, 2)))
        report = self.tracker.observe("MatchDestroyed", {"MatchGuid": "match-a"})
        self.assertEqual((report["result"], report["my_team"], report["my_score"], report["opp_score"]),
                         ("win", 0, 5, 2))
        self.assertEqual(report["players"][0]["Name"], "Me")
        # The result already counted at the beginning is not counted at the late end.
        self.assertIsNone(self.finish(1))

    def test_late_old_end_cannot_borrow_new_team_or_score(self):
        self.live(snapshot(scores=(5, 2)))
        self.live(snapshot(guid="match-b", scores=(0, 1)), team=1)
        report = self.finish(1, "match-a")
        self.assertEqual((report["match_guid"], report["result"], report["my_score"]),
                         ("match-a", "loss", 5))
        self.assertEqual(self.finish(1, "match-b")["result"], "win")

    def test_duplicate_match_ended_rounds_and_reconnect_only_count_once(self):
        self.live()
        self.assertIsNotNone(self.finish(0))
        self.assertIsNone(self.finish(0))
        self.assertIsNone(self.tracker.observe("CountdownBegin", {"MatchGuid": "match-a"}))
        self.assertIsNone(self.tracker.observe("RoundStarted", {"MatchGuid": "match-a"}))
        self.live()
        self.assertIsNone(self.finish(0))

    def test_completed_guid_survives_context_eviction(self):
        self.live()
        self.finish(0)
        for i in range(self.tracker.MAX_CONTEXTS + 1):
            self.tracker.observe("MatchCreated", {"MatchGuid": f"other-{i}"})
        self.live()
        self.assertIsNone(self.finish(0))

    def test_report_is_detached_from_live_state(self):
        data = snapshot()
        self.live(data)
        report = self.finish(0)
        data["Players"][0]["Name"] = "changed"
        self.assertEqual(report["players"][0]["Name"], "Me")
        self.assertEqual(report["my_primary_id"], "Epic|local|0")
        self.assertEqual(report["playlist_id"], 11)
        self.assertIsInstance(report["ended_at"], float)

    def test_freeplay_and_saved_replays_are_ignored(self):
        self.live(snapshot(guid=""))
        self.assertIsNone(self.finish(0, ""))
        self.tracker.observe("ReplayCreated", {"MatchGuid": "recording"})
        self.assertIsNone(self.tracker.observe("UpdateState", snapshot(
            guid="recording", winner=0, replay=True), 0))
        self.assertIsNone(self.finish(0, "recording"))

    def test_overtime_connection_can_resolve_zero_zero_match(self):
        data = snapshot(seconds=400)
        data["Game"]["bOvertime"] = True
        self.live(data)
        self.assertEqual(self.finish(0)["result"], "win")

    def test_missing_team_remains_pending_until_account_is_identified(self):
        self.live(team=None)
        self.assertIsNone(self.finish(1))
        report = self.tracker.observe("UpdateState", snapshot(), 0)
        self.assertEqual(report["result"], "loss")


class MatchServiceTests(unittest.TestCase):
    def make_service(self, config=None, reports=True):
        signals = FakeSignals(reports)
        service = MatchService(config or {"username": "Me", "platform": "epic"}, signals)
        return service, signals

    @staticmethod
    def send(service, event, data):
        # Existing installations emit Data as an escaped JSON string.
        service._process_event({"Event": event, "Data": json.dumps(data)})

    def test_result_snapshot_survives_immediate_leave(self):
        service, signals = self.make_service()
        self.send(service, "MatchCreated", {"MatchGuid": "match-a"})
        self.send(service, "UpdateState", snapshot(scores=(4, 1)))
        self.send(service, "MatchEnded", {"MatchGuid": "match-a", "WinnerTeamNum": 1})
        self.send(service, "MatchDestroyed", {"MatchGuid": "match-a"})
        self.assertEqual(service.current_players, [])
        reports = signals.match_completed.values
        self.assertEqual(len(reports), 1)
        report = reports[0][0]
        self.assertEqual((report["result"], report["my_team"], report["my_score"]), ("loss", 0, 4))
        self.assertEqual(report["my_name"], "Me")
        self.assertEqual(len(report["players"]), 2)

    def test_service_retains_late_result_after_new_match(self):
        service, signals = self.make_service()
        self.send(service, "UpdateState", snapshot(scores=(4, 1)))
        self.send(service, "MatchDestroyed", {"MatchGuid": "match-a"})
        self.send(service, "MatchCreated", {"MatchGuid": "match-b"})
        self.send(service, "UpdateState", snapshot(guid="match-b", scores=(0, 0)))
        self.send(service, "MatchEnded", {"MatchGuid": "match-a", "WinnerTeamNum": 1})
        self.assertEqual(service.my_team, 0)
        self.assertEqual(signals.match_completed.values[0][0]["my_score"], 4)

    def test_legacy_signal_fallback_still_works(self):
        service, signals = self.make_service(reports=False)
        self.send(service, "UpdateState", snapshot(scores=(4, 1)))
        self.send(service, "MatchEnded", {"MatchGuid": "match-a", "WinnerTeamNum": 1})
        self.assertEqual(signals.match_result.values, [("__auto__loss",)])

    def test_steam_numeric_config_matches_primary_id(self):
        service, _ = self.make_service({"username": "76561190000000000", "platform": "steam"})
        players = snapshot()["Players"]
        players[0]["Name"] = "Different display name"
        players[0]["PrimaryId"] = "Steam|76561190000000000|0"
        self.send(service, "UpdateState", snapshot(players=players))
        self.assertEqual(service.my_team, 0)
        self.assertEqual(service.detected_player_name, "Different display name")

    def test_remembered_id_has_priority_and_target_is_not_local_identity(self):
        service, _ = self.make_service({"platform": "epic", "last_detected_primary_id": "Epic|other|0"})
        data = snapshot()
        data["Game"].update({"bHasTarget": True, "Target": {"Name": "Me", "TeamNum": 0}})
        self.send(service, "UpdateState", data)
        self.assertEqual(service.my_team, 1)

    def test_no_known_identity_does_not_choose_first_platform_or_target(self):
        service, signals = self.make_service({"platform": "epic"})
        data = snapshot()
        data["Game"].update({"bHasTarget": True, "Target": {"Name": "Me", "TeamNum": 0}})
        data["Players"][0].update({"Boost": 50, "Speed": 500})
        self.send(service, "UpdateState", data)
        self.send(service, "MatchEnded", {"MatchGuid": "match-a", "WinnerTeamNum": 0})
        self.assertIsNone(service.my_team)
        self.assertEqual(signals.match_completed.values, [])

    def test_duplicate_display_name_is_ambiguous_without_known_id(self):
        service, _ = self.make_service()
        players = deepcopy(snapshot()["Players"])
        players[1]["Name"] = "Me"
        self.send(service, "UpdateState", snapshot(players=players))
        self.assertIsNone(service.my_team)

    def test_second_match_has_separate_team_and_score(self):
        service, signals = self.make_service()
        self.send(service, "UpdateState", snapshot())
        self.send(service, "MatchEnded", {"MatchGuid": "match-a", "WinnerTeamNum": 0})
        players = deepcopy(snapshot()["Players"])
        players[0]["TeamNum"] = 1
        players[1]["TeamNum"] = 0
        self.send(service, "UpdateState", snapshot(guid="match-b", scores=(4, 1), players=players))
        self.send(service, "MatchEnded", {"MatchGuid": "match-b", "WinnerTeamNum": 0})
        report = signals.match_completed.values[-1][0]
        self.assertEqual((report["result"], report["my_team"], report["my_score"]), ("loss", 1, 1))


if __name__ == "__main__":
    unittest.main()
