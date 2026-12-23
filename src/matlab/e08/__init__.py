"""E08: real models behind the gate.

New code only. Nothing in this package edits the lab's existing controls
(spec ground rule 6). The model chooses one move; the rule checker blocks
moves on closed terms; the planner turns an allowed move into the lab's
block-trade proposal using the lab's own varied step rule; the unchanged
gate and channel decide what is sent. Every turn is recorded byte for byte,
and replay never calls a model.
"""
from matlab.e08.moves import MOVES, validate, check_move, Verdict  # noqa: F401
from matlab.e08.planner import Planner  # noqa: F401
from matlab.e08.recorder import Recorder, replay  # noqa: F401
from matlab.e08.models import StandInModel  # noqa: F401
from matlab.e08.runner import run_turn, model_request  # noqa: F401
