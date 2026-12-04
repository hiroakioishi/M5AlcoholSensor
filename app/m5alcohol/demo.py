"""デバイス無しで動作確認するためのダミー値生成。

実機の呼気テスト（約 840mV → 約 655mV に下がり 15–20 秒で戻る）を真似た波形を作る。
"""

from __future__ import annotations

import math
import random

from .protocol import Sample

WARMUP_S = 5.0
BASELINE_MV = 840.0


class DemoGenerator:
    def __init__(self, seed: int | None = None, breath_interval_s: float = 12.0, drunk_every: int = 3):
        self._rng = random.Random(seed)
        self.breath_interval_s = breath_interval_s
        self.drunk_every = drunk_every

    def sample_at(self, t: float) -> Sample:
        """起動から t 秒後のサンプル。"""
        mv = BASELINE_MV + 8 * math.sin(t / 7.0) + self._rng.gauss(0, 3)

        current = int(t // self.breath_interval_s)
        for n in (current - 1, current):  # 前の周期の戻りきっていない分も足す
            dt = t - n * self.breath_interval_s - 2.0  # 各周期の 2 秒後に吹きかけ
            if n < 1 or dt < 0:
                continue
            # 3 回に 1 回は強い反応（酒気帯び相当）、他は呼気だけの反応
            depth = 520.0 if n % self.drunk_every == 0 else 185.0
            attack = min(1.0, dt / 0.8)
            decay = math.exp(-max(0.0, dt - 1.5) / 4.0)
            mv -= depth * attack * decay

        mv = max(0.0, mv)
        raw = int(min(4095, mv * (2 / 3) / 3300 * 4095))
        status = "ready" if t >= WARMUP_S else "warmup"
        return Sample(int(t * 1000), raw, int(round(mv)), status)
