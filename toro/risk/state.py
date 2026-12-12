"""Persistent risk state (data/state.json): equity marks, kill switch, governor counters."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from toro.paths import DATA

STATE_FILE = DATA / "state.json"


@dataclass
class RiskState:
    peak_equity: float = 0.0
    day: str = ""
    day_start_equity: float = 0.0
    week: str = ""
    week_start_equity: float = 0.0
    kill: str | None = None              # daily | weekly | drawdown | api
    kill_day: str | None = None          # for "daily": cleared on a new UTC day
    trades_today: int = 0
    consecutive_losses: int = 0
    losses_cooldown_until: str | None = None
    last_stop: dict = field(default_factory=dict)      # symbol -> ISO time of last stop-out
    last_bar: dict = field(default_factory=dict)       # symbol -> last processed bar (idempotency)
    processed_deals: list = field(default_factory=list)
    api_errors: int = 0

    @classmethod
    def load(cls, path: Path | None = None) -> "RiskState":
        path = path or STATE_FILE
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def save(self, path: Path | None = None) -> None:
        path = path or STATE_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        self.processed_deals = self.processed_deals[-1000:]
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    def roll(self, now_utc: datetime, equity: float) -> None:
        day = now_utc.date().isoformat()
        week = "%d-W%02d" % now_utc.isocalendar()[:2]
        if day != self.day:
            self.day, self.day_start_equity, self.trades_today = day, equity, 0
            if self.kill == "daily":
                self.kill, self.kill_day = None, None
        if week != self.week:
            self.week, self.week_start_equity = week, equity
        self.peak_equity = max(self.peak_equity, equity)
