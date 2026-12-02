# ファームウェア（M5NanoC6）

Grove - Alcohol Sensor (MQ303A) の値を読み取り、USB シリアルで PC に送る。
プロトコルは [../notes/仕様.md](../notes/仕様.md) の「4. シリアルプロトコル」を参照。

## 必要なもの

- Arduino IDE 2.x または arduino-cli
- ボードパッケージ: **M5Stack**（`m5stack:esp32`、3.2.6 で動作確認）
  - ボードマネージャ URL: `https://static-cdn.m5stack.com/resource/arduino/package_m5stack_index.json`
- 追加ライブラリ: なし

## 配線

M5NanoC6 の Grove ポートとセンサーを Grove ケーブルで直結する。

| Grove | M5NanoC6 | センサー（想定） |
|---|---|---|
| 黄（pin1） | GPIO1 | OUT（アナログ出力） |
| 白（pin2） | GPIO2 | HEAT（ヒーター制御、LOW で ON） |
| 赤 | 5V | VCC |
| 黒 | GND | GND |

> 割り当ては Grove の標準（pin1 = 主信号, pin2 = 副信号）からの想定。値が変化しない場合は
> `PIN_SENSOR_OUT` と `PIN_HEATER` を入れ替えて確認する。
> センサー出力が 3.3V を超える場合は分圧が必要（テスターで確認）。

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
#HELLO M5AlcoholSensor 0.1.0
D,1050,1234,995,warmup
D,1100,1236,996,warmup
...
```

- 起動から 60 秒で `warmup` → `ready` に変わる
- 本体の青色 LED: 予熱中は点滅、計測可能になると点灯、ヒーター OFF で消灯
- 送信欄に `PING` → `#OK PING`、`RATE 5` → 送信周期が 5Hz に、`HEATER 0` → ヒーター OFF

## 調整用の定数

| 定数 | 既定値 | 内容 |
|---|---|---|
| `PIN_SENSOR_OUT` / `PIN_HEATER` | 1 / 2 | ピン割り当て |
| `HEATER_ACTIVE_LOW` | true | ヒーター制御の論理 |
| `WARMUP_MS` | 60000 | 予熱時間 |
| `SAMPLE_PERIOD_MS` | 5 | ADC サンプリング周期（200Hz） |
| `AVG_WINDOW` | 16 | 移動平均のサンプル数 |
| `DEFAULT_RATE_HZ` | 20 | 送信周期の初期値 |
