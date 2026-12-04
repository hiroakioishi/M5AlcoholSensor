"""計測データの CSV 記録（notes/仕様.md「6.5」）。"""

from __future__ import annotations

import csv
import time
from datetime import datetime
from pathlib import Path
from typing import TextIO

COLUMNS = ("timestamp_iso", "elapsed_s", "device_ms", "raw", "mv", "value", "threshold", "drunk", "status")


class CsvRecorder:
    def __init__(self) -> None:
        self._file: TextIO | None = None
        self._writer = None
        self._start = 0.0
        self.path: Path | None = None
        self.rows = 0

    @property
    def recording(self) -> bool:
        return self._file is not None

    def start(self, directory: Path | str, now: datetime | None = None) -> Path:
        self.stop()
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        now = now or datetime.now()
        path = directory / f"alcohol_{now:%Y%m%d_%H%M%S}.csv"
        # 同じ秒に開始した場合も上書きしない
        n = 1
        while path.exists():
            path = directory / f"alcohol_{now:%Y%m%d_%H%M%S}_{n}.csv"
            n += 1

        self._file = path.open("w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow(COLUMNS)
        self._start = time.monotonic()
        self.path = path
        self.rows = 0
        return path

    def write(
        self,
        device_ms: int,
        raw: int,
        mv: int,
        value: float,
        threshold: float,
        drunk: bool,
        status: str,
    ) -> None:
        if self._writer is None:
            return
        self._writer.writerow(
            (
                datetime.now().isoformat(timespec="milliseconds"),
                f"{time.monotonic() - self._start:.3f}",
                device_ms,
                raw,
                mv,
                f"{value:.4f}",
                f"{threshold:.4f}",
                int(drunk),
                status,
            )
        )
        self.rows += 1
        if self.rows % 20 == 0:
            self._file.flush()

    def stop(self) -> Path | None:
        path = self.path
        if self._file is not None:
            self._file.close()
        self._file = None
        self._writer = None
        return path
