"""Export lại các IP còn thiếu trên BigQuery (đã được bổ sung trong MongoDB) ra file JSONL delta.

Output: data/processed/ip_location_delta.jsonl — upload lên GCS để Cloud Function nạp vào BigQuery.
Chạy: python -m src.export.export_ip_location_delta
"""
import json

from google.cloud import bigquery
from pymongo import MongoClient

from src.config import GCP_PROJECT_ID, MONGO_URI, PROCESSED_DATA_DIR, bq_table

OUTPUT_JSONL = PROCESSED_DATA_DIR / "ip_location_delta.jsonl"


def get_missing_ips_from_bigquery():
    """Lấy danh sách IP có trong raw_summary nhưng chưa có trong raw_ip_location."""
    client = bigquery.Client(project=GCP_PROJECT_ID)
    query = f"""
        SELECT DISTINCT s.ip
        FROM `{bq_table("raw_summary")}` s
        LEFT JOIN `{bq_table("raw_ip_location")}` l
          ON l.ip = s.ip
        WHERE l.ip IS NULL AND s.ip IS NOT NULL
    """
    return set(row["ip"] for row in client.query(query).result())


def main():
    print("Đang lấy danh sách IP còn thiếu từ BigQuery...")
    missing_ips = get_missing_ips_from_bigquery()
    print(f"Số IP cần export: {len(missing_ips):,}")

    mongo_client = MongoClient(MONGO_URI)
    db = mongo_client.get_database()
    ip_location = db["ip_location"]

    print("Đang truy vấn dữ liệu đã bổ sung từ MongoDB...")
    cursor = ip_location.find(
        {"ip": {"$in": list(missing_ips)}},
        {"_id": 0, "ip": 1, "country_code": 1, "country_name": 1, "region_name": 1, "city_name": 1}
    )

    count = 0
    with open(OUTPUT_JSONL, "w", encoding="utf-8") as f:
        for doc in cursor:
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")
            count += 1

    print(f"Đã ghi {count:,} dòng vào {OUTPUT_JSONL}")
    mongo_client.close()


if __name__ == "__main__":
    main()
