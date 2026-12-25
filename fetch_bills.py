#!/usr/bin/env python3
"""Fetch latest bills from Legislative Yuan API v2 (https://v2.ly.govapi.tw).

Standard library only — saves raw JSON and flattened UTF-8-with-BOM CSV
so fields can be inspected before building the dashboard.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://v2.ly.govapi.tw/bills"
USER_AGENT = "Mozilla/5.0 (compatible; ly-bill-tracker/0.1)"


def fetch_page(term: int, page: int, limit: int) -> dict:
    params = urllib.parse.urlencode({"term": term, "page": page, "limit": limit})
    url = f"{BASE_URL}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def join_list(val: object) -> str:
    if isinstance(val, list):
        return "、".join(str(x) for x in val if x is not None and str(x).strip())
    return "" if val is None else str(val)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch Legislative Yuan bills from v2.ly.govapi.tw.")
    parser.add_argument("--term", type=int, default=11, help="Legislative term (default: 11).")
    parser.add_argument("--limit-total", type=int, default=500, help="Total bills to fetch (default: 500).")
    parser.add_argument("--page-size", type=int, default=100, help="Items per API page (default: 100).")
    parser.add_argument("--out-dir", default="data", help="Output directory.")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    bills: list[dict] = []
    page = 1
    total_available = None

    while len(bills) < args.limit_total:
        payload = fetch_page(args.term, page, args.page_size)
        if total_available is None:
            total_available = payload.get("total")
            print(f"API total bills for term {args.term}: {total_available}")
        chunk = payload.get("bills") or payload.get("data") or []
        if not chunk:
            break
        bills.extend(chunk)
        print(f"  page {page}: +{len(chunk)} (collected {len(bills)})")
        if len(chunk) < args.page_size:
            break
        page += 1
        time.sleep(0.5)

    bills = bills[: args.limit_total]
    raw_path = out_dir / f"term{args.term}_bills_raw.json"
    raw_path.write_text(json.dumps(bills, ensure_ascii=False, indent=2), encoding="utf-8")

    # Flatten key fields into clean CSV (UTF-8 with BOM)
    fieldnames = [
        "議案編號",
        "屆",
        "會期",
        "最新進度日期",
        "議案類別",
        "提案來源",
        "議案名稱",
        "議案狀態",
        "提案單位/提案委員",
        "連署人",
        "主審委員會",
        "相關法律",
        "網址",
    ]
    csv_path = out_dir / f"term{args.term}_bills.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for b in bills:
            proposers = b.get("提案人") or b.get("提案單位/提案委員") or ""
            writer.writerow({
                "議案編號": b.get("議案編號", ""),
                "屆": b.get("屆", ""),
                "會期": b.get("會期", ""),
                "最新進度日期": b.get("最新進度日期") or b.get("日期") or "",
                "議案類別": b.get("議案類別", ""),
                "提案來源": b.get("提案來源", ""),
                "議案名稱": b.get("議案名稱", ""),
                "議案狀態": b.get("議案狀態", ""),
                "提案單位/提案委員": join_list(proposers),
                "連署人": join_list(b.get("連署人", "")),
                "主審委員會": join_list(b.get("主審委員會") or b.get("委員會") or ""),
                "相關法律": join_list(b.get("法律編號:str") or b.get("法律編號") or ""),
                "網址": b.get("url", ""),
            })

    print(f"[OK] Saved {len(bills)} bills -> {raw_path} & {csv_path}")
    if bills:
        print("Sample keys:", sorted(bills[0].keys()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
