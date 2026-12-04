# M5AlcoholSensor

Grove - Alcohol Sensor (MQ303A) と M5NanoC6 で酒気を計測し、PC の GUI アプリでグラフ表示・酒気帯び判定・記録を行い、OSC で外部アプリへ送るツール。

> MQ303A は校正済みの検知器ではありません。判定は目安であり、飲酒運転の可否などの判断には使わないでください。

```
センサー ──(分圧)── M5NanoC6 ── USB シリアル ──▶ PC アプリ ── OSC ──▶ 外部アプリ
```

- 配線・ファームウェア: [firmware/README.md](firmware/README.md)（配線図 [docs/wiring.svg](docs/wiring.svg)）
- 仕様: [notes/仕様.md](notes/仕様.md) / 進捗: [notes/進捗.md](notes/進捗.md)

## PC アプリ

### セットアップ（Windows / PowerShell）

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python -m pip install -r app/requirements.txt
```

### 起動

```powershell
.\.venv\Scripts\python app/main.py
```

デバイスが無いときはデモモード（ダミー値）で動作を確認できる。

```powershell
.\.venv\Scripts\python app/main.py --demo
```

### 使い方

1. 上部のシリアル欄で M5NanoC6 のポート（★ 付き）を選んで「接続」
2. 起動直後は「判定停止（予熱中）」。60 秒ほどで判定が始まる
3. 息を吹きかけていない状態で「今の電圧を平常値（値 0）にする」を押す（センサーの平常値は温まるにつれて変わるため）
4. 閾値はスピンボックスか、グラフの赤い線をドラッグして調整する
5. 「● 記録開始」で CSV、「グラフを PNG 保存」で画像を `records/` に保存する

設定はアプリを閉じると `config.json` に保存され、次回起動時に復元される。

### OSC 送信（既定 127.0.0.1:9000）

| アドレス | 型 | 内容 |
|---|---|---|
| `/alcohol/value` | float | 酒気の値（0.0–1.0、大きいほど強い） |
| `/alcohol/raw` | int | ADC 値 |
| `/alcohol/drunk` | int | 1 = 酒気帯び, 0 = 正常 |
| `/alcohol/threshold` | float | 閾値 |
| `/alcohol/status` | string | `warmup` / `ready` / `disconnected` |
| `/alcohol/event` | string | `drunk_on` / `drunk_off`（切り替わった瞬間のみ） |

### テスト

```powershell
.\.venv\Scripts\python -m pytest
```
