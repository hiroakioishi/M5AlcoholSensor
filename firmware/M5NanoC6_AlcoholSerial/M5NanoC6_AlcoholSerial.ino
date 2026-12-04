// M5AlcoholSensor firmware for M5NanoC6
//
// Grove - Alcohol Sensor (MQ303A) の値を ADC で読み取り、USB シリアルで PC に送る。
// プロトコルは notes/仕様.md「4. シリアルプロトコル」を参照。
//
//   デバイス → PC : D,<millis>,<raw>,<mv>,<status>   （status = warmup | ready）
//                   #HELLO / #OK / #ERR ...
//   PC → デバイス : HEATER 1|0 / RATE <hz> / PING
//
// ボード: M5Stack board package の "M5NanoC6"、USB CDC On Boot = Enabled

#include <Arduino.h>

#define FW_VERSION "0.3.0"

// ---- ピン設定 ----------------------------------------------------------
// 配線は docs/wiring.svg を参照。
//   センサー  GND / VCC / SCL / DAT
//   NanoC6    G1  / G2  / 5V  / GND   （Grove 直結なら DAT ↔ G1、SCL ↔ G2）
// DAT は分圧して G1 へ。SCL（ヒーター制御）は GND に直結してヒーター常時 ON とし、G2 は使わない。
static const uint8_t PIN_SENSOR_OUT = 1;
static const uint8_t PIN_HEATER     = 2;
static const uint8_t PIN_LED        = 7;  // 本体の青色 LED

// SCL を G2 につないでソフトからヒーターを制御する場合のみ true。
// SCL がモジュール側で 5V にプルアップされていると G2 に 5V がかかるため、回路を確認してから使う。
static const bool USE_HEATER_CONTROL = false;

static const bool HEATER_ACTIVE_LOW = true;  // MQ303A モジュールは LOW でヒーター ON
static const bool LED_ACTIVE_HIGH   = true;

// ---- 分圧回路 ----------------------------------------------------------
// センサーの DAT 出力は 5V 系（約 2.4–4.4V）で ESP32-C6 の ADC 上限 (約 3.3V) を超えるため、
// DAT ─[R_TOP]─┬─ G1
//              └─[R_BOTTOM]─ GND
// で分圧して入力する。送信する mv はセンサー側（分圧前）の電圧に換算した値。
// 分圧回路を入れない場合は R_TOP_OHM = 0 にする（ただし 3.3V を超える入力は不可）。
static const uint32_t R_TOP_OHM    = 10000;
static const uint32_t R_BOTTOM_OHM = 20000;

// ---- 動作パラメータ ----------------------------------------------------
static const uint32_t SERIAL_BAUD      = 115200;
static const uint32_t WARMUP_MS        = 60UL * 1000UL;  // 予熱時間（実測後に調整）
static const uint32_t SAMPLE_PERIOD_MS = 5;              // ADC サンプリング周期 (200Hz)
static const uint8_t  AVG_WINDOW       = 16;             // 移動平均の窓（16 サンプル = 80ms）
static const uint16_t DEFAULT_RATE_HZ  = 20;
static const uint16_t MIN_RATE_HZ      = 1;
static const uint16_t MAX_RATE_HZ      = 100;
static const size_t   CMD_BUF_SIZE     = 64;

// ---- 状態 --------------------------------------------------------------
static bool     heaterOn      = false;
static uint32_t heaterOnAtMs  = 0;
static uint16_t sendRateHz    = DEFAULT_RATE_HZ;
static uint32_t lastSampleMs  = 0;
static uint32_t lastSendMs    = 0;

// 移動平均用リングバッファ
static uint16_t rawBuf[AVG_WINDOW];
static uint16_t mvBuf[AVG_WINDOW];
static uint8_t  bufIndex  = 0;
static uint8_t  bufCount  = 0;
static uint32_t rawSum    = 0;
static uint32_t mvSum     = 0;

static char   cmdBuf[CMD_BUF_SIZE];
static size_t cmdLen      = 0;
static bool   cmdOverflow = false;

// ------------------------------------------------------------------------

static void setHeater(bool on) {
  heaterOn = on;
  if (on) {
    heaterOnAtMs = millis();
  }
  if (USE_HEATER_CONTROL) {
    digitalWrite(PIN_HEATER, (on != HEATER_ACTIVE_LOW) ? HIGH : LOW);
  }
}

static bool isReady() {
  return heaterOn && (millis() - heaterOnAtMs >= WARMUP_MS);
}

static void setLed(bool on) {
  digitalWrite(PIN_LED, (on == LED_ACTIVE_HIGH) ? HIGH : LOW);
}

// ヒーター OFF: 消灯 / 予熱中: 2Hz 点滅 / 計測可能: 点灯
static void updateLed() {
  if (!heaterOn) {
    setLed(false);
  } else if (!isReady()) {
    setLed((millis() / 250) % 2 == 0);
  } else {
    setLed(true);
  }
}

static void sampleSensor() {
  uint16_t raw = analogRead(PIN_SENSOR_OUT);
  uint16_t mv  = analogReadMilliVolts(PIN_SENSOR_OUT);

  if (bufCount == AVG_WINDOW) {
    rawSum -= rawBuf[bufIndex];
    mvSum  -= mvBuf[bufIndex];
  } else {
    bufCount++;
  }
  rawBuf[bufIndex] = raw;
  mvBuf[bufIndex]  = mv;
  rawSum += raw;
  mvSum  += mv;
  bufIndex = (bufIndex + 1) % AVG_WINDOW;
}

static void sendData() {
  if (bufCount == 0) {
    return;
  }
  uint32_t raw   = (rawSum + bufCount / 2) / bufCount;
  uint32_t pinMv = (mvSum + bufCount / 2) / bufCount;
  // ADC ピンの電圧 → センサー側の電圧（分圧前）
  uint32_t mv = (pinMv * (R_TOP_OHM + R_BOTTOM_OHM) + R_BOTTOM_OHM / 2) / R_BOTTOM_OHM;

  Serial.print("D,");
  Serial.print(millis());
  Serial.print(',');
  Serial.print(raw);
  Serial.print(',');
  Serial.print(mv);
  Serial.print(',');
  Serial.println(isReady() ? "ready" : "warmup");
}

static void handleCommand(char *line) {
  // 前後の空白を除去し、大文字化
  while (*line == ' ' || *line == '\t') line++;
  size_t len = strlen(line);
  while (len > 0 && (line[len - 1] == ' ' || line[len - 1] == '\t')) {
    line[--len] = '\0';
  }
  if (len == 0) {
    return;
  }
  for (size_t i = 0; i < len; i++) {
    line[i] = toupper((unsigned char)line[i]);
  }

  char *arg = strchr(line, ' ');
  if (arg != nullptr) {
    *arg++ = '\0';
    while (*arg == ' ') arg++;
  }

  if (strcmp(line, "PING") == 0) {
    Serial.println("#OK PING");

  } else if (strcmp(line, "HEATER") == 0) {
    if (!USE_HEATER_CONTROL) {
      Serial.println("#ERR heater control disabled");
    } else if (arg != nullptr && (strcmp(arg, "1") == 0 || strcmp(arg, "0") == 0)) {
      setHeater(arg[0] == '1');
      Serial.print("#OK HEATER ");
      Serial.println(heaterOn ? 1 : 0);
    } else {
      Serial.println("#ERR HEATER requires 1 or 0");
    }

  } else if (strcmp(line, "RATE") == 0) {
    char *end = nullptr;
    long hz = (arg != nullptr) ? strtol(arg, &end, 10) : 0;
    if (arg != nullptr && end != arg && *end == '\0' &&
        hz >= MIN_RATE_HZ && hz <= MAX_RATE_HZ) {
      sendRateHz = (uint16_t)hz;
      Serial.print("#OK RATE ");
      Serial.println(sendRateHz);
    } else {
      Serial.print("#ERR RATE requires ");
      Serial.print(MIN_RATE_HZ);
      Serial.print('-');
      Serial.println(MAX_RATE_HZ);
    }

  } else {
    Serial.print("#ERR unknown command: ");
    Serial.println(line);
  }
}

static void readCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') {
      continue;
    }
    if (c == '\n') {
      if (cmdOverflow) {
        Serial.println("#ERR command too long");
      } else {
        cmdBuf[cmdLen] = '\0';
        handleCommand(cmdBuf);
      }
      cmdLen = 0;
      cmdOverflow = false;
      continue;
    }
    if (cmdLen < CMD_BUF_SIZE - 1) {
      cmdBuf[cmdLen++] = c;
    } else {
      cmdOverflow = true;
    }
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);

  pinMode(PIN_LED, OUTPUT);
  setLed(false);

  if (USE_HEATER_CONTROL) {
    pinMode(PIN_HEATER, OUTPUT);
  }
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_SENSOR_OUT, ADC_11db);  // 約 0–3.3V

  setHeater(true);

  Serial.println("#HELLO M5AlcoholSensor " FW_VERSION);
}

void loop() {
  uint32_t now = millis();

  readCommands();

  if (now - lastSampleMs >= SAMPLE_PERIOD_MS) {
    lastSampleMs = now;
    sampleSensor();
  }

  if (now - lastSendMs >= 1000UL / sendRateHz) {
    lastSendMs = now;
    sendData();
  }

  updateLed();
}
