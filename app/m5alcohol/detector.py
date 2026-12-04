"""値の正規化と酒気帯び判定（notes/仕様.md「6.3」「6.4」）。GUI 非依存。"""

from __future__ import annotations

DRUNK_ON = "drunk_on"
DRUNK_OFF = "drunk_off"


def normalize(mv: float, mv_min: float, mv_max: float, invert: bool) -> float:
    """センサー電圧 [mV] を 0.0–1.0 に正規化する。

    MQ303A は酒気で電圧が下がるため、既定は invert=True（mv_max で 0.0、mv_min で 1.0）。
    """
    span = mv_max - mv_min
    if span <= 0:
        return 0.0
    ratio = (mv_max - mv) / span if invert else (mv - mv_min) / span
    return min(1.0, max(0.0, ratio))


class DrunkDetector:
    """閾値 + ヒステリシス + 継続時間で判定する。

    - 正常 → 酒気帯び: value >= threshold が hold_seconds 以上続いた
    - 酒気帯び → 正常: value < threshold - hysteresis が hold_seconds 以上続いた
    - active=False（予熱中・未接続）の間は判定せず正常扱い
    """

    def __init__(self, threshold: float = 0.5, hysteresis: float = 0.05, hold_seconds: float = 0.5):
        self.threshold = threshold
        self.hysteresis = hysteresis
        self.hold_seconds = hold_seconds
        self.drunk = False
        self._since: float | None = None

    @property
    def release_threshold(self) -> float:
        return self.threshold - self.hysteresis

    def reset(self) -> str | None:
        """判定を正常に戻す。酒気帯びだった場合は DRUNK_OFF を返す。"""
        self._since = None
        if self.drunk:
            self.drunk = False
            return DRUNK_OFF
        return None

    def update(self, value: float, t: float, active: bool = True) -> str | None:
        """値を 1 件与える。判定が切り替わったら DRUNK_ON / DRUNK_OFF を返す。

        t は単調増加する秒（time.monotonic() など）。
        """
        if not active:
            return self.reset()

        crossing = value < self.release_threshold if self.drunk else value >= self.threshold
        if not crossing:
            self._since = None
            return None

        if self._since is None:
            self._since = t
        if t - self._since < self.hold_seconds:
            return None

        self._since = None
        self.drunk = not self.drunk
        return DRUNK_ON if self.drunk else DRUNK_OFF
