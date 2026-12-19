"""MAT Negotiation Laboratory, modular package (Sprint 1, DEV-02).

Re-exports every public name of the baseline module, so code written against
negotiation_gate can use `from matlab import ...` unchanged.
"""
from matlab.core import *  # noqa: F401,F403
from matlab.record import *  # noqa: F401,F403
from matlab.policy import *  # noqa: F401,F403
from matlab.eligibility import *  # noqa: F401,F403
from matlab.sim.models import *  # noqa: F401,F403
from matlab.history import *  # noqa: F401,F403
from matlab.gate import *  # noqa: F401,F403
from matlab.channel import *  # noqa: F401,F403
from matlab.sim.exchange import *  # noqa: F401,F403
from matlab.sim.fixtures import *  # noqa: F401,F403
