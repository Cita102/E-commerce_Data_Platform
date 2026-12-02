"""Cấu hình dùng chung cho toàn bộ pipeline.

Mọi thông tin hạ tầng (connection string, GCP project, bucket...) được đọc từ
biến môi trường hoặc file `.env` ở thư mục gốc — không hard-code trong source.
Xem `.env.example` để biết danh sách biến cần khai báo.
"""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

# ------------------- ĐƯỜNG DẪN -------------------
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"              # dữ liệu đầu vào (vd: file IP2Location .BIN)
PROCESSED_DATA_DIR = DATA_DIR / "processed"  # output trung gian của các script
LOG_DIR = PROJECT_ROOT / "logs"
REPORT_DIR = PROJECT_ROOT / "docs" / "reports"

for _dir in (RAW_DATA_DIR, PROCESSED_DATA_DIR, LOG_DIR, REPORT_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# ------------------- MONGODB -------------------
MONGO_URI = os.getenv("MONGO_URI")

# ------------------- GOOGLE CLOUD -------------------
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID")
BQ_RAW_DATASET = os.getenv("BQ_RAW_DATASET", "raw_ecommerce")
GCS_BUCKET = os.getenv("GCS_BUCKET")

# ------------------- IP2LOCATION -------------------
IP2LOCATION_BIN_PATH = os.getenv(
    "IP2LOCATION_BIN_PATH", str(RAW_DATA_DIR / "IP-COUNTRY-REGION-CITY.BIN")
)


def bq_table(table_name: str) -> str:
    """Trả về table id đầy đủ `project.dataset.table` của raw layer."""
    return f"{GCP_PROJECT_ID}.{BQ_RAW_DATASET}.{table_name}"


def get_logger(name: str, log_file: str | None = None) -> logging.Logger:
    """Logger ghi đồng thời ra console và (tùy chọn) file trong thư mục logs/."""
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(LOG_DIR / log_file, encoding="utf-8"))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=handlers,
    )
    return logging.getLogger(name)
