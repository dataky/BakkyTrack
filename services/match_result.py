"""Resolve results from the official local Rocket League StatsAPI.

Reference: https://www.rocketleague.com/developer/stats-api
MatchDestroyed only reports leaving. Scores never prove a result, notably
when a team forfeits while leading. Retain a small context per MatchGuid so
an authoritative MatchEnded can still arrive after leaving or a new match.
"""
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass, field
import time


def team_number(value):
    """Accept only the two documented integer team indices (not bools)."""
    return value if type(value) is int and value in (0, 1) else None


@dataclass
class _MatchContext:
    guid: str
    started: bool = False
    my_team: object = None
    my_name: str = ""
    my_primary_id: str = ""
    winner: object = None
    result_source: str = ""
    players: list = field(default_factory=list)
    game: dict = field(default_factory=dict)
    emitted: bool = False


class MatchResultTracker:
    """Match evidence independent of Qt, scores and the UI event queue."""
    MAX_CONTEXTS = 32

    def __init__(self):
        self._contexts = OrderedDict()
        self.active_guid = ""
        self._viewing_replay = False
        # Kept for the application session, including after context eviction.
        self._completed_guids = set()

    def _context(self, guid):
        context = self._contexts.get(guid)
        if context is None:
            context = _MatchContext(guid)
            self._contexts[guid] = context
            if len(self._contexts) > self.MAX_CONTEXTS:
                self._contexts.popitem(last=False)
        return context

    @staticmethod
    def _activity_in_snapshot(game, players):
        """Recover a connection made mid-match without accepting a lobby end.

        RoundStarted is the primary evidence. When that event was missed,
        a progressed standard match clock, overtime or gameplay statistics
        can establish activity. A countdown alone does not start a match.
        The API exposes no explicit cancellation flag.
        """
        if game.get("bReplay") is True:
            return False
        seconds = game.get("TimeSeconds")
        if (game.get("bOvertime") is True or
                (type(seconds) in (int, float) and 0 < seconds < 300)):
            return True
        if any(type(t.get("Score")) is int and t["Score"] > 0
               for t in game.get("Teams", []) if isinstance(t, dict)):
            return True
        return any(type(p.get(stat)) is int and p[stat] > 0
                   for p in players if isinstance(p, dict)
                   for stat in ("Goals", "Shots", "Saves", "Touches", "Demos"))

    @staticmethod
    def _snapshot_winner(game):
        if game.get("bHasWinner") is not True or game.get("bReplay") is True:
            return None
        name = game.get("Winner")
        if not isinstance(name, str) or not name.strip():
            return None
        matching_teams = [team_number(t.get("TeamNum"))
                          for t in game.get("Teams", [])
                          if isinstance(t, dict) and t.get("Name") == name]
        if len(matching_teams) == 1:
            return matching_teams[0]
        return None

    def observe(self, event, data, my_team=None, my_name="", my_primary_id=""):
        """Return one detached report per confirmed online/LAN match."""
        guid = data.get("MatchGuid", "")
        if not isinstance(guid, str) or not guid:
            if event in ("MatchCreated", "ReplayCreated"):
                self.active_guid = ""
                self._viewing_replay = event == "ReplayCreated"
            return None

        if event == "ReplayCreated":
            self._viewing_replay = True
            return None
        if event == "MatchCreated":
            self.active_guid = guid
            self._viewing_replay = False
        elif event in ("UpdateState", "MatchInitialized", "RoundStarted"):
            self.active_guid = guid

        if self._viewing_replay:
            return None

        context = self._context(guid)
        if guid == self.active_guid and team_number(my_team) is not None:
            context.my_team = my_team
            context.my_name = my_name or context.my_name
            context.my_primary_id = my_primary_id or context.my_primary_id

        if event == "UpdateState":
            game = data.get("Game", {})
            players = data.get("Players", [])
            if not isinstance(game, dict) or not isinstance(players, list):
                return None
            context.game = game
            context.players = players
            if context.my_primary_id:
                local = next((p for p in players if isinstance(p, dict) and
                              p.get("PrimaryId") == context.my_primary_id), None)
                if local is not None:
                    context.my_name = local.get("Name", context.my_name)
            context.started |= self._activity_in_snapshot(game, players)
            winner = self._snapshot_winner(game)
            # MatchEnded's team index is authoritative if both were received.
            if winner is not None and context.result_source != "MatchEnded":
                context.winner = winner
                context.result_source = "UpdateState.bHasWinner"
        elif event == "RoundStarted":
            context.started = True
        elif event == "MatchEnded":
            # An unmatched end from a replay/old match must not borrow the
            # current player's team or scoreboard from another MatchGuid.
            winner = team_number(data.get("WinnerTeamNum"))
            if winner is not None:
                context.winner = winner
                context.result_source = "MatchEnded"
        elif event == "MatchDestroyed":
            # Departure without confirmed winner: the score at the time of departure decides.
            # If the game reported a winner without naming him, we don't guess.
            if context.winner is None and not context.game.get("bHasWinner"):
                winner = self._score_winner(context)
                if winner is not None:
                    context.winner = winner
                    context.result_source = "score au départ"

        return self._complete(context)

    @staticmethod
    def _score_winner(context):
        scores = {team_number(t.get("TeamNum")): t.get("Score")
                  for t in context.game.get("Teams", [])
                  if isinstance(t, dict) and team_number(t.get("TeamNum")) is not None}
        mine, theirs = scores.get(context.my_team), scores.get(1 - context.my_team)
        if type(mine) is not int or type(theirs) is not int or mine == theirs:
            return None
        return context.my_team if mine > theirs else 1 - context.my_team

    def _complete(self, context):
        if (context.emitted or context.guid in self._completed_guids or
                not context.started or context.winner is None or
                team_number(context.my_team) is None):
            return None
        my_team = context.my_team
        scores = {t.get("TeamNum"): t.get("Score")
                  for t in context.game.get("Teams", [])
                  if isinstance(t, dict) and team_number(t.get("TeamNum")) is not None}
        report = {
            "result": "win" if context.winner == my_team else "loss",
            "my_team": my_team,
            "my_name": context.my_name,
            "my_primary_id": context.my_primary_id,
            "my_score": scores.get(my_team),
            "opp_score": scores.get(1 - my_team),
            "players": deepcopy(context.players),
            "match_guid": context.guid,
            "playlist_id": context.game.get("PlaylistId"),
            "ended_at": time.time(),
            "result_source": context.result_source,
        }
        context.emitted = True
        self._completed_guids.add(context.guid)
        return report
