# E-commerce Data Platform

End-to-end data pipeline cho dữ liệu hành vi người dùng của một website thương mại điện tử: thu thập dữ liệu thô từ MongoDB, làm giàu (vị trí địa lý theo IP, thông tin sản phẩm), đưa lên Data Lake (GCS) → Data Warehouse (BigQuery), và mô hình hóa thành star schema bằng dbt phục vụ báo cáo trên Looker Studio.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-7.0-47A248?logo=mongodb&logoColor=white)
![GCP](https://img.shields.io/badge/Google_Cloud-GCS_|_BigQuery_|_Cloud_Functions-4285F4?logo=googlecloud&logoColor=white)
![dbt](https://img.shields.io/badge/dbt-BigQuery-FF694B?logo=dbt&logoColor=white)

---

## Mục lục

1. [Kiến trúc](#1-kiến-trúc)
2. [Công nghệ sử dụng](#2-công-nghệ-sử-dụng)
3. [Cấu trúc thư mục](#3-cấu-trúc-thư-mục)
4. [Cài đặt](#4-cài-đặt)
5. [Chạy pipeline](#5-chạy-pipeline)
6. [Chi tiết từng giai đoạn](#6-chi-tiết-từng-giai-đoạn)
7. [Kết quả](#7-kết-quả)
8. [Vấn đề gặp phải & cách xử lý](#8-vấn-đề-gặp-phải--cách-xử-lý)
9. [Giới hạn đã biết](#9-giới-hạn-đã-biết)

---

## 1. Kiến trúc

```
┌──────────────────────┐      ┌────────────────────────────────────────────┐
│   MongoDB (GCP VM)   │      │  Python (src/)                             │
│   db: countly        │─────▶│  • ingestion: IP → location, crawl product │
│   • summary          │      │  • export   : MongoDB → GCS (batch JSONL)  │
│   • ip_location      │      │  • quality  : schema discovery, profiling  │
└──────────────────────┘      └───────────────────────┬────────────────────┘
                                                      │ upload *.jsonl
                                                      ▼
                              ┌────────────────────────────────────────────┐
                              │  GCS bucket  (Data Lake)                   │
                              │  raw/summary/ · raw/ip_location/ ·         │
                              │  raw/products/                             │
                              └───────────────────────┬────────────────────┘
                                                      │ object.finalized event
                                                      ▼
                              ┌────────────────────────────────────────────┐
                              │  Cloud Function Gen 2: gcs_to_bigquery     │
                              └───────────────────────┬────────────────────┘
                                                      │ load job (WRITE_APPEND)
                                                      ▼
                              ┌────────────────────────────────────────────┐
                              │  BigQuery                                  │
                              │  raw_ecommerce ─▶ ecommerce_stg            │
                              │               ─▶ ecommerce_core (star)     │
                              │               ─▶ ecommerce_mart            │
                              │        (dbt: ecommerce_dbt/)               │
                              └───────────────────────┬────────────────────┘
                                                      ▼
                                              Looker Studio
```

## 2. Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| Nguồn dữ liệu | MongoDB 7.0 trên GCP Compute Engine (`e2-standard-4`, Ubuntu 22.04) |
| Xử lý / thu thập | Python 3.10+, PyMongo, IP2Location, Playwright |
| Data Lake | Google Cloud Storage |
| Tự động hóa nạp dữ liệu | Cloud Functions Gen 2 (Eventarc trigger) |
| Data Warehouse | BigQuery (`asia-southeast1`) |
| Transformation | dbt-bigquery, dbt_utils, dbt_expectations |
| Visualization | Looker Studio |

## 3. Cấu trúc thư mục

```
E-commerce_Data_Platform/
├── README.md
├── requirements.txt                    # Python dependencies
├── .env.example                        # mẫu biến môi trường (copy thành .env)
├── .gitignore
│
├── src/                                # Source code Python của pipeline
│   ├── config.py                       # cấu hình chung: đọc .env, đường dẫn, logger
│   ├── ingestion/                      # Giai đoạn 1 — thu thập & làm giàu dữ liệu
│   │   ├── process_ip_locations.py     #   tra cứu vị trí địa lý cho IP (IP2Location)
│   │   ├── fix_missing_ip_location.py  #   bổ sung các IP còn thiếu
│   │   ├── extract_product_urls.py     #   trích xuất product_id + URL cần crawl
│   │   └── crawl_products.py           #   crawl thông tin sản phẩm (Playwright)
│   ├── export/                         # Giai đoạn 2 — đưa dữ liệu lên cloud
│   │   ├── export_to_gcs.py            #   MongoDB → GCS theo batch JSONL
│   │   └── export_ip_location_delta.py #   export phần IP bổ sung (delta)
│   └── quality/                        # Kiểm tra & profiling dữ liệu
│       ├── schema_discovery.py         #   khám phá schema MongoDB theo event type
│       └── bigquery_data_profiling.py  #   profiling raw layer trên BigQuery
│
├── cloud_functions/
│   └── gcs_to_bigquery/                # Cloud Function: GCS → BigQuery tự động
│       ├── main.py
│       └── requirements.txt
│
├── config/
│   └── bigquery_schemas/               # schema thủ công cho `bq load`
│       ├── raw_summary.json
│       └── raw_products.json
│
├── ecommerce_dbt/                      # Giai đoạn 3 — dbt project (staging → core → mart)
│   ├── models/{staging,core,mart}/
│   ├── macros/ · seeds/ · tests/ · snapshots/ · analyses/
│   ├── dbt_project.yml
│   ├── profiles.yml.example
│   └── README.md
│
├── docs/
│   └── reports/                        # báo cáo sinh tự động bởi src/quality/
│       ├── schema_discovery_report.md
│       └── bigquery_data_profiling_report.md
│
├── data/                               # dữ liệu local (không commit, chỉ giữ cấu trúc)
│   ├── raw/                            #   input: file IP2Location .BIN, ...
│   └── processed/                      #   output trung gian: CSV/JSONL
└── logs/                               # log khi chạy script (tự tạo, không commit)
```

## 4. Cài đặt

**Yêu cầu:** Python 3.10+, Google Cloud SDK (`gcloud`, `bq`), quyền truy cập MongoDB và GCP project.

```bash
git clone https://github.com/Cita102/E-commerce_Data_Platform.git
cd E-commerce_Data_Platform

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium            # chỉ cần trên máy chạy crawler

cp .env.example .env                   # điền MONGO_URI, GCP_PROJECT_ID, GCS_BUCKET, ...
gcloud auth application-default login  # xác thực GCP (không dùng service account key)
```

Đặt file IP2Location (`IP-COUNTRY-REGION-CITY.BIN`) vào `data/raw/`, hoặc khai báo đường dẫn khác qua biến `IP2LOCATION_BIN_PATH`.

### Biến môi trường

| Biến | Mô tả | Mặc định |
|---|---|---|
| `MONGO_URI` | Connection string MongoDB | — |
| `GCP_PROJECT_ID` | GCP project chứa GCS/BigQuery | — |
| `GCS_BUCKET` | Bucket raw data | — |
| `BQ_RAW_DATASET` | Dataset raw layer trên BigQuery | `raw_ecommerce` |
| `IP2LOCATION_BIN_PATH` | Đường dẫn file IP2Location `.BIN` | `data/raw/IP-COUNTRY-REGION-CITY.BIN` |

## 5. Chạy pipeline

Tất cả script được chạy từ **thư mục gốc** của repo dưới dạng module (`python -m ...`).

```bash
# --- Giai đoạn 1: Ingestion (VM) ---
python -m src.quality.schema_discovery            # khám phá schema → docs/reports/
python -m src.ingestion.process_ip_locations      # IP → location (MongoDB + CSV)
python -m src.ingestion.fix_missing_ip_location   # bổ sung IP còn thiếu
python -m src.ingestion.extract_product_urls      # danh sách sản phẩm cần crawl

# --- Crawl sản phẩm (máy LOCAL, xem mục 6.3) ---
python -m src.ingestion.crawl_products --limit 20 # chạy thử
python -m src.ingestion.crawl_products            # chạy toàn bộ (tự resume nếu gián đoạn)

# --- Giai đoạn 2: Export lên GCS (VM) ---
python -m src.export.export_to_gcs
python -m src.export.export_ip_location_delta

# --- Kiểm tra raw layer trên BigQuery ---
python -m src.quality.bigquery_data_profiling     # → docs/reports/

# --- Giai đoạn 3: Transformation ---
cd ecommerce_dbt && dbt deps && dbt seed && dbt build
```

## 6. Chi tiết từng giai đoạn

### 6.1. Setup VM & MongoDB

- VM `e2-standard-4` (4 vCPU, 16 GB RAM), Ubuntu 22.04 LTS, boot disk 60 GB, region `asia-southeast1`.
- MongoDB 7.0 Community, bật `security.authorization`.
- **Bảo mật:** firewall rule chỉ mở TCP 27017 cho IP cá nhân (`/32`), không mở `0.0.0.0/0`.

Dữ liệu nguồn là MongoDB dump (~5.2 GB nén, ~32 GB sau giải nén), chuyển trực tiếp lên VM bằng `gcloud compute scp` rồi khôi phục:

```bash
mongorestore --uri="mongodb://<user>:<password>@localhost:27017" \
  --nsInclude="countly.summary" \
  --numInsertionWorkersPerCollection=4 \
  ~/dump
```

### 6.2. Data Dictionary — `countly.summary`

| Field | Type | Mô tả |
|---|---|---|
| `time_stamp` | Int (Unix epoch) | Thời điểm sự kiện |
| `ip` | String | IP người dùng |
| `user_id_db`, `device_id` | String | Định danh người dùng / thiết bị |
| `collection` | String | Loại sự kiện (27 giá trị) |
| `current_url`, `referrer_url` | String | URL trang — dùng làm input crawl sản phẩm |
| `product_id`, `viewing_product_id` | String | Khóa sản phẩm |
| `email_address` | String | ⚠️ PII — cần masking ở tầng transform |
| `option`, `cart_products` | Array / Object | Tùy chọn sản phẩm, giỏ hàng (cấu trúc đa hình) |

Top 5 `collection`: `view_listing_page` (11.2M), `view_product_detail` (10.9M), `select_product_option` (8.8M), `select_product_option_quality` (2.2M), `view_static_page` (1.45M). Chi tiết đầy đủ: [`docs/reports/schema_discovery_report.md`](docs/reports/schema_discovery_report.md).

### 6.3. Làm giàu dữ liệu

**IP → Location** (`src/ingestion/process_ip_locations.py`)
- Dùng thư viện `IP2Location` với file `.BIN` local (không gọi API ngoài).
- Đọc IP distinct bằng cursor, ghi MongoDB theo batch 10,000 để tránh tràn RAM.

**Crawl thông tin sản phẩm** (`src/ingestion/extract_product_urls.py`, `src/ingestion/crawl_products.py`)
- Trích xuất `product_id` + URL bằng aggregation `$group` + `$first` → **19,417 product_id distinct**.
- Website dùng **Akamai Bot Manager** → `requests`/`cloudscraper` bị chặn 403, phải dùng **Playwright** (headless Chromium).
- Dùng URL dạng catalog (`https://<domain>/catalog/product/view/id/<product_id>`) thay cho URL gốc để tránh 404 do slug SEO lỗi thời.
- **Domain fallback:** nếu domain gốc không trả dữ liệu hợp lệ, thử thêm tối đa 4 domain phổ biến khác.
- Parse biến `react_data` nhúng trong HTML bằng thuật toán đếm ngoặc (JSON lồng sâu, không dùng regex được).
- Async, concurrency 25, có logging và cơ chế resume.
- **Chạy ở máy local** vì Akamai chặn dải IP datacenter của GCP.

### 6.4. Export MongoDB → GCS (`src/export/export_to_gcs.py`)

- Chạy trên VM (gần MongoDB, tránh tải 32 GB qua mạng cá nhân).
- Đọc cursor, ghi JSONL theo part 500,000 document, upload lên GCS ngay rồi xóa file tạm → không load toàn bộ 41M document vào RAM.

### 6.5. BigQuery raw layer

```bash
bq mk --dataset --location=asia-southeast1 ${GCP_PROJECT_ID}:raw_ecommerce

bq load --replace --source_format=NEWLINE_DELIMITED_JSON --ignore_unknown_values \
  ${GCP_PROJECT_ID}:raw_ecommerce.raw_summary \
  "gs://${GCS_BUCKET}/raw/summary/*.jsonl" config/bigquery_schemas/raw_summary.json

bq load --replace --source_format=NEWLINE_DELIMITED_JSON --autodetect \
  ${GCP_PROJECT_ID}:raw_ecommerce.raw_ip_location \
  "gs://${GCS_BUCKET}/raw/ip_location/*.jsonl"

bq load --replace --source_format=NEWLINE_DELIMITED_JSON --ignore_unknown_values \
  ${GCP_PROJECT_ID}:raw_ecommerce.raw_products \
  "gs://${GCS_BUCKET}/raw/products/*.jsonl" config/bigquery_schemas/raw_products.json
```

- `raw_summary` và `raw_products` dùng **schema thủ công**: field `option` đa hình (lưu dạng `JSON`), và autodetect từng suy luận sai `product_id` thành `INT64`, làm không join được với `raw_summary.product_id` (`STRING`).
- Luôn dùng `--replace` khi load lại: `bq load` mặc định `WRITE_APPEND`, chạy 2 lần sẽ nhân đôi dữ liệu mà không báo lỗi.

### 6.6. Cloud Function — tự động nạp GCS → BigQuery

`cloud_functions/gcs_to_bigquery/main.py` lắng nghe sự kiện `google.cloud.storage.object.v1.finalized`, xác định bảng đích theo prefix đường dẫn (`raw/summary/` → `raw_summary`, …) và chạy load job `WRITE_APPEND`.

```bash
cd cloud_functions/gcs_to_bigquery
gcloud functions deploy trigger-bigquery-load \
  --gen2 --runtime=python312 --region=asia-southeast1 \
  --source=. --entry-point=trigger_bigquery_load \
  --trigger-bucket=${GCS_BUCKET} --trigger-location=asia-southeast1 \
  --set-env-vars=GCP_PROJECT_ID=${GCP_PROJECT_ID},BQ_RAW_DATASET=raw_ecommerce \
  --memory=512MB --timeout=540s
```

**Test end-to-end:** upload file `.jsonl` mới → function tự kích hoạt → `COUNT(*)` trên BigQuery tăng đúng số dòng. ✅ PASS.

### 6.7. Data profiling (`src/quality/bigquery_data_profiling.py`)

Kiểm tra schema (`INFORMATION_SCHEMA.COLUMNS`), null/distinct count các field quan trọng, tính nhất quán kiểu dữ liệu và quan hệ logic giữa các bảng. Raw layer không enforce PK/FK — ràng buộc được kiểm tra bằng dbt tests ở tầng transform. Báo cáo: [`docs/reports/bigquery_data_profiling_report.md`](docs/reports/bigquery_data_profiling_report.md).

### 6.8. Transformation với dbt

Star schema gồm 6 dimension (`dim_date`, `dim_customer`, `dim_product`, `dim_location`, `dim_currency`, `dim_store`) và 2 fact (`fact_sales_order_detail`, `fact_exchange_rate`), cùng bảng `mart_sales_order_detail` cho BI. Model contract + `dbt_expectations` được áp dụng cho toàn bộ core layer.

Chi tiết: [`ecommerce_dbt/README.md`](ecommerce_dbt/README.md).

## 7. Kết quả

| Bảng (BigQuery) | Số dòng | Số file trên GCS |
|---|---|---|
| `raw_summary` | 41,432,473 | 83 |
| `raw_ip_location` | 3,239,628 | 7 (+ delta) |
| `raw_products` | 18,925 | 1 |

- Crawl thành công **18,925 / 19,417** sản phẩm, 0 `product_id` trùng lặp.
- dbt: toàn bộ data test PASS ở lần chạy gần nhất.

## 8. Vấn đề gặp phải & cách xử lý

| Vấn đề | Nguyên nhân | Cách giải quyết |
|---|---|---|
| `403 Insufficient Permission` khi `bq mk` | Service account của VM thiếu role BigQuery | Cấp role qua IAM |
| `Insufficient authentication scopes` | VM Access Scope bị giới hạn (khác IAM) | Stop VM → đổi Access Scope thành "Allow full access to all Cloud APIs" → Start lại |
| `storage.buckets.get denied` khi deploy Cloud Function | Eventarc / Pub/Sub service agent chưa được khởi tạo | `gcloud beta services identity create` + cấp role `eventarc.serviceAgent`, `pubsub.publisher` |
| `Service account key creation is disabled` | Org Policy chặn tạo SA key | Dùng `gcloud auth application-default login` |
| "Permission denied" khi enable API từ VM | Service account VM thiếu `Service Usage Admin` | Chạy `gcloud services enable` / `add-iam-policy-binding` từ máy local (tài khoản Owner) |
| Dữ liệu bị nhân đôi trên BigQuery | `bq load` mặc định `WRITE_APPEND` | Load lại với `--replace` |
| `product_id` bị suy luận thành `INT64` | `--autodetect` | Schema thủ công ép kiểu `STRING` |

## 9. Giới hạn đã biết

- **Tỷ giá tĩnh:** `fact_exchange_rate` dùng tỷ giá xấp xỉ từ seed, không phải tỷ giá lịch sử theo ngày.
- **SCD Type 2 chưa đầy đủ:** `dim_customer` đã có schema SCD2 nhưng hiện chỉ lưu snapshot hiện tại; cần triển khai `dbt snapshot`.
- **IP chưa tra được vị trí:** một phần nhỏ dòng trong fact có `location_key = -1` (unknown member).
- **PII:** `email_address` cần được masking/hash trước khi đưa ra tầng mart.
