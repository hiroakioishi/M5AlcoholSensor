"""M5NanoC6 とのシリアルプロトコル（notes/仕様.md「4. シリアルプロトコル」）。

デバイス → PC
    D,<millis>,<raw>,<mv>,<status>   データ行（status = warmup | ready）
    #...                             情報行（#HELLO / #OK / #ERR）
PC → デバイス
    PING / RATE <hz> / HEATER 1|0
"""

from __future__ import annotations

from dataclasses import dataclass

STATUSES = ("warmup", "ready")
MIN_RATE_HZ = 1
MAX_RATE_HZ = 100


@dataclass(frozen=True)
class Sample:
    """データ行 1 件。"""

    device_ms: int
    raw: int
    mv: int
    status: str

    @property
    def ready(self) -> bool:
        return self.status == "ready"


@dataclass(frozen=True)
class InfoMessage:
    """'#' で始まる情報行（先頭の '#' は除いたもの）。"""

    text: str

    @property
    def is_error(self) -> bool:
        return self.text.startswith("ERR")


def parse_line(line: str) -> Sample | InfoMessage | None:
    """1 行をパースする。解釈できない行は None（ブートログ混入などは無視する）。"""
    line = line.strip()
    if not line:
        return None
    if line.startswith("#"):
        return InfoMessage(line[1:].strip())
    if not line.startswith("D,"):
        return None

    parts = line.split(",")
    if len(parts) != 5:
        return None
    _, ms, raw, mv, status = parts
    status = status.strip()
    if status not in STATUSES:
        return None
    try:
        device_ms = int(ms)
        raw_value = int(raw)
        mv_value = int(mv)
    except ValueError:
        return None
    if device_ms < 0 or not 0 <= raw_value <= 4095 or mv_value < 0:
        return None
    return Sample(device_ms, raw_value, mv_value, status)


def command_ping() -> bytes:
    return b"PING\n"


def command_rate(hz: int) -> bytes:
    if not MIN_RATE_HZ <= hz <= MAX_RATE_HZ:
        raise ValueError(f"rate must be {MIN_RATE_HZ}-{MAX_RATE_HZ} Hz: {hz}")
    return f"RATE {hz}\n".encode()


def command_heater(on: bool) -> bytes:
    return b"HEATER 1\n" if on else b"HEATER 0\n"
