"""Speed settings: real time -> game years.

Presets are expressed as game-years per real minute so that the
headline setting "10 real minutes = 10 game years" is exact.
"""
from dataclasses import dataclass

PRESETS = {
    "pause": 0.0,
    # 10分区切り（従来プリセット、互換のため残す）
    "slow": 0.1,        # 10 min = 1 year
    "normal": 1.0,      # 10 min = 10 years
    "fast": 6.0,        # 10 min = 60 years
    # 5分区切り
    "slow5": 0.2,       # 5 min = 1 year
    "normal5": 2.0,     # 5 min = 10 years
    "fast5": 6.0,       # 5 min = 30 years
    # 1分区切り
    "slow1": 1.0,       # 1 min = 1 year
    "normal1": 5.0,     # 1 min = 5 years
    "fast1": 10.0,      # 1 min = 10 years
    "turbo": 60.0,      # 1 min = 60 years
}

PRESET_LABELS = {
    "pause": "停止",
    "slow": "ゆっくり（10分=1年）",
    "normal": "通常（10分=10年）",
    "fast": "速い（10分=60年）",
    "slow5": "5分=1年",
    "normal5": "5分=10年",
    "fast5": "5分=30年",
    "slow1": "1分=1年",
    "normal1": "1分=5年",
    "fast1": "1分=10年",
    "turbo": "爆速（1分=60年）",
}

@dataclass
class IdleClock:
    years_per_minute: float = PRESETS["normal"]
    offline_progress: bool = False
    offline_cap_years: int = 50

    @classmethod
    def from_preset(cls, name, offline_progress=False, offline_cap_years=50):
        if name not in PRESETS:
            raise ValueError(f"unknown speed preset: {name}")
        return cls(PRESETS[name], offline_progress, offline_cap_years)

    def due_years(self, elapsed_seconds: float) -> float:
        if elapsed_seconds <= 0 or self.years_per_minute <= 0:
            return 0.0
        return elapsed_seconds / 60.0 * self.years_per_minute

    def offline_years(self, elapsed_seconds: float) -> int:
        """Whole years to catch up after being closed (0 if disabled)."""
        if not self.offline_progress:
            return 0
        return min(int(self.due_years(elapsed_seconds)), self.offline_cap_years)
