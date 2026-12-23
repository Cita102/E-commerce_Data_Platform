# E-commerce Data Platform

Pipeline batch đưa log hành vi người dùng của một website thương mại điện tử từ MongoDB lên GCS và BigQuery, làm giàu thêm vị trí theo IP và thông tin sản phẩm, rồi mô hình hóa thành star schema bằng dbt cho Looker Studio. Kết quả: **41.432.473 event**, **3.239.628 IP** và **18.925/19.417 sản phẩm** đã vào kho dữ liệu, phục vụ mô hình 6 dimension và 2 fact.

Muốn chạy thử mà không cần Google Cloud hay MongoDB: xem [Chạy thử trên máy](#chạy-thử-trên-máy).

## Kiến trúc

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

| Thành phần | Công nghệ |
|---|---|
| Nguồn dữ liệu | MongoDB 7.0 trên GCP Compute Engine (`e2-standard-4`, Ubuntu 22.04) |
| Xử lý / thu thập | Python 3.10+, PyMongo, IP2Location, Playwright |
| Data Lake | Google Cloud Storage |
| Tự động hóa nạp dữ liệu | Cloud Functions Gen 2 (Eventarc trigger) |
| Data Warehouse | BigQuery (`asia-southeast1`) |
| Transformation | dbt-bigquery, dbt_utils, dbt_expectations |
| Visualization | Looker Studio |

## Kết quả

| Bảng (BigQuery) | Số dòng | Số file trên GCS |
|---|---|---|
| `raw_summary` | 41,432,473 | 83 |
| `raw_ip_location` | 3,239,628 | 7 (+ delta) |
| `raw_products` | 18,925 | 1 |

- Crawl thành công **18,925 / 19,417** sản phẩm, 0 `product_id` trùng lặp.
- dbt: toàn bộ data test PASS ở lần chạy gần nhất.

## Hai bản dbt

Repo có hai project dbt cho cùng một bài toán:

| | `ecommerce_dbt/` | `ecommerce_dbt_local/` |
|---|---|---|
| Chạy trên | BigQuery | DuckDB, ngay trên máy |
| Vai trò | Bản chính của pipeline trên cloud, Looker Studio đọc từ đây | Bản dựng lại để kiểm tra logic, làm sau |
| Phạm vi | 6 dimension, 2 fact, model contract, dbt_expectations | Phần bán hàng; chưa có `dim_store`, `fact_exchange_rate`, contract |
| Quy tắc tính doanh thu | Quy tắc cũ | Đã sửa |

Khi chạy bản local trên dữ liệu thật và đối soát với quy tắc của bản BigQuery, mình phát hiện doanh thu cũ bị sai: một dòng hàng có số lượng 9.999, dòng không rõ tiền tệ bị tính như USD, giá kiểu Thụy Sĩ bị tính bằng 0, `kr` luôn bị hiểu là SEK, và quy tắc khử trùng xóa nhầm dòng hàng. **Các sửa lỗi này hiện chỉ có ở bản local, chưa chuyển sang bản BigQuery**, nên chưa nên dùng số doanh thu của bản BigQuery để báo cáo. Mức ảnh hưởng của từng lỗi và danh sách khác biệt: [`ecommerce_dbt_local/README.md`](ecommerce_dbt_local/README.md).

## Chạy thử trên máy

Cần Python 3.10 trở lên, không cần tài khoản cloud. Dữ liệu là event giả lập, sinh từ danh mục sản phẩm và IP giả lập có sẵn trong repo.

```bash
git clone https://github.com/Cita102/E-commerce_Data_Platform.git
cd E-commerce_Data_Platform

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r ecommerce_dbt_local/requirements.txt

cd ecommerce_dbt_local
python scripts/local_data.py sample
python scripts/local_data.py load --source sample --reset
dbt build
dbt show --select audit_dedupe_comparison   # so sánh quy tắc khử trùng cũ và mới
```

Sẽ có một cảnh báo `warn_missing_price_or_currency`: đó là chủ ý, dữ liệu mẫu có các đơn thiếu ký hiệu tiền tệ.

## Chạy pipeline đầy đủ

**Yêu cầu:** Python 3.10+, Google Cloud SDK (`gcloud`, `bq`), quyền truy cập MongoDB và GCP project.

```bash
pip install -r requirements.txt
playwright install chromium            # chỉ cần trên máy chạy crawler

cp .env.example .env                   # điền MONGO_URI, GCP_PROJECT_ID, GCS_BUCKET, ...
gcloud auth application-default login  # xác thực GCP, không dùng service account key
```

Đặt file IP2Location (`IP-COUNTRY-REGION-CITY.BIN`) vào `data/raw/`, hoặc khai báo đường dẫn khác qua `IP2LOCATION_BIN_PATH`.

| Biến | Mô tả | Mặc định |
|---|---|---|
| `MONGO_URI` | Connection string MongoDB | (bắt buộc) |
| `GCP_PROJECT_ID` | GCP project chứa GCS/BigQuery | (bắt buộc) |
| `GCS_BUCKET` | Bucket raw data | (bắt buộc) |
| `BQ_RAW_DATASET` | Dataset raw layer trên BigQuery | `raw_ecommerce` |
| `IP2LOCATION_BIN_PATH` | Đường dẫn file IP2Location `.BIN` | `data/raw/IP-COUNTRY-REGION-CITY.BIN` |

Tất cả script chạy từ **thư mục gốc** của repo dưới dạng module:

```bash
# Giai đoạn 1: thu thập và làm giàu (trên VM)
python -m src.quality.schema_discovery            # khám phá schema -> docs/reports/
python -m src.ingestion.process_ip_locations      # IP -> location (MongoDB + CSV)
python -m src.ingestion.fix_missing_ip_location   # bổ sung IP còn thiếu
python -m src.ingestion.extract_product_urls      # danh sách sản phẩm cần crawl

# Crawl sản phẩm (trên máy LOCAL, xem "Làm giàu dữ liệu")
python -m src.ingestion.crawl_products --limit 20 # chạy thử
python -m src.ingestion.crawl_products            # chạy toàn bộ, tự chạy tiếp nếu bị ngắt

# Giai đoạn 2: đưa lên GCS
python -m src.export.export_to_gcs                # summary, ip_location (trên VM)
python -m src.export.export_ip_location_delta     # IP có trong MongoDB nhưng chưa có trên BigQuery
gcloud storage cp data/processed/ip_location_delta.jsonl gs://${GCS_BUCKET}/raw/ip_location/
gcloud storage cp data/processed/products_raw.jsonl gs://${GCS_BUCKET}/raw/products/

# Kiểm tra raw layer trên BigQuery
python -m src.quality.bigquery_data_profiling     # -> docs/reports/

# Giai đoạn 3: transform
cd ecommerce_dbt && dbt deps && dbt seed && dbt build
```

Cách tạo dataset, nạp lần đầu và deploy Cloud Function nằm ở phần [Chi tiết từng giai đoạn](#chi-tiết-từng-giai-đoạn).

### Test

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

Unit test không cần MongoDB hay Google Cloud: tách `react_data` từ HTML, chọn domain dự phòng khi crawl, ánh xạ thư mục GCS sang bảng BigQuery, chuyển kiểu dữ liệu MongoDB, đọc giá nhiều định dạng. Phần dữ liệu được kiểm tra bằng dbt test.

## Cấu trúc thư mục

```
E-commerce_Data_Platform/
├── src/                                # Code Python của pipeline
│   ├── config.py                       # cấu hình chung: đọc .env, đường dẫn, logger
│   ├── ingestion/                      # Giai đoạn 1: thu thập và làm giàu dữ liệu
│   │   ├── process_ip_locations.py     #   tra vị trí địa lý cho IP (IP2Location)
│   │   ├── fix_missing_ip_location.py  #   bổ sung các IP còn thiếu
│   │   ├── extract_product_urls.py     #   lấy product_id + URL cần crawl
│   │   └── crawl_products.py           #   crawl thông tin sản phẩm (Playwright)
│   ├── export/                         # Giai đoạn 2: đưa dữ liệu lên cloud
│   │   ├── export_to_gcs.py            #   MongoDB -> GCS theo batch JSONL
│   │   └── export_ip_location_delta.py #   xuất phần IP bổ sung (delta)
│   └── quality/
│       ├── schema_discovery.py         #   khám phá schema MongoDB theo loại event
│       └── bigquery_data_profiling.py  #   profiling raw layer trên BigQuery
├── cloud_functions/gcs_to_bigquery/    # Cloud Function: GCS -> BigQuery tự động
├── config/bigquery_schemas/            # schema khai báo tay cho `bq load`
├── ecommerce_dbt/                      # Giai đoạn 3: dbt trên BigQuery (staging -> core -> mart)
├── ecommerce_dbt_local/                # bản dbt chạy trên DuckDB, kèm dữ liệu mẫu
├── tests/                              # unit test (pytest)
├── docs/reports/                       # báo cáo sinh bởi src/quality/
├── data/{raw,processed}/               # dữ liệu local, không commit
├── requirements.txt                    # dependencies của pipeline
├── requirements-dev.txt                # thêm ruff, pytest
└── .env.example                        # mẫu biến môi trường
```

## Quyết định kỹ thuật

- **Đọc bằng cursor, cắt file 500.000 document:** mỗi part được upload rồi xóa ngay, không lúc nào phải giữ 41 triệu document trong RAM.
- **Schema khai báo tay cho raw layer:** field `option` đa hình nên lưu kiểu `JSON`; autodetect từng đoán `product_id` là `INT64`, làm hỏng phép join với `raw_summary.product_id` (`STRING`).
- **Bảng đích quyết định bởi đường dẫn:** `raw/summary/`, `raw/ip_location/`, `raw/products/`. Cloud Function chỉ cần đường dẫn file để biết phải nạp vào đâu.
- **Raw layer không ràng buộc:** khóa và quan hệ được kiểm tra bằng dbt test ở tầng transform.
- **Đếm ngoặc thay vì regex** khi tách `react_data`, vì JSON lồng nhiều tầng.

## Chi tiết từng giai đoạn

### VM và MongoDB

- VM `e2-standard-4` (4 vCPU, 16 GB RAM), Ubuntu 22.04 LTS, boot disk 60 GB, region `asia-southeast1`.
- MongoDB 7.0 Community, bật `security.authorization`.
- Firewall chỉ mở TCP 27017 cho IP cá nhân (`/32`), không mở `0.0.0.0/0`.

Dữ liệu nguồn là MongoDB dump (~5.2 GB nén, ~32 GB sau giải nén), chuyển trực tiếp lên VM bằng `gcloud compute scp` rồi khôi phục:

```bash
mongorestore --uri="mongodb://<user>:<password>@localhost:27017" \
  --nsInclude="countly.summary" \
  --numInsertionWorkersPerCollection=4 \
  ~/dump
```

### Dữ liệu nguồn: `countly.summary`

| Field | Type | Mô tả |
|---|---|---|
| `time_stamp` | Int (Unix epoch) | Thời điểm sự kiện |
| `ip` | String | IP người dùng |
| `user_id_db`, `device_id` | String | Định danh người dùng / thiết bị |
| `collection` | String | Loại sự kiện (27 giá trị) |
| `current_url`, `referrer_url` | String | URL trang — dùng làm input crawl sản phẩm |
| `product_id`, `viewing_product_id` | String | Khóa sản phẩm |
| `email_address` | String | PII, cần masking ở tầng transform |
| `option`, `cart_products` | Array / Object | Tùy chọn sản phẩm, giỏ hàng (cấu trúc đa hình) |

Top 5 `collection`: `view_listing_page` (11.2M), `view_product_detail` (10.9M), `select_product_option` (8.8M), `select_product_option_quality` (2.2M), `view_static_page` (1.45M). Chi tiết đầy đủ: [`docs/reports/schema_discovery_report.md`](docs/reports/schema_discovery_report.md).

### Làm giàu dữ liệu

**IP -> location** (`src/ingestion/process_ip_locations.py`): dùng thư viện `IP2Location` với file `.BIN` trên máy, không gọi API ngoài. Đọc IP distinct bằng cursor, ghi MongoDB theo batch 10,000.

**Crawl sản phẩm** (`src/ingestion/extract_product_urls.py`, `src/ingestion/crawl_products.py`)
- Lấy `product_id` + URL bằng aggregation `$group` + `$first`: **19,417 product_id distinct**.
- Website dùng Akamai Bot Manager, `requests`/`cloudscraper` bị chặn 403, nên dùng Playwright (headless Chromium) và chạy ở máy local.
- Dùng URL dạng catalog (`https://<domain>/catalog/product/view/id/<product_id>`) thay cho URL gốc để tránh 404 do slug SEO đã cũ.
- Nếu domain gốc không trả dữ liệu hợp lệ, thử thêm tối đa 4 domain phổ biến khác.
- Async, concurrency 25, có log và tự chạy tiếp khi bị ngắt.

### BigQuery raw layer: nạp lần đầu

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

Luôn dùng `--replace` khi nạp lại: `bq load` mặc định `WRITE_APPEND`, chạy 2 lần sẽ nhân đôi dữ liệu mà không báo lỗi.

### Cloud Function: tự động nạp file mới

`cloud_functions/gcs_to_bigquery/main.py` lắng nghe sự kiện `google.cloud.storage.object.v1.finalized`, xác định bảng đích theo đường dẫn và chạy load job `WRITE_APPEND`.

```bash
cd cloud_functions/gcs_to_bigquery
gcloud functions deploy trigger-bigquery-load \
  --gen2 --runtime=python312 --region=asia-southeast1 \
  --source=. --entry-point=trigger_bigquery_load \
  --trigger-bucket=${GCS_BUCKET} --trigger-location=asia-southeast1 \
  --set-env-vars=GCP_PROJECT_ID=${GCP_PROJECT_ID},BQ_RAW_DATASET=raw_ecommerce \
  --memory=512MB --timeout=540s
```

Đã thử end-to-end: upload file `.jsonl` mới, function tự chạy và `COUNT(*)` trên BigQuery tăng đúng số dòng.

### Data profiling

`src/quality/bigquery_data_profiling.py` kiểm tra schema (`INFORMATION_SCHEMA.COLUMNS`), null/distinct count của các field quan trọng và tính nhất quán kiểu dữ liệu. Báo cáo: [`docs/reports/bigquery_data_profiling_report.md`](docs/reports/bigquery_data_profiling_report.md) (chạy trước khi bổ sung 36.767 IP còn thiếu, nên `raw_ip_location` trong đó ít dòng hơn bảng Kết quả).

### Transform với dbt

Star schema gồm 6 dimension (`dim_date`, `dim_customer`, `dim_product`, `dim_location`, `dim_currency`, `dim_store`) và 2 fact (`fact_sales_order_detail`, `fact_exchange_rate`), cùng bảng `mart_sales_order_detail` cho BI. Model contract và `dbt_expectations` được áp dụng cho toàn bộ core layer. Chi tiết: [`ecommerce_dbt/README.md`](ecommerce_dbt/README.md).

## Vấn đề gặp phải và cách xử lý

| Vấn đề | Nguyên nhân | Cách giải quyết |
|---|---|---|
| `403 Insufficient Permission` khi `bq mk` | Service account của VM thiếu role BigQuery | Cấp role qua IAM |
| `Insufficient authentication scopes` | VM Access Scope bị giới hạn (khác IAM) | Stop VM → đổi Access Scope thành "Allow full access to all Cloud APIs" → Start lại |
| `storage.buckets.get denied` khi deploy Cloud Function | Eventarc / Pub/Sub service agent chưa được khởi tạo | `gcloud beta services identity create` + cấp role `eventarc.serviceAgent`, `pubsub.publisher` |
| `Service account key creation is disabled` | Org Policy chặn tạo SA key | Dùng `gcloud auth application-default login` |
| "Permission denied" khi enable API từ VM | Service account VM thiếu `Service Usage Admin` | Chạy `gcloud services enable` / `add-iam-policy-binding` từ máy local (tài khoản Owner) |
| Dữ liệu bị nhân đôi trên BigQuery | `bq load` mặc định `WRITE_APPEND` | Load lại với `--replace` |
| `product_id` bị suy luận thành `INT64` | `--autodetect` | Schema thủ công ép kiểu `STRING` |

## Giới hạn đã biết

- **Doanh thu của bản BigQuery chưa đúng:** các sửa lỗi mới chỉ có ở bản local, xem [Hai bản dbt](#hai-bản-dbt).
- **Incremental của bản BigQuery:** `unique_key` của `fact_sales_order_detail` có `product_id` nhưng bảng không có cột này, nên từ lần chạy thứ hai cần `dbt build --full-refresh`.
- **Tỷ giá tĩnh:** cả hai bản dùng tỷ giá xấp xỉ từ seed, không phải tỷ giá lịch sử theo ngày.
- **SCD Type 2:** `dim_customer` ở bản BigQuery có schema SCD2 nhưng chỉ lưu trạng thái hiện tại; bản local có `dim_customer_history`.
- **IP chưa tra được vị trí:** một phần nhỏ dòng trong fact có `location_key = -1` (unknown member).
- **PII:** raw layer còn email dạng gốc; email chỉ được hash (SHA-256) từ `dim_customer` trở đi.
