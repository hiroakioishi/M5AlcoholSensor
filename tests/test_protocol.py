import pytest

from m5alcohol.protocol import InfoMessage, Sample, command_heater, command_ping, command_rate, parse_line


def test_parse_data_line():
    assert parse_line("D,123450,2070,2500,ready\n") == Sample(123450, 2070, 2500, "ready")


def test_parse_data_line_with_crlf_and_warmup():
    s = parse_line("D,10,0,0,warmup\r\n")
    assert s == Sample(10, 0, 0, "warmup")
    assert not s.ready


def test_parse_info_lines():
    assert parse_line("#HELLO M5AlcoholSensor 0.3.0") == InfoMessage("HELLO M5AlcoholSensor 0.3.0")
    err = parse_line("#ERR heater control disabled")
    assert isinstance(err, InfoMessage) and err.is_error
    assert not parse_line("#OK PING").is_error


@pytest.mark.parametrize(
    "line",
    [
        "",
        "   ",
        "ESP-ROM:esp32c6-20220919",  # ブートログ
        "D,1,2,3",  # フィールド不足
        "D,1,2,3,ready,extra",  # フィールド過多
        "D,a,2,3,ready",  # 数値でない
        "D,1,2,3,unknown",  # 不明なステータス
        "D,1,5000,3,ready",  # ADC 範囲外
        "D,-1,2,3,ready",  # 負の時刻
        "X,1,2,3,ready",
    ],
)
def test_parse_ignores_invalid_lines(line):
    assert parse_line(line) is None


def test_commands():
    assert command_ping() == b"PING\n"
    assert command_rate(20) == b"RATE 20\n"
    assert command_heater(True) == b"HEATER 1\n"
    assert command_heater(False) == b"HEATER 0\n"
    with pytest.raises(ValueError):
        command_rate(0)
    with pytest.raises(ValueError):
        command_rate(101)
