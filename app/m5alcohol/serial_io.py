"""シリアル受信スレッド。受信した行をパースして Qt シグナルで GUI スレッドへ渡す。"""

from __future__ import annotations

import threading
from dataclasses import dataclass

import serial
from serial.tools import list_ports
from PySide6.QtCore import QThread, Signal

from .protocol import InfoMessage, Sample, parse_line

ESP32_USB_VID = 0x303A


@dataclass(frozen=True)
class PortInfo:
    device: str
    description: str
    is_m5: bool

    @property
    def label(self) -> str:
        mark = "★ " if self.is_m5 else ""
        return f"{mark}{self.device} - {self.description}"


def available_ports() -> list[PortInfo]:
    """COM ポート一覧。ESP32 (VID 303A) を先頭にする。"""
    ports = [PortInfo(p.device, p.description or "", p.vid == ESP32_USB_VID) for p in list_ports.comports()]
    return sorted(ports, key=lambda p: (not p.is_m5, p.device))


class SerialWorker(QThread):
    sample_received = Signal(object)  # protocol.Sample
    info_received = Signal(str)
    error = Signal(str)
    closed = Signal()

    def __init__(self, port: str, baudrate: int = 115200, parent=None):
        super().__init__(parent)
        self._port = port
        self._baudrate = baudrate
        self._serial: serial.Serial | None = None
        self._write_lock = threading.Lock()
        self._stop = threading.Event()

    def open(self) -> None:
        """ポートを開く（GUI スレッドから呼ぶ。失敗したら例外）。

        DTR/RTS を下げたまま開く。既定のまま開閉すると M5NanoC6 がリセットされ、予熱がやり直しになる。
        """
        s = serial.Serial()
        s.port = self._port
        s.baudrate = self._baudrate
        s.timeout = 0.2
        s.write_timeout = 0.5
        s.dtr = False
        s.rts = False
        s.open()
        s.reset_input_buffer()
        self._serial = s

    def run(self) -> None:
        s = self._serial
        if s is None:
            return
        buffer = b""
        try:
            while not self._stop.is_set():
                chunk = s.read(s.in_waiting or 1)
                if not chunk:
                    continue
                buffer += chunk
                *lines, buffer = buffer.split(b"\n")
                if len(buffer) > 1024:  # 改行が来ないゴミは捨てる
                    buffer = b""
                for raw in lines:
                    parsed = parse_line(raw.decode("ascii", errors="replace"))
                    if isinstance(parsed, Sample):
                        self.sample_received.emit(parsed)
                    elif isinstance(parsed, InfoMessage):
                        self.info_received.emit(parsed.text)
        except (serial.SerialException, OSError) as e:
            if not self._stop.is_set():
                self.error.emit(f"シリアル通信エラー: {e}")
        finally:
            try:
                s.close()
            except Exception:
                pass
            self.closed.emit()

    def send(self, data: bytes) -> bool:
        s = self._serial
        if s is None or not s.is_open:
            return False
        try:
            with self._write_lock:
                s.write(data)
            return True
        except (serial.SerialException, OSError) as e:
            self.error.emit(f"送信エラー: {e}")
            return False

    def stop(self) -> None:
        self._stop.set()
        self.wait(2000)
