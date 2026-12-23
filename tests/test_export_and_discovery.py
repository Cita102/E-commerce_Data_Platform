import datetime
import json

import pytest
from bson import ObjectId

from src.export.export_to_gcs import json_default
from src.quality.schema_discovery import infer_type, walk_document


def test_json_default_serializes_mongodb_types():
    doc = {"_id": ObjectId("5e8a1f3b2c4d5e6f7a8b9c0d"), "at": datetime.datetime(2020, 4, 1, 12, 30)}
    assert json.loads(json.dumps(doc, default=json_default)) == {
        "_id": "5e8a1f3b2c4d5e6f7a8b9c0d", "at": "2020-04-01T12:30:00"}


def test_json_default_rejects_unknown_types():
    with pytest.raises(TypeError):
        json_default(object())


def test_infer_type_does_not_confuse_bool_with_int():
    assert [infer_type(v) for v in (None, True, 1, 1.5, "a", [], {})] == [
        "null", "bool", "int", "float", "string", "array", "object"]


def test_walk_document_flattens_objects_and_arrays():
    fields = walk_document({"ip": "x", "option": [{"label": "alloy"}], "cart": {"price": 1.5}, "empty": []})
    assert fields == {
        "ip": {"string"}, "option": {"array"}, "option[]": {"object"}, "option[].label": {"string"},
        "cart": {"object"}, "cart.price": {"float"}, "empty": {"array"}}
