import pytest
from helpers import load_module

from src.export.export_to_gcs import EXPORT_MAP

function = load_module("cloud_functions/gcs_to_bigquery/main.py")


@pytest.mark.parametrize("path, table", [
    ("raw/summary/summary_part_00001.jsonl", "raw_summary"),
    ("raw/ip_location/ip_location_delta.jsonl", "raw_ip_location"),
    ("raw/products/products_raw.jsonl", "raw_products"),
    ("raw/unknown/file.jsonl", None),
    ("backup/raw/summary/file.jsonl", None),
])
def test_resolve_table(path, table):
    assert function.resolve_table(path) == table


def test_every_export_prefix_has_a_target_table():
    for collection, prefix in EXPORT_MAP.items():
        assert function.resolve_table(f"{prefix}{collection}_part_00001.jsonl") == f"raw_{collection}"
