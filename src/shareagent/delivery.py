from __future__ import annotations

from collections.abc import Callable

from shareagent.config import Config
from shareagent.queue import Item, PromptQueue

Clock = Callable[[], float]


# Writes accepted prompts to the agent. Idle means no output for idle_seconds,
# a heuristic: a thinking agent that prints nothing looks idle. A delivered
# prompt counts as activity so back-to-back idle prompts are spaced out.
class Delivery:
    def __init__(
        self,
        queue: PromptQueue,
        cfg: Config,
        clock: Clock,
        write: Callable[[str], None],
        on_sent: Callable[[Item], None],
    ) -> None:
        self._queue, self._cfg, self._clock = queue, cfg, clock
        self._write, self._on_sent = write, on_sent
        self._last_activity: float | None = None
        self.paused = False
        self.host_online = True

    def note_output(self) -> None:
        self._last_activity = self._clock()

    def _idle(self) -> bool:
        if self._last_activity is None:
            return True
        return self._clock() - self._last_activity >= self._cfg.idle_seconds

    def tick(self) -> None:
        while not self.paused and self.host_online:
            item = self._queue.next_deliverable(self._idle())
            if item is None:
                return
            self._write(item.text + "\r")
            self._queue.mark_sent(item.id)
            self.note_output()
            self._on_sent(item)
