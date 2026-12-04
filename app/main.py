"""M5AlcoholSensor PC アプリの起動スクリプト。

    python app/main.py            # 通常起動
    python app/main.py --demo     # デバイス無しでダミー値を表示
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from m5alcohol import config as cfg
from m5alcohol.gui import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="M5AlcoholSensor PC アプリ")
    parser.add_argument("--demo", action="store_true", help="デモモードで起動する（デバイス不要）")
    parser.add_argument("--config", type=Path, default=cfg.DEFAULT_PATH, help="設定ファイルのパス")
    args = parser.parse_args(argv)

    app = QApplication(sys.argv[:1])
    window = MainWindow(cfg.load(args.config), args.config, demo=args.demo)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
