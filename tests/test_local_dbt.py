"""Bản dbt local: chạy thẳng macro parse_price trên DuckDB và kiểm tra bộ tạo event mẫu."""
import duckdb
import pytest
from helpers import ROOT, load_module
from jinja2 import Environment

local_data = load_module("ecommerce_dbt_local/scripts/local_data.py")


@pytest.fixture(scope="module")
def parse_price():
    source = (ROOT / "ecommerce_dbt_local/macros/parse_price.sql").read_text(encoding="utf-8")
    expression = Environment().from_string(source).module.parse_price("p")
    con = duckdb.connect()
    return lambda price: con.execute(f"select {expression} from (select ?::varchar as p)", [price]).fetchone()[0]


@pytest.mark.parametrize("raw, expected", [
    ("150", 150.0),
    ("1,094.00", 1094.0),       # Mỹ
    ("2.962,00", 2962.0),       # châu Âu
    ("1.185", 1185.0),          # đúng 3 chữ số cuối: dấu ngăn nghìn
    ("12,5", 12.5),
    ("1'321.00", 1321.0),       # Thụy Sĩ, dấu nháy thẳng
    ("1\u2019321.00", 1321.0),  # Thụy Sĩ, dấu nháy cong
    ("61\u066b00", 61.0),       # dấu thập phân Ả Rập
    ("", None),
    (None, None),
    ("abc", None),
])
def test_parse_price(parse_price, raw, expected):
    assert parse_price(raw) == expected


def test_sample_events_are_reproducible_and_use_bundled_reference_data(monkeypatch, tmp_path):
    monkeypatch.setattr(local_data, "OUT", tmp_path)
    monkeypatch.setattr(local_data, "ROOT", tmp_path)
    events = list(local_data.sample_rows(n_orders=200))
    assert events == list(local_data.sample_rows(n_orders=200))
    assert len({e["event_id"] for e in events}) == len(events)
    assert len({e["order_id"] for e in events}) == 200
    assert all(e["email_address"].endswith("@example.com") for e in events)


def test_real_data_never_falls_back_to_bundled_reference_data(monkeypatch, tmp_path):
    monkeypatch.setattr(local_data, "OUT", tmp_path)
    monkeypatch.setattr(local_data, "ROOT", tmp_path)
    with pytest.raises(SystemExit):
        local_data.find("products_raw.jsonl")
