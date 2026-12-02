# ファームウェア（M5NanoC6）

Grove - Alcohol Sensor (MQ303A) の値を読み取り、USB シリアルで PC に送る。
プロトコルは [../notes/仕様.md](../notes/仕様.md) の「4. シリアルプロトコル」を参照。

## 必要なもの

- Arduino IDE 2.x または arduino-cli
- ボードパッケージ: **M5Stack**（`m5stack:esp32`、3.2.6 で動作確認）
  - ボードマネージャ URL: `https://static-cdn.m5stack.com/resource/arduino/package_m5stack_index.json`
- 追加ライブラリ: なし

## 配線

センサー: Grove - Alcohol Sensor（Seeed 101020044 / スイッチサイエンス SKU 812）

> **直結は不可。** センサーは 5V 動作で、DAT 出力は約 2.4–4.4V になり ESP32-C6 の ADC 上限（約 3.3V）を超える。
> DAT 線だけ分圧回路を通す（ブレッドボード + Grove⇔ジャンパ変換ケーブル等を使う）。

```
センサー DAT ──[10kΩ]──┬── M5NanoC6 GPIO1
                        │
                      [20kΩ]
                        │
                       GND
センサー SCL(HEAT) ─────── M5NanoC6 GPIO2
センサー VCC ────────────── M5NanoC6 5V
センサー GND ────────────── M5NanoC6 GND
```

| Grove pin | M5NanoC6 | センサー側の印字 | 内容 |
|---|---|---|---|
| pin1 | GPIO1（分圧経由） | DAT | アナログ出力 |
| pin2 | GPIO2 | SCL | ヒーター制御（LOW で ON） |
| VCC | 5V | VCC | 電源 5V、ヒーター ON 時 120–140mA |
| GND | GND | GND | |

- 分圧比は 2/3（5V → 約 3.3V）。抵抗値を変えたら `R_TOP_OHM` / `R_BOTTOM_OHM` を合わせる。送信される `mv` はセンサー側（分圧前）の電圧に換算済み。
- ピン割り当ては Seeed wiki の配線（A0 → DAT, A1 → SCL）と Grove のピン位置からの推定。値が変化しない場合は `PIN_SENSOR_OUT` と `PIN_HEATER` を入れ替えて確認する（入れ替えた場合も分圧は DAT 側に入れる）。
- 電流が大きいため、USB ハブではなく PC の USB ポートに直接挿す。
- HEAT 線がモジュール側で 5V にプルアップされていると、`HEATER 0`（HIGH 出力）で GPIO に 5V がかかる恐れがある。回路図で確認できるまで `HEATER 0` は使わない。
- 初回はエージングとして長時間（メーカー推奨 48 時間以上）通電しておくと値が安定する。

## 書き込み

### Arduino IDE

1. `M5NanoC6_AlcoholSerial/M5NanoC6_AlcoholSerial.ino` を開く
2. ボード: **M5Stack → M5NanoC6**
3. ツール → **USB CDC On Boot: Enabled**（無効だとシリアルが出ない）
4. ポートを選んで書き込み

### arduino-cli

```powershell
arduino-cli compile -b m5stack:esp32:m5stack_nano_c6:CDCOnBoot=cdc firmware/M5NanoC6_AlcoholSerial
```

```powershell
arduino-cli upload -b m5stack:esp32:m5stack_nano_c6:CDCOnBoot=cdc -p COM3 firmware/M5NanoC6_AlcoholSerial
```

（`COM3` は `arduino-cli board list` で確認したポートに置き換える）

## 動作確認

シリアルモニタを 115200bps・改行 LF で開くと、次のように表示される。

```
#HELLO M5AlcoholSensor 0.2.0
D,1050,2070,2500,warmup
D,1100,2072,2503,warmup
...
```

- 起動から 60 秒で `warmup` → `ready` に変わる
- 本体の青色 LED: 予熱中は点滅、計測可能になると点灯、ヒーター OFF で消灯
- 送信欄に `PING` → `#OK PING`、`RATE 5` → 送信周期が 5Hz に（`HEATER 0` は配線確認まで使わない）

## 調整用の定数

| 定数 | 既定値 | 内容 |
|---|---|---|
| `PIN_SENSOR_OUT` / `PIN_HEATER` | 1 / 2 | ピン割り当て |
| `HEATER_ACTIVE_LOW` | true | ヒーター制御の論理 |
| `R_TOP_OHM` / `R_BOTTOM_OHM` | 10000 / 20000 | 分圧抵抗（分圧なしなら R_TOP_OHM = 0） |
| `WARMUP_MS` | 60000 | 予熱時間 |
| `SAMPLE_PERIOD_MS` | 5 | ADC サンプリング周期（200Hz） |
| `AVG_WINDOW` | 16 | 移動平均のサンプル数 |
| `DEFAULT_RATE_HZ` | 20 | 送信周期の初期値 |
