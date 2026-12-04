import csv
import json
from datetime import datetime

from m5alcohol import config as cfg
from m5alcohol.demo import DemoGenerator
from m5alcohol.detector import normalize
from m5alcohol.recorder import COLUMNS, CsvRecorder


def test_config_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    c = cfg.AppConfig(serial_port="COM16", threshold=0.42, invert=False, osc_port=9100)
    cfg.save(c, path)
    assert cfg.load(path) == c


def test_config_missing_or_broken_file(tmp_path):
    assert cfg.load(tmp_path / "none.json") == cfg.AppConfig()
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert cfg.load(broken) == cfg.AppConfig()


def test_config_ignores_unknown_and_bad_types(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"unknown": 1, "threshold": "abc", "osc_port": "9200", "invert": 1, "osc_host": 5}),
        encoding="utf-8",
    )
    c = cfg.load(path)
    assert c.threshold == cfg.AppConfig().threshold
    assert c.osc_port == 9200
    assert c.invert is True  # bool 以外は無視して既定値
    assert c.osc_host == "127.0.0.1"


def test_recorder_writes_csv(tmp_path):
    r = CsvRecorder()
    path = r.start(tmp_path / "records", now=datetime(2026, 12, 5, 10, 0, 0))
    assert path.name == "alcohol_20261205_100000.csv"
    r.write(1000, 2070, 840, 0.01, 0.5, False, "ready")
    r.write(1050, 1500, 655, 0.35, 0.5, True, "ready")
    assert r.stop() == path
    assert not r.recording

    with path.open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert tuple(rows[0]) == COLUMNS
    assert rows[1][2:] == ["1000", "2070", "840", "0.0100", "0.5000", "0", "ready"]
    assert rows[2][7] == "1"


def test_recorder_does_not_overwrite(tmp_path):
    now = datetime(2026, 12, 5, 10, 0, 0)
    r = CsvRecorder()
    first = r.start(tmp_path, now=now)
    r.stop()
    second = r.start(tmp_path, now=now)
    r.stop()
    assert first != second


def test_demo_generates_breath_dips():
    g = DemoGenerator(seed=1)
    assert g.sample_at(1.0).status == "warmup"
    assert g.sample_at(6.0).status == "ready"
    base = g.sample_at(10.0).mv
    breath = g.sample_at(12 + 2 + 1.5).mv  # 呼気のみの反応
    drunk = g.sample_at(36 + 2 + 1.5).mv  # 3 回目の強い反応
    assert 780 < base < 900
    assert breath < base - 100
    assert drunk < breath - 200
    c = cfg.AppConfig()
    assert normalize(breath, c.mv_min, c.mv_max, c.invert) < c.threshold
    assert normalize(drunk, c.mv_min, c.mv_max, c.invert) > c.threshold
