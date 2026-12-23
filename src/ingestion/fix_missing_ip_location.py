"""Bổ sung vị trí địa lý cho các IP còn thiếu trong `ip_location` (chạy sau process_ip_locations).

Output: insert vào MongoDB + file JSONL delta để upload lên GCS (Cloud Function tự nạp vào BigQuery).
Chạy: python -m src.ingestion.fix_missing_ip_location
"""
import json

import IP2Location
from pymongo import MongoClient

from src.config import IP2LOCATION_BIN_PATH, MONGO_URI, PROCESSED_DATA_DIR

OUTPUT_JSONL = PROCESSED_DATA_DIR / "ip_location_delta.jsonl"
ERRORS_CSV = PROCESSED_DATA_DIR / "ip_location_delta_errors.csv"


def main():
    client = MongoClient(MONGO_URI)
    db = client.get_database()
    summary = db["summary"]
    ip_location = db["ip_location"]

    print("Đang lấy danh sách IP đã có trong ip_location...")
    existing_ips = set(doc["ip"] for doc in ip_location.find({}, {"ip": 1, "_id": 0}))
    print(f"Đã có: {len(existing_ips):,} IP")

    print("Đang lấy danh sách IP distinct từ summary (có thể mất chút thời gian)...")
    pipeline = [{"$group": {"_id": "$ip"}}]
    all_ips = set(
        doc["_id"] for doc in summary.aggregate(pipeline, allowDiskUse=True) if doc["_id"]
    )
    print(f"Tổng số IP distinct trong summary: {len(all_ips):,}")

    missing_ips = all_ips - existing_ips
    print(f"Số IP còn thiếu cần xử lý: {len(missing_ips):,}")

    if not missing_ips:
        print("Không có IP nào thiếu — không cần làm gì thêm.")
        return

    print("Đang load IP2Location database...")
    ip2loc = IP2Location.IP2Location(IP2LOCATION_BIN_PATH)

    results = []
    errors = []
    for ip in missing_ips:
        try:
            rec = ip2loc.get_all(ip)
            results.append({
                "ip": ip,
                "country_code": rec.country_short,
                "country_name": rec.country_long,
                "region_name": rec.region,
                "city_name": rec.city,
            })
        except Exception as e:
            errors.append({"ip": ip, "error": str(e)})
            continue

    print(f"Xử lý thành công: {len(results):,}, lỗi: {len(errors):,}")

    if errors:
        with open(ERRORS_CSV, "w", encoding="utf-8") as f:
            f.write("ip,error\n")
            for e in errors:
                f.write(f"{e['ip']},{e['error']}\n")
        print(f"Danh sách IP lỗi đã ghi vào {ERRORS_CSV}")

    # Ghi vào MongoDB (đồng bộ nguồn gốc)
    if results:
        # insert_many gắn thêm _id (ObjectId) vào dict được truyền vào, mà json.dumps bên dưới
        # không ghi được ObjectId -> đưa vào bản sao
        ip_location.insert_many([dict(r) for r in results])
        print(f"Đã thêm {len(results):,} document vào MongoDB collection 'ip_location'")

    # Ghi ra file JSONL để upload lên GCS -> Cloud Function tự động WRITE_APPEND vào BigQuery
    with open(OUTPUT_JSONL, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Đã ghi file {OUTPUT_JSONL} — upload file này lên GCS để tự động cập nhật BigQuery")

    client.close()


if __name__ == "__main__":
    main()
