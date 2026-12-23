import json
from types import SimpleNamespace

from bson import ObjectId

from src.ingestion import fix_missing_ip_location as job


class FakeCollection:
    def __init__(self, docs):
        self.docs = docs

    def find(self, *_):
        return iter(self.docs)

    def aggregate(self, *_, **__):
        return iter({"_id": ip} for ip in {d["ip"] for d in self.docs})

    def insert_many(self, docs):
        for doc in docs:
            doc["_id"] = ObjectId()  # pymongo cũng gắn _id thẳng vào dict được truyền vào
            self.docs.append(doc)


def test_only_missing_ips_are_added_and_written_to_jsonl(monkeypatch, tmp_path):
    db = {"summary": FakeCollection([{"ip": "192.0.2.1"}, {"ip": "192.0.2.2"}, {"ip": ""}]),
          "ip_location": FakeCollection([{"ip": "192.0.2.1"}])}
    record = SimpleNamespace(country_short="DE", country_long="Germany", region="Bayern", city="Munich")
    monkeypatch.setattr(job, "MongoClient", lambda _: SimpleNamespace(get_database=lambda: db, close=lambda: None))
    monkeypatch.setattr(job.IP2Location, "IP2Location", lambda _: SimpleNamespace(get_all=lambda ip: record))
    monkeypatch.setattr(job, "OUTPUT_JSONL", tmp_path / "delta.jsonl")

    job.main()

    rows = [json.loads(line) for line in (tmp_path / "delta.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows == [{"ip": "192.0.2.2", "country_code": "DE", "country_name": "Germany",
                     "region_name": "Bayern", "city_name": "Munich"}]
    assert [d["ip"] for d in db["ip_location"].docs] == ["192.0.2.1", "192.0.2.2"]
