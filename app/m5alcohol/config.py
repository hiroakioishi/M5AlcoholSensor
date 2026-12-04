"""設定の読み書き（config.json、Git 管理外）。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config.json"


@dataclass
class AppConfig:
    # シリアル
    serial_port: str = ""
    baudrate: int = 115200
    no_data_timeout_s: float = 3.0
    # 正規化（MQ303A は酒気で電圧が下がるので既定は反転）
    mv_min: int = 300
    mv_max: int = 850
    invert: bool = True
    # 判定
    threshold: float = 0.5
    hysteresis: float = 0.05
    hold_seconds: float = 0.5
    # OSC 送信
    osc_enabled: bool = True
    osc_host: str = "127.0.0.1"
    osc_port: int = 9000
    # グラフ・記録
    graph_window_s: int = 60
    record_dir: str = "records"


def load(path: Path = DEFAULT_PATH) -> AppConfig:
    """設定を読む。ファイルが無い・壊れている・未知のキーがある場合も既定値で補って返す。"""
    config = AppConfig()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return config
    if not isinstance(data, dict):
        return config

    for f in fields(AppConfig):
        if f.name not in data:
            continue
        default = getattr(config, f.name)
        value = data[f.name]
        try:
            if isinstance(default, bool):
                if isinstance(value, bool):
                    setattr(config, f.name, value)
            elif isinstance(default, (int, float)) and not isinstance(value, bool):
                setattr(config, f.name, type(default)(value))
            elif isinstance(default, str) and isinstance(value, str):
                setattr(config, f.name, value)
        except (TypeError, ValueError):
            pass
    return config


def save(config: AppConfig, path: Path = DEFAULT_PATH) -> None:
    Path(path).write_text(json.dumps(asdict(config), ensure_ascii=False, indent=2), encoding="utf-8")
