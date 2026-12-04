# M5AlcoholSensor

Grove - Alcohol Sensor (MQ303A) と M5NanoC6 で呼気中の酒気を計測し、PC の GUI アプリでグラフ表示・酒気帯び判定・記録を行い、OSC で外部アプリ（TouchDesigner / Max / Unity など）へ送るツールです。

> [!WARNING]
> MQ303A は校正済みの検知器ではありません。判定は目安であり、飲酒運転の可否など法的・安全上の判断には使わないでください。

![PC アプリの画面（デモモード）](docs/app.png)

## システム構成

```
[Grove - Alcohol Sensor (MQ303A)]
        │ 配線（DAT は分圧）
        ▼
[M5NanoC6 (ESP32-C6)] ── USB シリアル 115200bps ──▶ [PC アプリ (Python)] ── OSC (UDP) ──▶ [外部アプリ]
```

- M5NanoC6 は USB 1 本で PC につなぐ（給電も兼ねる）。Wi-Fi は使わない。
- PC アプリがシリアルで値を受け取り、判定して OSC で送る。

## 必要なもの

| 部品 | 備考 |
|---|---|
| [Grove - Alcohol Sensor (MQ303A)](https://wiki.seeedstudio.com/Grove-Alcohol_Sensor/) | Seeed 101020044 / スイッチサイエンス SKU 812 |
| M5NanoC6 | ESP32-C6 |
| 抵抗 10kΩ × 1、20kΩ × 1 | 20kΩ は 10kΩ × 2 本の直列でも可 |
| ブレッドボード | |
| Grove ⇔ ジャンパワイヤ変換ケーブル × 2 | センサー側・M5NanoC6 側 |
| USB-C ケーブル（データ通信対応） | USB ハブではなく PC 本体のポートに挿す |

## 配線

![配線図](docs/wiring.svg)

```
センサー GND ─────────────── M5NanoC6 GND
センサー VCC ─────────────── M5NanoC6 5V
センサー SCL ─────────────── GND（ヒーター常時 ON）
センサー DAT ──[10kΩ]──┬──── M5NanoC6 G1
                        └[20kΩ]─ GND
                              M5NanoC6 G2 は未接続
```

| センサー（基板の印字） | つなぎ先 | 内容 |
|---|---|---|
| GND | M5NanoC6 GND | |
| VCC | M5NanoC6 5V | 5V 動作、ヒーター ON 時 120–140mA |
| SCL | **GND** | ヒーター制御（LOW で ON）。GND 直結で常時 ON |
| DAT | **10kΩ を通して G1**、G1 と GND の間に **20kΩ** | アナログ出力を 2/3 に分圧 |
| — | M5NanoC6 G2 | 何もつながない |

コネクタのピンの並び（端から）:

- センサー: `GND / VCC / SCL / DAT`
- M5NanoC6: `G1 / G2 / 5V / GND`

> [!CAUTION]
> **Grove ケーブルでセンサーと M5NanoC6 を直結しないでください。**
> 直結すると DAT（最大 約 4.4V）が G1 の上限 3.3V を超え、さらに SCL が G2 につながって起動時に G2 へ 5V がかかる恐れがあります（実際に USB が認識されなくなりました）。

- 分圧比は 2/3（DAT 5V → G1 約 3.3V）。
- 線の色はケーブルのメーカーで呼び方が違うので、**センサー基板の印字をたどって**確認する。
- 配線を変えるときは必ず USB を抜く。
- テスターが無い場合は、GND・VCC → SCL → DAT と 1 段ずつ線を足し、そのたびに USB を挿して PC に認識されるか確かめる（認識されなければすぐ抜く）。

## ファームウェアの書き込み

詳細は [firmware/README.md](firmware/README.md)。

- ボードパッケージ: **M5Stack**（`m5stack:esp32`）
  - ボードマネージャ URL: `https://static-cdn.m5stack.com/resource/arduino/package_m5stack_index.json`
- ボード: **M5NanoC6**、**USB CDC On Boot: Enabled**
- 追加ライブラリ: なし

arduino-cli の場合（`COM16` は `arduino-cli board list` で確認したポートに置き換える）:

```powershell
arduino-cli compile --upload -p COM16 -b m5stack:esp32:m5stack_nano_c6:CDCOnBoot=cdc firmware/M5NanoC6_AlcoholSerial
```

書き込み後、本体の青色 LED は予熱中（起動から 60 秒）に点滅し、計測できる状態になると点灯します。

## PC アプリ

Python 3.11 / PySide6 + pyqtgraph + pyserial + python-osc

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

デバイスが無いときはデモモード（ダミー値）で動作を確認できます。

```powershell
.\.venv\Scripts\python app/main.py --demo
```

### 使い方

1. 上部のシリアル欄で M5NanoC6 のポート（★ 付き）を選んで「接続」
2. 起動直後は「判定停止（予熱中）」。M5NanoC6 の起動から 60 秒で判定が始まる
3. 息を吹きかけていない状態で「**今の電圧を平常値（値 0）にする**」を押す
   - センサーの平常値は温まるにつれて変わる（実測 約 0.8V → 1.1V）ため、使う前に毎回合わせる
4. 息を吹きかけると値（0–1）が上がる。閾値を超えた状態が 0.5 秒続くと「酒気帯び」
5. 閾値はスピンボックスか、グラフの赤い線をドラッグして調整する
6. 「● 記録開始」で CSV、「グラフを PNG 保存」で画像を `records/` に保存する

| 項目 | 内容 |
|---|---|
| 表示範囲 | 10s / 30s / 60s / 5min |
| 縦軸 | 「酒気の値 (0–1)」と「センサー電圧 (mV)」を切替 |
| 解除の幅 | 判定を解除する値を閾値より下げる幅（ちらつき防止） |
| 継続時間 | 閾値を超え続けたら判定するまでの時間 |
| 反転 | MQ303A は酒気で電圧が**下がる**ため既定で ON |

設定はアプリを閉じると `config.json` に保存され、次回起動時に復元されます。

### OSC 送信（既定 `127.0.0.1:9000`）

| アドレス | 型 | 内容 |
|---|---|---|
| `/alcohol/value` | float | 酒気の値（0.0–1.0、大きいほど強い） |
| `/alcohol/raw` | int | ADC 値 |
| `/alcohol/drunk` | int | 1 = 酒気帯び, 0 = 正常 |
| `/alcohol/threshold` | float | 閾値 |
| `/alcohol/status` | string | `warmup` / `ready` / `disconnected` |
| `/alcohol/event` | string | `drunk_on` / `drunk_off`（切り替わった瞬間のみ） |

`value` / `raw` / `drunk` は受信のたび（既定 20Hz）、`threshold` / `status` は変化時と 1 秒ごとに送ります。

### 記録（CSV）

`records/alcohol_YYYYMMDD_HHMMSS.csv`

```
timestamp_iso,elapsed_s,device_ms,raw,mv,value,threshold,drunk,status
2026-12-05T10:00:00.050,0.050,123450,1234,840,0.0100,0.5000,0,ready
```

## シリアルプロトコル（M5NanoC6 ⇔ PC）

115200bps、1 行 1 メッセージ。

| 方向 | 形式 | 内容 |
|---|---|---|
| デバイス → PC | `D,<millis>,<raw>,<mv>,<status>` | データ（`mv` はセンサー側＝分圧前の電圧、`status` は `warmup` / `ready`） |
| デバイス → PC | `#HELLO ...` / `#OK ...` / `#ERR ...` | 情報 |
| PC → デバイス | `PING` / `RATE <1–100>` | 応答確認 / 送信周期 [Hz] |

詳細は [notes/仕様.md](notes/仕様.md)。

## 困ったとき

| 症状 | 対処 |
|---|---|
| USB を挿しても COM ポートが出ない | すぐ USB を抜き、配線を確認する（特に Grove 直結・5V と GND のショート）。センサーを外して単体で認識されるか確かめる。データ通信対応のケーブルか確認する |
| 値がほとんど動かない・0 に張り付く | 「今の電圧を平常値（値 0）にする」を押す。縦軸を「センサー電圧 (mV)」にすると生の電圧の動きが見える |
| アルコールが無い息でも値が上がる | 呼気の湿気にも反応する（約 -20%）。閾値はアルコール（消毒液など）での反応と比べて決める |
| ずっと「判定停止（予熱中）」 | M5NanoC6 の起動から 60 秒間は判定しない |

## ディレクトリ構成

```
M5AlcoholSensor/
├── README.md
├── CLAUDE.md               # Claude Code 向けガイド
├── docs/                   # 配線図・スクリーンショット
├── firmware/               # M5NanoC6 ファームウェア（Arduino）
├── app/                    # PC アプリ
│   ├── main.py
│   ├── requirements.txt
│   └── m5alcohol/          # protocol / detector / serial_io / osc_out / recorder / config / demo / gui
├── tests/                  # pytest
└── notes/                  # 仕様・進捗
```

## テスト

```powershell
.\.venv\Scripts\python -m pytest
```

## ライセンス

[MIT License](LICENSE)
