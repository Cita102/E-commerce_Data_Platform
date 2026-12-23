"""Nạp dữ liệu vào DuckDB trên máy, không cần cloud hay MongoDB.

  python scripts/local_data.py sample                 tạo event MẪU (giả lập)
  python scripts/local_data.py extract <file>         lọc checkout THẬT từ .jsonl/.tar/.tar.gz/.bson
  python scripts/local_data.py load --source sample --until 2020-05-10
  python scripts/local_data.py load --source sample   nạp nốt phần còn lại

`load` chỉ thêm event chưa có, nên chạy lại không bị trùng.
Đổi nguồn sample/real: thêm --reset (xóa file DuckDB local rồi nạp lại).
"""
import argparse
import gzip
import json
import os
import random
import struct
import sys
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOCAL = Path(__file__).resolve().parents[1]
ROOT = LOCAL.parent
OUT = ROOT / "data" / "processed"
SAMPLE_DATA = LOCAL / "sample_data"  # sản phẩm và IP giả lập, đi kèm repo để ai cũng chạy thử được
DB = Path(os.getenv("LOCAL_DUCKDB_PATH", LOCAL / "ecommerce_local.duckdb"))
FILES = {"sample": OUT / "checkout_sample.jsonl", "real": OUT / "checkout_real.jsonl"}
FIELDS = ["time_stamp", "ip", "store_id", "user_id_db", "email_address", "order_id"]


def find(name, allow_sample=False):
    """Tìm file sản phẩm/IP thật; chỉ dùng file giả lập trong sample_data/ khi được cho phép."""
    for folder in (OUT, ROOT / "data" / "raw", ROOT):
        if (folder / name).exists():
            return folder / name
    if allow_sample:
        print(f"Không có {name} thật, dùng bản giả lập trong {SAMPLE_DATA.name}/")
        return SAMPLE_DATA / name
    raise SystemExit(f"Không tìm thấy {name} trong data/processed, data/raw hoặc thư mục gốc")


def utc_day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat()


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    n = 0
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
            n += 1
    tmp.replace(path)
    print(f"Đã ghi {n:,} event vào {path}")


# ---------------------------------------------------------------- dữ liệu mẫu
def sample_rows(n_orders=2000):
    rng = random.Random(42)
    with open(find("products_raw.jsonl", allow_sample=True), encoding="utf-8") as f:
        products = [json.loads(x) for x in f]
    ip_file = find("ip_locations.csv", allow_sample=True)
    step = 1 if ip_file.parent == SAMPLE_DATA else 1500  # file thật có hơn 3 triệu IP: chỉ lấy thưa
    ips = []
    with open(ip_file, encoding="utf-8") as f:
        next(f)
        for i, line in enumerate(f):
            if i % step == 0:
                ips.append(line.split(",", 1)[0].strip('"'))
    currencies = ["€", "€", "€", "£", "kr", "$", "USD $", "CHF", "AU $", " din.", ""]
    start = datetime(2020, 4, 1, tzinfo=timezone.utc)
    seq = 0

    def event(ts, order_id, user, email, ip, cart, arrival=None):
        nonlocal seq
        seq += 1
        return {"event_id": f"sample-{seq:07d}", "time_stamp": ts, "ip": ip, "store_id": str(rng.choice([1, 2, 4, 5, 6, 8])),
                "user_id_db": user, "email_address": email, "order_id": order_id,
                "cart_products": cart, "arrival_date": arrival or utc_day(ts)}

    for n in range(n_orders):
        ts = int((start + timedelta(seconds=rng.randint(0, 60 * 86400))).timestamp())
        user = "" if rng.random() < 0.3 else str(rng.randint(1, 500))
        # Cứ 5 khách thì 1 người đổi email từ 1/5 -> tạo lịch sử cho SCD2
        changed = user and int(user) % 5 == 0 and utc_day(ts) >= "2020-05-01"
        email = f"user{user or 'guest' + str(n)}{'.new' if changed else ''}@example.com"
        cur = rng.choice(currencies)
        cart = []
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            p = rng.choice(products)
            price = f"{rng.randint(100, 3000):,}.00"
            if cur in ("€", "kr", " din."):
                price = price.translate(str.maketrans(",.", ".,"))
            pid = 99_000_000 + rng.randint(1, 50) if rng.random() < 0.02 else int(p["product_id"])
            cart.append({"product_id": pid, "amount": rng.choice([1, 1, 1, 2]), "price": price, "currency": cur,
                         "option": [{"option_label": "alloy", "value_label": "white-585"}]})
        if rng.random() < 0.03:  # cùng sản phẩm, khác chất liệu
            cart.append({**cart[0], "option": [{"option_label": "alloy", "value_label": "yellow-585"}]})
        order_id = str(3_000_000 + n) + (".0" if rng.random() < 0.3 else "")
        # 2% đơn đến muộn 1-20 ngày
        late = utc_day(ts + rng.randint(1, 20) * 86400) if rng.random() < 0.02 else None
        ip = rng.choice(ips)
        yield event(ts, order_id, user, email, ip, cart, late)
        if rng.random() < 0.02:  # tải lại trang cảm ơn
            for k in range(rng.randint(1, 16)):
                yield event(ts + 20 * (k + 1), order_id, user, email, ip, cart, late)


# ---------------------------------------------------------------- dữ liệu thật
def bson_docs(stream, chunk=8 << 20):
    """Duyệt BSON theo khối lớn, chỉ giải mã document checkout_success."""
    import bson

    needle = b"checkout_success\x00"
    size = struct.Struct("<i").unpack_from
    seen, report, buf = 0, 2_000_000, b""
    while True:
        data = stream.read(chunk)
        buf += data
        pos, end = 0, len(buf)
        hit = buf.find(needle)
        while end - pos >= 4:
            stop = pos + size(buf, pos)[0]
            if stop > end:
                break
            if 0 <= hit < stop:
                doc = bson.decode(buf[pos:stop])
                if doc.get("collection") == "checkout_success":
                    yield doc
                hit = buf.find(needle, stop)
            seen += 1
            pos = stop
        buf = buf[pos:]
        if seen >= report:
            print(f"  đã quét {seen:,} event...", flush=True)
            report += 2_000_000
        if not data:
            break
    if buf:
        raise SystemExit(f"File bị cắt cụt: còn dư {len(buf):,} byte sau event thứ {seen:,}")
    print(f"  tổng số event đã quét: {seen:,}")


def open_docs(path):
    name = path.name.lower()
    if name.endswith(".jsonl"):  # mongoexport, vd product_view.jsonl của Pro_02
        with open(path, encoding="utf-8") as f:
            for line in f:
                if "checkout_success" in line:
                    d = json.loads(line)
                    if d.get("collection") == "checkout_success":
                        yield d
        return
    if name.endswith((".bson", ".bson.gz")):
        with (gzip.open(path) if name.endswith(".gz") else open(path, "rb")) as f:
            yield from bson_docs(f)
        return
    with tarfile.open(path, "r|*") as tar:  # đọc thẳng từ file nén, không giải nén ra đĩa
        for m in tar:
            if m.name.endswith(("summary.bson", "summary.bson.gz")):
                f = tar.extractfile(m)
                yield from bson_docs(gzip.GzipFile(fileobj=f) if m.name.endswith(".gz") else f)
                return
    raise SystemExit("Không thấy summary.bson trong file nén")


def real_rows(path):
    for d in open_docs(path):
        if not d.get("time_stamp"):
            continue
        row = {k: d.get(k) for k in FIELDS}
        yield {"event_id": str(d["_id"]), **row, "cart_products": d.get("cart_products") or [],
               "arrival_date": datetime.fromtimestamp(int(d["time_stamp"]), timezone.utc).strftime("%Y-%m-%d %H:%M")}


# ---------------------------------------------------------------- nạp vào DuckDB
def load(source, until, reset):
    import duckdb

    if not FILES[source].exists():
        raise SystemExit(f"Chưa có {FILES[source]}. Chạy lệnh 'sample' hoặc 'extract' trước.")
    if reset:
        DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    con.execute("create schema if not exists raw")
    con.execute("""create table if not exists raw.raw_checkout (
        event_id varchar, time_stamp bigint, ip varchar, store_id varchar, user_id_db varchar,
        email_address varchar, order_id varchar, cart_products json, _source varchar, _loaded_at timestamp)""")
    other = con.execute("select count(*) from raw.raw_checkout where _source != ?", [source]).fetchone()[0]
    if other:
        raise SystemExit("Database đang chứa nguồn dữ liệu khác. Thêm --reset để nạp lại từ đầu.")
    con.execute("create table if not exists raw.raw_products as select * from read_json(?, format='newline_delimited', "
                "columns={product_id:'VARCHAR',name:'VARCHAR',sku:'VARCHAR',category_name:'VARCHAR',gender:'VARCHAR',price:'VARCHAR'})",
                [str(find("products_raw.jsonl", allow_sample=source == "sample"))])
    con.execute("create table if not exists raw.raw_ip_location as select * from read_csv(?, header=true, all_varchar=true)",
                [str(find("ip_locations.csv", allow_sample=source == "sample"))])
    before = con.execute("select count(*) from raw.raw_checkout").fetchone()[0]
    con.execute("""insert into raw.raw_checkout
        select event_id, time_stamp, ip, store_id, user_id_db, email_address, order_id, cart_products, ?,
               cast(now() at time zone 'UTC' as timestamp)
        from read_json(?, format='newline_delimited', columns={event_id:'VARCHAR',time_stamp:'BIGINT',ip:'VARCHAR',
             store_id:'VARCHAR',user_id_db:'VARCHAR',email_address:'VARCHAR',order_id:'VARCHAR',
             cart_products:'JSON',arrival_date:'VARCHAR'})
        where left(arrival_date, length(?)) <= ? and event_id not in (select event_id from raw.raw_checkout)""",
                [source, str(FILES[source]), until, until])
    after = con.execute("select count(*) from raw.raw_checkout").fetchone()[0]
    print(f"Nạp thêm {after - before:,} event (tổng {after:,}) vào {DB}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sample")
    sub.add_parser("extract").add_argument("path", type=Path)
    p = sub.add_parser("load")
    p.add_argument("--source", choices=FILES, required=True)
    p.add_argument("--until", default="9999-12-31", help="chỉ nạp event ĐẾN tới hết mốc này (UTC), vd 2020-05-10 hoặc '2026-10-19 04'")
    p.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    if a.cmd == "sample":
        write(FILES["sample"], sample_rows())
    elif a.cmd == "extract":
        write(FILES["real"], real_rows(a.path))
    else:
        load(a.source, a.until, a.reset)
