"""Small synthetic fixtures for source failure modes, never production results."""

import unittest
from operations.finals import final, player_ok

GAME = dict(
    game_id="2026_16_AA_BB",
    season="2026",
    week="16",
    game_type="REG",
    away_team="AA",
    home_team="BB",
    gameday="2026-12-24",
    gametime="20:15",
    home_score="0",
    away_score="3",
)
START = "2026-12-25T01:15:00+00:00"
END = dict(
    last=dict(
        GAME,
        play_type_nfl="END_GAME",
        desc="END GAME",
        season_type="REG",
        total_home_score="0",
        total_away_score="3",
    ),
    ends=1,
    participation={"id": ["1", "passer_player_id"]},
)


class GameProof(unittest.TestCase):
    def test_require_matching_final_and_calendar(self):
        self.assertTrue(final(GAME, START, END))
        for change in (
            dict(home_score=""),
            dict(home_score="NA"),
            dict(away_score="2"),
            dict(week="15"),
            dict(gametime="19:45"),
        ):
            self.assertFalse(final(dict(GAME, **change), START, END))
        for change in (
            dict(play_type_nfl="END_QUARTER"),
            dict(total_home_score="1"),
            dict(home_team="AA"),
        ):
            self.assertFalse(
                final(GAME, START, dict(END, last=dict(END["last"], **change)))
            )
        for bad in ({}, dict(END, ends=2), None):
            self.assertFalse(final(GAME, START, bad))

    def test_trace_required(self):
        r = dict(GAME, team="AA", player_id="id", season_type="REG")
        self.assertTrue(player_ok(r, GAME["game_id"], END))
        for key in ("game_id", "season", "week", "team", "player_id", "season_type"):
            self.assertFalse(player_ok(dict(r, **{key: "?"}), GAME["game_id"], END))
