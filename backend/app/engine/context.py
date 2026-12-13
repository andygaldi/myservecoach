from dataclasses import dataclass
from typing import Literal

from app.models import ServeView, Swing

Handedness = Literal["right"]


@dataclass(frozen=True)
class ServeContext:
    """Per-session facts the engine used to read from module globals: where the camera stands and
    which hand serves. Handedness admits only "right" because no left-handed footage exists to
    validate a second value against (P6d ruled an untested second value speculative scope); the
    field exists so a left-handed server is one new Literal value and its mapping, not a new
    plumbing pass.
    """

    view: ServeView = "open_side"
    handedness: Handedness = "right"
    swing: Swing = "court"
    # A pro whose profile grades the session's checkpoints (P7i). None is Standard: today's rules
    # alone. Validated against the loaded profiles by app.engine.pros.validate_pro.
    pro: str | None = None
    # A shadow swing made with a racket in hand. Only a movement goal reads it: racket drop is not
    # found on a swing without one (Linear MYS-88), so trophy pose to contact is offered with it.
    racket: bool = False

    @property
    def shadow(self) -> bool:
        return self.swing == "shadow"

    @property
    def hitting(self) -> str:
        return "right"

    @property
    def toss(self) -> str:
        return "left"


DEFAULT_CONTEXT = ServeContext()
