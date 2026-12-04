import pytest

from m5alcohol.detector import DRUNK_OFF, DRUNK_ON, DrunkDetector, normalize


class TestNormalize:
    def test_inverted_default(self):
        # 酒気で電圧が下がる: mv_max → 0.0, mv_min → 1.0
        assert normalize(850, 300, 850, invert=True) == 0.0
        assert normalize(300, 300, 850, invert=True) == 1.0
        assert normalize(575, 300, 850, invert=True) == pytest.approx(0.5)

    def test_not_inverted(self):
        assert normalize(300, 300, 850, invert=False) == 0.0
        assert normalize(850, 300, 850, invert=False) == 1.0

    def test_clipped(self):
        assert normalize(2000, 300, 850, invert=True) == 0.0
        assert normalize(0, 300, 850, invert=True) == 1.0

    def test_invalid_range(self):
        assert normalize(500, 850, 300, invert=True) == 0.0
        assert normalize(500, 500, 500, invert=True) == 0.0


def feed(detector, values, dt=0.1, start=0.0, active=True):
    events = []
    t = start
    for v in values:
        e = detector.update(v, t, active)
        if e:
            events.append((round(t, 3), e))
        t += dt
    return events, t


class TestDrunkDetector:
    def test_turns_on_after_hold_time(self):
        d = DrunkDetector(threshold=0.5, hysteresis=0.05, hold_seconds=0.5)
        events, _ = feed(d, [0.6] * 10)
        assert events == [(0.5, DRUNK_ON)]
        assert d.drunk

    def test_short_spike_is_ignored(self):
        d = DrunkDetector(threshold=0.5, hold_seconds=0.5)
        events, _ = feed(d, [0.6] * 4 + [0.4] + [0.6] * 4)
        assert events == []
        assert not d.drunk

    def test_hysteresis_keeps_drunk_state(self):
        d = DrunkDetector(threshold=0.5, hysteresis=0.05, hold_seconds=0.5)
        _, t = feed(d, [0.6] * 6)
        assert d.drunk
        # 閾値は下回ったが解除閾値 (0.45) は下回っていない
        events, t = feed(d, [0.47] * 20, start=t)
        assert events == []
        assert d.drunk
        events, _ = feed(d, [0.4] * 10, start=t)
        assert [e for _, e in events] == [DRUNK_OFF]
        assert not d.drunk

    def test_inactive_resets(self):
        d = DrunkDetector(threshold=0.5, hold_seconds=0.0)
        assert d.update(0.9, 0.0) == DRUNK_ON
        assert d.update(0.9, 0.1, active=False) == DRUNK_OFF
        assert d.update(0.9, 0.2, active=False) is None
        assert not d.drunk

    def test_inactive_clears_pending_timer(self):
        d = DrunkDetector(threshold=0.5, hold_seconds=0.5)
        feed(d, [0.6] * 4)  # 0.0–0.3 秒
        d.update(0.6, 0.4, active=False)
        events, _ = feed(d, [0.6] * 3, start=0.5)  # 計測し直しなので 0.5 秒経たない
        assert events == []

    def test_threshold_can_change(self):
        d = DrunkDetector(threshold=0.9, hold_seconds=0.0)
        assert d.update(0.6, 0.0) is None
        d.threshold = 0.5
        assert d.update(0.6, 0.1) == DRUNK_ON
