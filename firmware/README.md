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

> **Grove ケーブルでの直結は不可。** 直結すると DAT（約 2.4–4.4V）が G1 の上限 3.3V を超え、
> SCL（ヒーター制御）が G2 につながって、起動時に G2 へ 5V がかかる恐れがある（USB が認識されなくなった実例あり）。
> ブレッドボード + Grove⇔ジャンパ変換ケーブルで、下の図のとおりに組む。

![配線図](../docs/wiring.svg)

```
センサー GND ─────────────── M5NanoC6 GND
センサー VCC ─────────────── M5NanoC6 5V
センサー SCL ─────────────── GND（ヒーター常時 ON）
センサー DAT ──[10kΩ]──┬──── M5NanoC6 G1
                        └[20kΩ]─ GND
                              M5NanoC6 G2 は未接続
```

| センサー | つなぎ先 | 内容 |
|---|---|---|
| GND | M5NanoC6 GND | |
| VCC | M5NanoC6 5V | 電源 5V、ヒーター ON 時 120–140mA |
| SCL | **GND** | ヒーター制御（LOW で ON）。GND 直結で常時 ON |
| DAT | **10kΩ → G1**、G1 と GND の間に **20kΩ** | アナログ出力を 2/3 に分圧 |
| — | G2 | 未接続 |

ピンの並び（コネクタの端から）: センサー `GND / VCC / SCL / DAT`、M5NanoC6 `G1 / G2 / 5V / GND`。

- 分圧比は 2/3（5V → 約 3.3V）。20kΩ が無ければ 10kΩ を 2 本直列でもよい。抵抗値を変えたら `R_TOP_OHM` / `R_BOTTOM_OHM` を合わせる。送信される `mv` はセンサー側（分圧前）の電圧に換算済み。
- 電流が大きいため、USB ハブではなく PC の USB ポートに直接挿す。
- 初回はエージングとして長時間（メーカー推奨 48 時間以上）通電しておくと値が安定する。

### 組み立て時の確認（テスターなしの場合）

1 段階ずつ線を足し、そのたびに USB を挿して PC に認識されるか（`arduino-cli board list` に COM ポートが出るか）を確かめる。認識されなければすぐ抜く。

1. GND と VCC だけ
2. ＋ SCL → GND
3. ＋ DAT → 10kΩ → G1、G1 → 20kΩ → GND

3 まで認識されたら、シリアル出力の `mv` が 2000–4500 程度の範囲で、息を吹きかけると変化することを確認する。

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
#HELLO M5AlcoholSensor 0.3.0
D,1050,2070,2500,warmup
D,1100,2072,2503,warmup
...
```

- 起動から 60 秒で `warmup` → `ready` に変わる
- 本体の青色 LED: 予熱中は点滅、計測可能になると点灯
- 送信欄に `PING` → `#OK PING`、`RATE 5` → 送信周期が 5Hz に（`HEATER` は既定で無効、`#ERR heater control disabled` が返る）

## 調整用の定数

| 定数 | 既定値 | 内容 |
|---|---|---|
| `PIN_SENSOR_OUT` / `PIN_HEATER` | 1 / 2 | ピン割り当て |
| `USE_HEATER_CONTROL` | false | SCL を G2 につないでヒーターを制御するときだけ true |
| `HEATER_ACTIVE_LOW` | true | ヒーター制御の論理 |
| `R_TOP_OHM` / `R_BOTTOM_OHM` | 10000 / 20000 | 分圧抵抗（分圧なしなら R_TOP_OHM = 0） |
| `WARMUP_MS` | 60000 | 予熱時間 |
| `SAMPLE_PERIOD_MS` | 5 | ADC サンプリング周期（200Hz） |
| `AVG_WINDOW` | 16 | 移動平均のサンプル数 |
| `DEFAULT_RATE_HZ` | 20 | 送信周期の初期値 |
