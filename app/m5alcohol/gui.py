"""メイン画面（PySide6 + pyqtgraph）。"""

from __future__ import annotations

import statistics
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from serial import SerialException

from . import __version__
from . import config as cfg
from .demo import DemoGenerator
from .detector import DRUNK_ON, DrunkDetector, normalize
from .osc_out import STATUS_DISCONNECTED, OscSender
from .protocol import Sample, command_ping, command_rate
from .recorder import CsvRecorder
from .serial_io import SerialWorker, available_ports

HISTORY_S = 300  # 最大表示幅（5 分）
HISTORY_POINTS = HISTORY_S * 100  # 100Hz × 5 分
WINDOW_CHOICES = ((10, "10s"), (30, "30s"), (60, "60s"), (300, "5min"))

COLOR_OK = "#1a7f37"
COLOR_DRUNK = "#cf222e"
COLOR_IDLE = "#6e7781"

pg.setConfigOptions(antialias=True, background="w", foreground="#1f2328")


class MainWindow(QMainWindow):
    def __init__(self, config: cfg.AppConfig, config_path: Path = cfg.DEFAULT_PATH, demo: bool = False):
        super().__init__()
        self.cfg = config
        self.config_path = Path(config_path)

        self.detector = DrunkDetector(config.threshold, config.hysteresis, config.hold_seconds)
        self.osc = OscSender()
        self.osc.configure(config.osc_host, config.osc_port, config.osc_enabled)
        self.recorder = CsvRecorder()

        self.worker: SerialWorker | None = None
        self.source = "none"  # none | serial | demo
        self.demo_gen = DemoGenerator()
        self.demo_t0 = 0.0

        self.t0 = time.monotonic()
        self.times: deque[float] = deque(maxlen=HISTORY_POINTS)
        self.values: deque[float] = deque(maxlen=HISTORY_POINTS)
        self.mvs: deque[float] = deque(maxlen=HISTORY_POINTS)
        self.last_sample: Sample | None = None
        self.last_sample_time: float | None = None
        self.osc_status = STATUS_DISCONNECTED
        self._updating_threshold = False

        self.setWindowTitle(f"M5AlcoholSensor {__version__}")
        self.resize(1200, 760)
        self._build_ui()
        self._refresh_ports()
        self._apply_threshold_lines()
        self._update_judgment()

        self.plot_timer = QTimer(self, interval=33, timeout=self._update_plot)
        self.plot_timer.start()
        self.watchdog_timer = QTimer(self, interval=1000, timeout=self._watchdog)
        self.watchdog_timer.start()
        self.demo_timer = QTimer(self, interval=50, timeout=self._demo_tick)

        if demo:
            self.demo_check.setChecked(True)

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)

        # ---- 左: 接続バー / グラフ / 現在値 / ログ
        left = QVBoxLayout()
        root.addLayout(left, stretch=1)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("シリアル"))
        self.port_combo = QComboBox(minimumWidth=300)
        bar.addWidget(self.port_combo)
        self.refresh_btn = QPushButton("更新", clicked=self._refresh_ports)
        bar.addWidget(self.refresh_btn)
        self.connect_btn = QPushButton("接続", clicked=self._toggle_connect)
        bar.addWidget(self.connect_btn)
        self.demo_check = QCheckBox("デモ")
        self.demo_check.toggled.connect(self._toggle_demo)
        bar.addWidget(self.demo_check)
        bar.addStretch()
        self.conn_label = QLabel()
        self.conn_label.setFont(QFont(self.font().family(), 11, QFont.Bold))
        bar.addWidget(self.conn_label)
        left.addLayout(bar)

        self.plot = pg.PlotWidget()
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("bottom", "時間 [秒]（右端 = 現在）")
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()
        self.curve = self.plot.plot(pen=pg.mkPen("#0969da", width=2))
        self.curve.setClipToView(True)
        self.threshold_line = pg.InfiniteLine(
            angle=0, movable=True, pen=pg.mkPen(COLOR_DRUNK, width=2),
            label="閾値", labelOpts={"position": 0.08, "color": COLOR_DRUNK, "movable": False},
        )
        self.threshold_line.sigPositionChanged.connect(self._threshold_line_moved)
        self.release_line = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen("#bc4c00", width=1, style=Qt.DashLine))
        self.plot.addItem(self.threshold_line)
        self.plot.addItem(self.release_line)
        left.addWidget(self.plot, stretch=1)

        graph_bar = QHBoxLayout()
        graph_bar.addWidget(QLabel("表示範囲"))
        self.window_group = QButtonGroup(self)
        for seconds, text in WINDOW_CHOICES:
            b = QPushButton(text, checkable=True)
            b.setChecked(seconds == self.cfg.graph_window_s)
            self.window_group.addButton(b, seconds)
            graph_bar.addWidget(b)
        if self.window_group.checkedButton() is None:
            self.window_group.button(60).setChecked(True)
        self.window_group.idClicked.connect(self._window_changed)
        graph_bar.addSpacing(20)
        graph_bar.addWidget(QLabel("縦軸"))
        self.axis_combo = QComboBox()
        self.axis_combo.addItems(["酒気の値 (0–1)", "センサー電圧 (mV)"])
        self.axis_combo.currentIndexChanged.connect(self._axis_changed)
        graph_bar.addWidget(self.axis_combo)
        graph_bar.addStretch()
        left.addLayout(graph_bar)

        info = QHBoxLayout()
        self.value_label = QLabel("—")
        self.value_label.setFont(QFont(self.font().family(), 30, QFont.Bold))
        self.value_label.setMinimumWidth(150)
        info.addWidget(self.value_label)
        detail = QVBoxLayout()
        self.mv_label = QLabel("電圧: — mV")
        self.raw_label = QLabel("ADC: —")
        self.status_label = QLabel("状態: 未接続")
        for w in (self.mv_label, self.raw_label, self.status_label):
            detail.addWidget(w)
        info.addLayout(detail)
        info.addStretch()
        self.judge_label = QLabel()
        self.judge_label.setAlignment(Qt.AlignCenter)
        self.judge_label.setMinimumSize(260, 70)
        self.judge_label.setFont(QFont(self.font().family(), 20, QFont.Bold))
        info.addWidget(self.judge_label)
        left.addLayout(info)

        self.log = QPlainTextEdit(readOnly=True, maximumHeight=90)
        self.log.setMaximumBlockCount(300)
        left.addWidget(self.log)

        # ---- 右: 設定パネル
        panel = QWidget()
        side = QVBoxLayout(panel)
        side.addWidget(self._build_judge_group())
        side.addWidget(self._build_osc_group())
        side.addWidget(self._build_record_group())
        side.addWidget(self._build_device_group())
        side.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)
        scroll.setFixedWidth(340)
        root.addWidget(scroll)

    def _build_judge_group(self) -> QGroupBox:
        c = self.cfg
        box = QGroupBox("判定・正規化")
        form = QFormLayout(box)

        self.threshold_spin = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=1.0, singleStep=0.01, value=c.threshold)
        self.threshold_spin.valueChanged.connect(self._judge_settings_changed)
        form.addRow("閾値", self.threshold_spin)
        self.hysteresis_spin = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=0.5, singleStep=0.01, value=c.hysteresis)
        self.hysteresis_spin.valueChanged.connect(self._judge_settings_changed)
        form.addRow("解除の幅", self.hysteresis_spin)
        self.hold_spin = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=10.0, singleStep=0.1, value=c.hold_seconds, suffix=" 秒")
        self.hold_spin.valueChanged.connect(self._judge_settings_changed)
        form.addRow("継続時間", self.hold_spin)

        self.mv_max_spin = QSpinBox(minimum=0, maximum=5000, singleStep=10, value=c.mv_max, suffix=" mV")
        self.mv_max_spin.valueChanged.connect(self._judge_settings_changed)
        self.mv_min_spin = QSpinBox(minimum=0, maximum=5000, singleStep=10, value=c.mv_min, suffix=" mV")
        self.mv_min_spin.valueChanged.connect(self._judge_settings_changed)
        self.invert_check = QCheckBox("酒気で電圧が下がる（反転）", checked=c.invert)
        self.invert_check.toggled.connect(self._judge_settings_changed)
        form.addRow(self.invert_check)
        form.addRow("値 0 の電圧", self.mv_max_spin)
        form.addRow("値 1 の電圧", self.mv_min_spin)
        self.calibrate_btn = QPushButton("今の電圧を平常値（値 0）にする", clicked=self._calibrate_baseline)
        form.addRow(self.calibrate_btn)
        return box

    def _build_osc_group(self) -> QGroupBox:
        c = self.cfg
        box = QGroupBox("OSC 送信")
        form = QFormLayout(box)
        self.osc_check = QCheckBox("送信する", checked=c.osc_enabled)
        self.osc_check.toggled.connect(self._osc_settings_changed)
        form.addRow(self.osc_check)
        self.osc_host_edit = QLineEdit(c.osc_host)
        self.osc_host_edit.editingFinished.connect(self._osc_settings_changed)
        form.addRow("送信先", self.osc_host_edit)
        self.osc_port_spin = QSpinBox(minimum=1, maximum=65535, value=c.osc_port)
        self.osc_port_spin.valueChanged.connect(self._osc_settings_changed)
        form.addRow("ポート", self.osc_port_spin)
        self.osc_label = QLabel(wordWrap=True)
        form.addRow(self.osc_label)
        self._update_osc_label()
        return box

    def _build_record_group(self) -> QGroupBox:
        box = QGroupBox("記録")
        layout = QVBoxLayout(box)
        row = QHBoxLayout()
        self.record_dir_edit = QLineEdit(self.cfg.record_dir)
        row.addWidget(self.record_dir_edit)
        row.addWidget(QPushButton("…", maximumWidth=32, clicked=self._choose_record_dir))
        layout.addLayout(row)
        row = QHBoxLayout()
        self.record_btn = QPushButton("● 記録開始", clicked=self._toggle_record)
        row.addWidget(self.record_btn)
        row.addWidget(QPushButton("グラフを PNG 保存", clicked=self._save_png))
        layout.addLayout(row)
        self.record_label = QLabel("記録していません", wordWrap=True)
        layout.addWidget(self.record_label)
        return box

    def _build_device_group(self) -> QGroupBox:
        box = QGroupBox("デバイス")
        form = QFormLayout(box)
        row = QHBoxLayout()
        self.rate_spin = QSpinBox(minimum=1, maximum=100, value=20, suffix=" Hz")
        row.addWidget(self.rate_spin)
        row.addWidget(QPushButton("設定", clicked=self._send_rate))
        form.addRow("送信周期", row)
        form.addRow(QPushButton("PING（応答確認）", clicked=lambda: self._send(command_ping())))
        return box

    # ------------------------------------------------------------- 接続

    def _refresh_ports(self) -> None:
        current = self.port_combo.currentData() or self.cfg.serial_port
        self.port_combo.clear()
        ports = available_ports()
        for p in ports:
            self.port_combo.addItem(p.label, p.device)
        if not ports:
            self.port_combo.addItem("（ポートがありません）", None)
        index = self.port_combo.findData(current)
        if index < 0 and ports and ports[0].is_m5:
            index = 0
        if index >= 0:
            self.port_combo.setCurrentIndex(index)

    def _toggle_connect(self) -> None:
        if self.worker is not None:
            self._disconnect()
            return
        port = self.port_combo.currentData()
        if not port:
            QMessageBox.warning(self, "接続", "シリアルポートを選んでください。")
            return
        worker = SerialWorker(port, self.cfg.baudrate)
        try:
            worker.open()
        except (SerialException, OSError) as e:
            QMessageBox.warning(self, "接続できません", f"{port} を開けませんでした。\n\n{e}")
            return
        worker.sample_received.connect(self._on_sample)
        worker.info_received.connect(self._on_info)
        worker.error.connect(self._on_error)
        worker.closed.connect(self._on_worker_closed)
        worker.start()
        self.worker = worker
        self.cfg.serial_port = port
        self._start_source("serial")
        self._log(f"{port} に接続しました")
        self._send(command_ping())

    def _disconnect(self) -> None:
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.stop()
            self._log("切断しました")
        self._stop_source()

    def _on_worker_closed(self) -> None:
        # ケーブルが抜けた等で受信スレッドが終わった
        if self.worker is not None and self.sender() is self.worker:
            self.worker = None
            self._log("接続が切れました")
            self._stop_source()

    def _toggle_demo(self, on: bool) -> None:
        if on:
            if self.worker is not None:
                self._disconnect()
            self.demo_t0 = time.monotonic()
            self._start_source("demo")
            self.demo_timer.start()
            self._log("デモモードを開始しました（ダミー値）")
        elif self.source == "demo":
            self.demo_timer.stop()
            self._stop_source()
            self._log("デモモードを終了しました")

    def _start_source(self, source: str) -> None:
        self.source = source
        self.last_sample = None
        self.last_sample_time = None
        self.times.clear()
        self.values.clear()
        self.mvs.clear()
        self._set_controls_enabled()
        self._set_osc_status("warmup")
        self._update_conn_label()

    def _stop_source(self) -> None:
        self.source = "none"
        self.last_sample = None
        self.last_sample_time = None
        self._emit_event(self.detector.reset())
        self._set_controls_enabled()
        self._set_osc_status(STATUS_DISCONNECTED)
        self.status_label.setText("状態: 未接続")
        self._update_conn_label()
        self._update_judgment()

    def _set_controls_enabled(self) -> None:
        serial_on = self.source == "serial"
        demo_on = self.source == "demo"
        self.connect_btn.setText("切断" if serial_on else "接続")
        self.connect_btn.setEnabled(not demo_on)
        self.port_combo.setEnabled(self.source == "none")
        self.refresh_btn.setEnabled(self.source == "none")
        self.demo_check.blockSignals(True)
        self.demo_check.setChecked(demo_on)
        self.demo_check.blockSignals(False)
        self.demo_check.setEnabled(not serial_on)

    def _send(self, data: bytes) -> None:
        if self.worker is None:
            self._log("デバイスに接続していません")
            return
        if self.worker.send(data):
            self._log(f"> {data.decode().strip()}")

    def _send_rate(self) -> None:
        self._send(command_rate(self.rate_spin.value()))

    def _demo_tick(self) -> None:
        self._on_sample(self.demo_gen.sample_at(time.monotonic() - self.demo_t0))

    # ------------------------------------------------------------- 受信

    def _on_sample(self, sample: Sample) -> None:
        now = time.monotonic()
        c = self.cfg
        value = normalize(sample.mv, c.mv_min, c.mv_max, c.invert)
        event = self.detector.update(value, now, active=sample.ready)

        self.times.append(now - self.t0)
        self.values.append(value)
        self.mvs.append(sample.mv)
        self.last_sample = sample
        self.last_sample_time = now

        self.value_label.setText(f"{value:.2f}")
        self.mv_label.setText(f"電圧: {sample.mv} mV")
        self.raw_label.setText(f"ADC: {sample.raw}")
        self.status_label.setText("状態: 計測中" if sample.ready else "状態: 予熱中")

        self.osc.send_sample(value, sample.raw, self.detector.drunk)
        self._set_osc_status(sample.status)
        self._emit_event(event)
        self._update_judgment()
        self._update_conn_label()

        if self.recorder.recording:
            self.recorder.write(sample.device_ms, sample.raw, sample.mv, value, c.threshold, self.detector.drunk, sample.status)

    def _on_info(self, text: str) -> None:
        self._log(f"< #{text}")

    def _on_error(self, message: str) -> None:
        self._log(message)
        self.statusBar().showMessage(message, 8000)

    def _emit_event(self, event: str | None) -> None:
        if event is None:
            return
        self.osc.send_event(event)
        self._log("判定: 酒気帯び" if event == DRUNK_ON else "判定: 正常に戻りました")

    def _set_osc_status(self, status: str) -> None:
        if status != self.osc_status:
            self.osc_status = status
            self.osc.send_state(self.cfg.threshold, status)

    def _watchdog(self) -> None:
        if self.source != "none":
            stale = self.last_sample_time is None or time.monotonic() - self.last_sample_time > self.cfg.no_data_timeout_s
            if stale:
                self._emit_event(self.detector.reset())
                self._set_osc_status(STATUS_DISCONNECTED)
                self._update_judgment()
        self.osc.send_state(self.cfg.threshold, self.osc_status)
        self._update_conn_label()
        self._update_osc_label()
        if self.recorder.recording:
            self.record_label.setText(f"記録中: {self.recorder.path.name}（{self.recorder.rows} 行）")

    # ------------------------------------------------------------- 表示

    def _receiving(self) -> bool:
        return (
            self.last_sample_time is not None
            and time.monotonic() - self.last_sample_time <= self.cfg.no_data_timeout_s
        )

    def _update_conn_label(self) -> None:
        if self.source == "none":
            text, color = "○ 未接続", COLOR_IDLE
        elif self._receiving():
            text, color = ("● 受信中（デモ）" if self.source == "demo" else "● 受信中"), COLOR_OK
        else:
            text, color = "○ 無通信", COLOR_DRUNK
        self.conn_label.setText(text)
        self.conn_label.setStyleSheet(f"color: {color};")

    def _update_judgment(self) -> None:
        if self.detector.drunk:
            text, color = "酒気帯び", COLOR_DRUNK
        elif self.source == "none" or not self._receiving():
            text, color = "判定停止（未接続）", COLOR_IDLE
        elif self.last_sample is not None and not self.last_sample.ready:
            text, color = "判定停止（予熱中）", COLOR_IDLE
        else:
            text, color = "正常", COLOR_OK
        self.judge_label.setText(text)
        self.judge_label.setStyleSheet(f"background: {color}; color: white; border-radius: 8px; padding: 6px;")

    def _update_osc_label(self) -> None:
        if not self.osc.enabled:
            self.osc_label.setText("送信していません")
        elif self.osc.last_error:
            self.osc_label.setText(f"エラー: {self.osc.last_error}")
        else:
            self.osc_label.setText(f"送信先 {self.osc.host}:{self.osc.port}")

    def _mv_mode(self) -> bool:
        return self.axis_combo.currentIndex() == 1

    def _value_to_axis(self, value: float) -> float:
        if not self._mv_mode():
            return value
        c = self.cfg
        span = c.mv_max - c.mv_min
        return c.mv_max - value * span if c.invert else c.mv_min + value * span

    def _axis_to_value(self, y: float) -> float:
        if not self._mv_mode():
            return y
        c = self.cfg
        return normalize(y, c.mv_min, c.mv_max, c.invert)

    def _update_plot(self) -> None:
        window = self.window_group.checkedId()
        now = time.monotonic() - self.t0
        if self.times:
            t = np.fromiter(self.times, float, len(self.times)) - now
            y = np.fromiter(self.mvs if self._mv_mode() else self.values, float, len(self.times))
            self.curve.setData(t, y)
        else:
            self.curve.setData([], [])
        self.plot.setXRange(-window, 0, padding=0)
        if self._mv_mode():
            c = self.cfg
            low, high = sorted((c.mv_min, c.mv_max))
            visible = [m for tt, m in zip(reversed(self.times), reversed(self.mvs)) if now - tt <= window]
            if visible:
                low, high = min(low, min(visible)), max(high, max(visible))
            margin = max(20.0, (high - low) * 0.05)
            self.plot.setYRange(low - margin, high + margin, padding=0)
        else:
            self.plot.setYRange(-0.02, 1.05, padding=0)

    def _apply_threshold_lines(self) -> None:
        self._updating_threshold = True
        self.threshold_line.setValue(self._value_to_axis(self.cfg.threshold))
        self.release_line.setValue(self._value_to_axis(self.detector.release_threshold))
        self.threshold_line.label.setFormat(f"閾値 {self.cfg.threshold:.2f}")
        self._updating_threshold = False

    def _log(self, text: str) -> None:
        self.log.appendPlainText(f"{datetime.now():%H:%M:%S}  {text}")

    # ------------------------------------------------------------- 設定変更

    def _judge_settings_changed(self) -> None:
        c = self.cfg
        c.threshold = self.threshold_spin.value()
        c.hysteresis = self.hysteresis_spin.value()
        c.hold_seconds = self.hold_spin.value()
        c.mv_min = self.mv_min_spin.value()
        c.mv_max = self.mv_max_spin.value()
        c.invert = self.invert_check.isChecked()
        self.detector.threshold = c.threshold
        self.detector.hysteresis = c.hysteresis
        self.detector.hold_seconds = c.hold_seconds
        self._apply_threshold_lines()
        self.osc.send_state(c.threshold, self.osc_status)

    def _threshold_line_moved(self) -> None:
        if self._updating_threshold:
            return
        value = round(min(1.0, max(0.0, self._axis_to_value(self.threshold_line.value()))), 2)
        self.threshold_spin.setValue(value)

    def _calibrate_baseline(self) -> None:
        recent = [m for t, m in zip(reversed(self.times), reversed(self.mvs)) if self.times[-1] - t <= 2.0] if self.times else []
        if not recent:
            QMessageBox.information(self, "平常値", "データを受信していません。")
            return
        baseline = int(round(statistics.median(recent)))
        if self.invert_check.isChecked():
            self.mv_max_spin.setValue(baseline)
        else:
            self.mv_min_spin.setValue(baseline)
        self._log(f"平常値を {baseline} mV に設定しました（直近 2 秒の中央値）")

    def _window_changed(self, seconds: int) -> None:
        self.cfg.graph_window_s = seconds

    def _axis_changed(self) -> None:
        self._apply_threshold_lines()
        self._update_plot()

    def _osc_settings_changed(self) -> None:
        c = self.cfg
        c.osc_enabled = self.osc_check.isChecked()
        c.osc_host = self.osc_host_edit.text().strip() or "127.0.0.1"
        c.osc_port = self.osc_port_spin.value()
        self.osc.configure(c.osc_host, c.osc_port, c.osc_enabled)
        self._update_osc_label()

    # ------------------------------------------------------------- 記録

    def _record_dir(self) -> Path:
        self.cfg.record_dir = self.record_dir_edit.text().strip() or "records"
        path = Path(self.cfg.record_dir)
        return path if path.is_absolute() else self.config_path.parent / path

    def _choose_record_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "保存先", str(self._record_dir()))
        if path:
            self.record_dir_edit.setText(path)

    def _toggle_record(self) -> None:
        if self.recorder.recording:
            path = self.recorder.stop()
            self.record_btn.setText("● 記録開始")
            self.record_label.setText(f"保存しました: {path}")
            self._log(f"記録を停止しました: {path.name}（{self.recorder.rows} 行）")
            return
        try:
            path = self.recorder.start(self._record_dir())
        except OSError as e:
            QMessageBox.warning(self, "記録", f"記録ファイルを作れませんでした。\n\n{e}")
            return
        self.record_btn.setText("■ 停止")
        self.record_label.setText(f"記録中: {path.name}")
        self._log(f"記録を開始しました: {path}")

    def _save_png(self) -> None:
        directory = self._record_dir()
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "PNG 保存", str(e))
            return
        path = directory / f"alcohol_{datetime.now():%Y%m%d_%H%M%S}.png"
        if self.plot.grab().save(str(path)):
            self._log(f"グラフを保存しました: {path}")
        else:
            QMessageBox.warning(self, "PNG 保存", f"保存できませんでした: {path}")

    # ------------------------------------------------------------- 終了

    def closeEvent(self, event: QCloseEvent) -> None:
        self.plot_timer.stop()
        self.watchdog_timer.stop()
        self.demo_timer.stop()
        if self.recorder.recording:
            self.recorder.stop()
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.osc.send_state(self.cfg.threshold, STATUS_DISCONNECTED)
        self._record_dir()
        try:
            cfg.save(self.cfg, self.config_path)
        except OSError:
            pass
        super().closeEvent(event)
