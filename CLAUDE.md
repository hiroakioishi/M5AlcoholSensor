# CLAUDE.md

このファイルは、このリポジトリで作業する Claude Code 向けのガイドです。

## プロジェクト概要

Grove - Alcohol Sensor (MQ303A) と M5NanoC6 で酒気を計測し、OSC で PC に送信。
Python の GUI アプリで受信・グラフ表示・閾値判定（酒気帯び判定）・記録・OSC 再送信を行う。

- 仕様: [notes/仕様.md](notes/仕様.md)
- 進捗: [notes/進捗.md](notes/進捗.md)

## 作業ルール

- 会話・ドキュメント・コミットメッセージは **日本語** で書く（コード中の識別子は英語）。
- 作業を始める前に `notes/仕様.md` と `notes/進捗.md` を読む。
- 作業が一区切りついたら `notes/進捗.md` のチェックボックスと作業ログ（日付つき、新しいものを上）を更新する。
- 仕様を変更・確定したら `notes/仕様.md` を更新する（特に「未確定事項」）。
- OSC アドレスを追加・変更したら、ファームウェアとアプリの両方と仕様書の表を揃える。
- Git: 意味のある単位でコミットする。`secrets.h`・`config.json`・`records/` はコミットしない。

## 構成

| ディレクトリ | 内容 |
|---|---|
| `firmware/` | M5NanoC6 用ファームウェア（Arduino / M5Unified） |
| `app/` | Python GUI アプリ（PySide6 + pyqtgraph + python-osc） |
| `tests/` | pytest によるテスト |
| `notes/` | 仕様・進捗 |
| `records/` | 記録した CSV / PNG（Git 管理外） |

## 設計方針

- 閾値判定・記録・設定などのロジックは GUI から分離し、GUI 無しでテストできるようにする。
- OSC 受信は別スレッドで行い、GUI へは Qt シグナル経由で渡す（GUI スレッド以外からウィジェットを触らない）。
- デバイスが無くても動作確認できるよう、デモモード（ダミー値生成）を用意する。
- 予熱中（`/alcohol/status` が `warmup`）は判定しない。

## よく使うコマンド（Windows / PowerShell）

```powershell
# 仮想環境
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r app/requirements.txt

# アプリ起動
python app/main.py
python app/main.py --demo   # デバイス無しで起動

# テスト
pytest
```

## 既定ポート

| 方向 | ポート |
|---|---|
| デバイス → PC | 9000 |
| PC → デバイス | 9001 |
| PC → 外部アプリ | 9100 |

## 注意

- MQ303A は校正済みの検知器ではない。判定結果は目安であり、飲酒運転可否などの判断には使わない。
- ESP32-C6 の ADC 入力上限は約 3.3V。センサー出力がこれを超えないか確認する。
