#!/usr/bin/env python3
"""Fetch ALL Term 11 legislators and ALL Term 11 bills from v2.ly.govapi.tw.

Features:
- Saves legislators to data/term11_legislators.json
- Streams bills page-by-page into data/term11_bills_all.jsonl (resumable!)
- Saves state checkpoint to data/fetch_state.json so Ctrl+C / retry resumes cleanly
- Exports compact data/term11_bills_all.csv (UTF-8 with BOM) when finished
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE_API = "https://v2.ly.govapi.tw"
USER_AGENT = "Mozilla/5.0 (compatible; ly-bill-tracker/0.2)"


def fetch_json(url: str, timeout: int = 45, retries: int = 4) -> dict:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as e:
            last_err = e
            wait = min(15, 2 * attempt)
            print(f"  [RETRY {attempt}/{retries}] {url}: {e} (wait {wait}s)")
            time.sleep(wait)
    raise RuntimeError(f"Failed after {retries} retries: {url} ({last_err})")


def fetch_all_legislators(term: int, out_dir: Path) -> list[dict]:
    leg_path = out_dir / f"term{term}_legislators.json"
    items: list[dict] = []
    page = 1
    while True:
        params = urllib.parse.urlencode({"term": term, "page": page, "limit": 100})
        payload = fetch_json(f"{BASE_API}/legislators?{params}")
        chunk = payload.get("legislators") or payload.get("data") or []
        if not chunk:
            break
        items.extend(chunk)
        print(f"  legislators page {page}: +{len(chunk)} (total {len(items)})")
        if len(chunk) < 100:
            break
        page += 1
        time.sleep(0.3)

    leg_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Saved {len(items)} legislators -> {leg_path}")
    return items


def join_list(val: object) -> str:
    if isinstance(val, list):
        return "、".join(str(x) for x in val if x is not None and str(x).strip())
    return "" if val is None else str(val)


def fetch_all_bills(term: int, page_size: int, sleep_sec: float, out_dir: Path, reset: bool = False) -> int:
    jsonl_path = out_dir / f"term{term}_bills_all.jsonl"
    state_path = out_dir / f"fetch_state_term{term}.json"
    csv_path = out_dir / f"term{term}_bills_all.csv"

    start_page = 1
    seen_ids: set[str] = set()

    if reset:
        if jsonl_path.exists():
            jsonl_path.unlink()
        if state_path.exists():
            state_path.unlink()
    elif state_path.exists() and jsonl_path.exists():
        st = json.loads(state_path.read_text(encoding="utf-8"))
        start_page = int(st.get("next_page", 1))
        with jsonl_path.open("r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if not line:
                    continue
                try:
                    bid = str(json.loads(line).get("議案編號") or "")
                    if bid:
                        seen_ids.add(bid)
                except Exception:
                    pass
        print(f"[RESUME] Starting from page {start_page} (already have {len(seen_ids):,} unique bills)")

    page = start_page
    total_available = None
    with jsonl_path.open("a", encoding="utf-8") as fp:
        while True:
            params = urllib.parse.urlencode({"term": term, "page": page, "limit": page_size})
            payload = fetch_json(f"{BASE_API}/bills?{params}")
            if total_available is None:
                total_available = payload.get("total")
                print(f"API total bills for term {term}: {total_available}")
            chunk = payload.get("bills") or payload.get("data") or []
            if not chunk:
                break

            added = 0
            for b in chunk:
                bid = str(b.get("議案編號") or "")
                if bid and bid in seen_ids:
                    continue
                if bid:
                    seen_ids.add(bid)
                fp.write(json.dumps(b, ensure_ascii=False) + "\n")
                added += 1
            fp.flush()

            page += 1
            state_path.write_text(
                json.dumps({"next_page": page, "collected": len(seen_ids), "total": total_available}),
                encoding="utf-8",
            )
            if page % 10 == 1 or len(chunk) < page_size:
                pct = f" ({len(seen_ids)/total_available*100:.1f}%)" if total_available else ""
                print(f"  page {page - 1}: +{added} | collected {len(seen_ids):,}{pct}")

            if len(chunk) < page_size:
                break
            if sleep_sec > 0:
                time.sleep(sleep_sec)

    # Export clean CSV
    fieldnames = [
        "議案編號", "提案編號", "屆", "會期", "最新進度日期",
        "議案類別", "提案來源", "議案名稱", "議案狀態",
        "提案單位/提案委員", "提案人", "相關法律", "網址",
    ]
    with jsonl_path.open("r", encoding="utf-8") as fin, csv_path.open("w", encoding="utf-8-sig", newline="") as fout:
        writer = csv.DictWriter(fout, fieldnames=fieldnames)
        writer.writeheader()
        for line in fin:
            line = line.strip()
            if not line:
                continue
            b = json.loads(line)
            writer.writerow({
                "議案編號": b.get("議案編號", ""),
                "提案編號": b.get("提案編號", ""),
                "屆": b.get("屆", ""),
                "會期": b.get("會期", ""),
                "最新進度日期": b.get("最新進度日期") or b.get("日期") or "",
                "議案類別": b.get("議案類別", ""),
                "提案來源": b.get("提案來源", ""),
                "議案名稱": b.get("議案名稱", ""),
                "議案狀態": b.get("議案狀態", ""),
                "提案單位/提案委員": b.get("提案單位/提案委員", ""),
                "提案人": join_list(b.get("提案人", "")),
                "相關法律": join_list(b.get("法律編號:str") or b.get("法律編號") or ""),
                "網址": b.get("url", ""),
            })

    print(f"[OK] Complete! {len(seen_ids):,} unique bills -> {jsonl_path} & {csv_path}")
    return len(seen_ids)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch complete Term 11 legislators and bills.")
    parser.add_argument("--term", type=int, default=11)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--sleep", type=float, default=0.35)
    parser.add_argument("--out-dir", default="data")
    parser.add_argument("--skip-legislators", action="store_true")
    parser.add_argument("--reset", action="store_true", help="Ignore resume checkpoint and start over.")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.skip_legislators:
        fetch_all_legislators(args.term, out_dir)
    fetch_all_bills(args.term, args.page_size, args.sleep, out_dir, reset=args.reset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
