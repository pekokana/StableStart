"""Background runner: advances whole game years via a callback
(the existing SimulationEngine.run_one_year through the service layer).
"""
import threading, time
from .clock import IdleClock, PRESETS

class IdleRunner:
    def __init__(self, advance_year, clock=None, tick_seconds=1.0):
        self.advance_year = advance_year
        self.clock = clock or IdleClock()
        self.tick_seconds = tick_seconds
        self._carry = 0.0
        self._stop = threading.Event()
        self._thread = None
        self.years_advanced = 0
        self.last_tick_epoch = None
        self.started_epoch = None

    def set_speed(self, preset):
        if preset not in PRESETS:
            raise ValueError(preset)
        self.clock.years_per_minute = PRESETS[preset]

    @property
    def is_running(self):
        return bool(self._thread and self._thread.is_alive()
                    and not self._stop.is_set())

    def step(self, elapsed_seconds):
        """Advance due whole years; returns count. Pure/testable."""
        self.last_tick_epoch = time.time()
        self._carry += self.clock.due_years(elapsed_seconds)
        due = int(self._carry)
        self._carry -= due
        for _ in range(due):
            self.advance_year()
            self.years_advanced += 1
        return due

    def catch_up_offline(self, elapsed_seconds):
        due = self.clock.offline_years(elapsed_seconds)
        for _ in range(due):
            self.advance_year()
            self.years_advanced += 1
        return due

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.started_epoch = time.time()
        self.last_tick_epoch = self.started_epoch
        def loop():
            last = time.monotonic()
            while not self._stop.wait(self.tick_seconds):
                now = time.monotonic()
                self.step(now - last)
                last = now
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
