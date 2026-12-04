# CLAUDE.md

このファイルは、このリポジトリで作業する Claude Code 向けのガイドです。

## プロジェクト概要

Grove - Alcohol Sensor (MQ303A) と M5NanoC6 で酒気を計測し、**USB シリアル**で PC に送信（Wi-Fi は使わない）。
Python の GUI アプリで受信・グラフ表示・閾値判定（酒気帯び判定）・記録を行い、**OSC で外部アプリへ送信**する。

- 仕様: [notes/仕様.md](notes/仕様.md)
- 進捗: [notes/進捗.md](notes/進捗.md)

## 作業ルール

- 会話・ドキュメント・コミットメッセージは **日本語** で書く（コード中の識別子は英語）。
- 作業を始める前に `notes/仕様.md` と `notes/進捗.md` を読む。
- 作業が一区切りついたら `notes/進捗.md` のチェックボックスと作業ログ（日付つき、新しいものを上）を更新する。
- 仕様を変更・確定したら `notes/仕様.md` を更新する（特に「未確定事項」）。
- シリアルプロトコルを変更したら、ファームウェア・アプリ（`protocol.py`）・仕様書の表を揃える。
- OSC アドレスを追加・変更したら、アプリと仕様書の表を揃える。
- Git: 意味のある単位でコミットする。`config.json`・`records/` はコミットしない。

## 構成

| ディレクトリ | 内容 |
|---|---|
| `firmware/` | M5NanoC6 用ファームウェア（Arduino / M5Unified） |
| `app/` | Python GUI アプリ（PySide6 + pyqtgraph + pyserial + python-osc） |
| `tests/` | pytest によるテスト |
| `notes/` | 仕様・進捗 |
| `records/` | 記録した CSV / PNG（Git 管理外） |

## 設計方針

- 閾値判定・記録・設定などのロジックは GUI から分離し、GUI 無しでテストできるようにする。
- シリアル受信は別スレッドで行い、GUI へは Qt シグナル経由で渡す（GUI スレッド以外からウィジェットを触らない）。
- シリアル行のパースは `protocol.py` に純粋関数として置き、テストする。パースできない行は無視する。
- デバイスが無くても動作確認できるよう、デモモード（ダミー値生成）を用意する。
- 予熱中（status が `warmup`）や未接続の間は判定しない。
- シリアルポートは DTR/RTS を下げたまま開く（既定のまま開閉すると M5NanoC6 がリセットされ予熱がやり直しになる）。
- MQ303A は酒気で電圧が**下がる**。正規化は反転が既定。

## よく使うコマンド（Windows / PowerShell）

```powershell
# 仮想環境
python -m venv .venv
.\.venv\Scripts\python -m pip install -r app/requirements.txt

# アプリ起動
.\.venv\Scripts\python app/main.py
.\.venv\Scripts\python app/main.py --demo   # デバイス無しで起動

# テスト（pytest.ini で app/ を import パスに追加済み）
.\.venv\Scripts\python -m pytest

# ファームウェア書き込み（COM は arduino-cli board list で確認）
arduino-cli compile --upload -p COM16 -b m5stack:esp32:m5stack_nano_c6:CDCOnBoot=cdc firmware/M5NanoC6_AlcoholSerial
```

## 既定の通信設定

| 区間 | 方式 | 既定値 |
|---|---|---|
| M5NanoC6 ⇔ PC | USB シリアル | 115200bps、1 行 1 メッセージ（`D,<millis>,<raw>,<mv>,<status>`） |
| PC → 外部アプリ | OSC (UDP) | `127.0.0.1:9000` |

## 注意

- MQ303A は校正済みの検知器ではない。判定結果は目安であり、飲酒運転可否などの判断には使わない。
- ESP32-C6 の ADC 入力上限は約 3.3V。センサー出力がこれを超えないか確認する。
