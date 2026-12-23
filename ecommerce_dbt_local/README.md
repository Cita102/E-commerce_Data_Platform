# Bản chạy local (dbt + DuckDB)

Dựng lại phần bán hàng của `ecommerce_dbt/` để chạy hoàn toàn trên máy, không cần Google Cloud hay MongoDB, và sửa các lỗi làm sai doanh thu tìm được khi đối soát. `ecommerce_dbt/` (BigQuery) được giữ nguyên, **chưa có** các sửa lỗi này.

## Cài đặt

Chạy từ thư mục gốc của repo.

```bash
# Linux/macOS
python -m venv .venv
source .venv/bin/activate
pip install -r ecommerce_dbt_local/requirements.txt
cd ecommerce_dbt_local
```

```powershell
# Windows
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r ecommerce_dbt_local\requirements.txt
.venv\Scripts\Activate.ps1
cd ecommerce_dbt_local
```

Nếu PowerShell chặn `Activate.ps1`: `Set-ExecutionPolicy -Scope Process Bypass`.

## Chạy với dữ liệu mẫu, thử incremental

```bash
python scripts/local_data.py sample
python scripts/local_data.py load --source sample --until 2020-05-10 --reset
dbt build                                          # lần 1: tạo bảng
dbt show --select audit_dedupe_comparison

python scripts/local_data.py load --source sample  # nạp phần còn lại, có đơn đến muộn
dbt build                                          # lần 2: MERGE phần mới
dbt build --full-refresh                           # kết quả phải giống lần 2
```

Event mẫu là **giả lập**. Sản phẩm và IP lấy từ `data/processed/products_raw.jsonl` và `ip_locations.csv` nếu máy đã có dữ liệu thật; nếu không, script dùng bản giả lập trong `sample_data/`. Doanh thu của dữ liệu mẫu không có ý nghĩa thực tế.

Mỗi lần `dbt build` phải kết thúc với `PASS=43 WARN=1 ERROR=0` (model, seed và test). Cảnh báo là `warn_missing_price_or_currency`: dữ liệu mẫu cố ý có đơn thiếu ký hiệu tiền tệ.

## Dùng dữ liệu thật

Dữ liệu thật không nằm trong repo. Bước `extract` lọc 26.079 lượt checkout từ file nén gốc (41.432.473 event) vào `data/processed/checkout_real.jsonl`; nó quét khoảng 33 GB sau giải nén nhưng không ghi phần đó ra đĩa. Cần thêm `products_raw.jsonl` và `ip_locations.csv` thật trong `data/processed/`.

```bash
python scripts/local_data.py extract ../data/raw/<file-dump-goc>.tar.gz
python scripts/local_data.py load --source real --until 2020-05-15 --reset
dbt build --full-refresh
python scripts/local_data.py load --source real
dbt build                                          # MERGE phần còn lại
```

**Dữ liệu thật chứa email và IP của khách.** `data/`, `*.duckdb` đã nằm trong `.gitignore`; không commit hay chia sẻ.

## Đối soát với bản BigQuery (dữ liệu thật)

Áp lại đúng quy tắc cũ cho ra cùng 34.776 dòng, 26.031 đơn, và doanh thu lệch dưới 0,001%. Soi kỹ thì doanh thu đó sai:

| Vấn đề trong số cũ | Ảnh hưởng tới doanh thu cũ |
|---|---|
| 1 dòng hàng có số lượng 9.999 | cộng khống ~21% |
| 1.083 dòng không có ký hiệu tiền tệ bị tính tỷ giá 1:1 với USD (cửa hàng RO, AE, ZA) | cộng khống ~12% |
| 174 dòng giá Thụy Sĩ dạng `1'321.00` bị tính bằng 0 | thiếu ~1,4% |
| `kr` luôn hiểu là SEK, kể cả cửa hàng Đan Mạch (1.351 dòng) và Na Uy (515 dòng) | thiếu ~1% |
| Khử trùng `(order_id, product_id)` xóa 289 dòng, trong đó 241 nằm trong cùng một event | thiếu ~0,3% |

Sau khi sửa: **34.995 dòng, doanh thu thấp hơn số cũ khoảng 33%** (đã bỏ 3 dòng số lượng bất thường >= 50).
Tỷ giá vẫn là số tĩnh nhập tay, không phải tỷ giá năm 2020 (vd TRY), nên đây là ước tính.
30 đơn có nhiều event; 14 trong số đó có giỏ hàng khác nhau giữa các event, bản này giữ event đầu tiên.

## Khác gì bản BigQuery

| Điểm | `ecommerce_dbt` | Bản local |
|---|---|---|
| `unique_key` của fact | `order_id, product_id` (cột `product_id` không có trong SELECT) | `detail_key` |
| Lọc incremental | 3 ngày tính từ hôm nay | Theo thời điểm nạp `_loaded_at` |
| Khử trùng | 1 dòng mỗi `(order_id, product_id)` | Giữ đủ dòng hàng của event đầu tiên |
| `inserted_date` | Bị ghi đè khi merge | Giữ nguyên (`merge_exclude_columns`) |
| Tiền tệ | Theo ký hiệu, không rõ thì tỷ giá = 1 | Theo cửa hàng rồi tới ký hiệu, không rõ thì để NULL và cảnh báo |
| Lịch sử khách hàng | Type 1 | Thêm `dim_customer_history` (Type 2) |
| Chưa chuyển sang | | `dim_store`, `fact_exchange_rate`, contract, dbt_expectations |
