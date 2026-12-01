"""Daily optimisation job, run inside the web process.

Once per day (after ``hour`` in Europe/Amsterdam time) it runs the daily
optimisation for every live campaign that is connected to a real ad platform.
Simulator campaigns are left alone: there you advance days with the buttons.
The last run date is stored in the database, so a restart never runs a day twice.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from .service import ArrowService

log = logging.getLogger("arrow.scheduler")
TZ = ZoneInfo("Europe/Amsterdam")


class DailyScheduler:
    def __init__(self, svc: ArrowService, hour: int = 7, interval_s: int = 300):
        self.svc = svc
        self.hour = hour
        self.interval_s = interval_s
        self._stop = threading.Event()

    def due(self, now: datetime) -> bool:
        today = now.date().isoformat()
        return now.hour >= self.hour and self.svc.store.get_meta("last_daily_run") != today

    def tick(self, now: datetime | None = None) -> list[str]:
        now = now or datetime.now(TZ)
        if not self.due(now):
            return []
        ran = []
        for c in self.svc.store.all():
            if c.status == "live" and c.platform != "simulator":
                try:
                    self.svc.run_day(c.id)
                    ran.append(c.id)
                except Exception:  # keep other campaigns running
                    log.exception("daily run failed for %s", c.id)
        self.svc.store.set_meta("last_daily_run", now.date().isoformat())
        log.info("daily run done for %d campaign(s)", len(ran))
        return ran

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                self.tick()
            except Exception:
                log.exception("scheduler tick failed")

    def start(self) -> None:
        threading.Thread(target=self._loop, name="arrow-daily", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
