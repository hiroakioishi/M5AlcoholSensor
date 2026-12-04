"""外部アプリへの OSC 送信（notes/仕様.md「5. OSC プロトコル」）。"""

from __future__ import annotations

from pythonosc.udp_client import SimpleUDPClient

STATUS_DISCONNECTED = "disconnected"


class OscSender:
    def __init__(self) -> None:
        self._client: SimpleUDPClient | None = None
        self.enabled = False
        self.host = ""
        self.port = 0
        self.last_error: str | None = None

    def configure(self, host: str, port: int, enabled: bool) -> None:
        self.enabled = enabled
        if (host, port) == (self.host, self.port) and self._client is not None:
            return
        self.host, self.port = host, port
        try:
            self._client = SimpleUDPClient(host, port)
            self.last_error = None
        except (OSError, ValueError) as e:
            self._client = None
            self.last_error = str(e)

    def _send(self, address: str, value) -> None:
        if not self.enabled or self._client is None:
            return
        try:
            self._client.send_message(address, value)
            self.last_error = None
        except (OSError, ValueError) as e:
            self.last_error = str(e)

    def send_sample(self, value: float, raw: int, drunk: bool) -> None:
        self._send("/alcohol/value", float(value))
        self._send("/alcohol/raw", int(raw))
        self._send("/alcohol/drunk", int(drunk))

    def send_state(self, threshold: float, status: str) -> None:
        self._send("/alcohol/threshold", float(threshold))
        self._send("/alcohol/status", status)

    def send_event(self, event: str) -> None:
        self._send("/alcohol/event", event)
