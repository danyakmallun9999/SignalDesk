"""Fresh PAPER_ONLY BTC check: re-fetches CoinGecko, F&G, and RSS feeds, diffs vs Entry #1, logs Check #2."""

from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from paper_lab import (
    PaperOrderRequest,
    PaperRiskGuard,
    compute_signal,
    verify_quote,
    volatility_position_weight,
)

BASE = Path(__file__).parent
HEADERS = {"User-Agent": "SignalDesk-Research/1.0"}


def get_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_text(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_rss(xml_text: str, source_name: str, limit: int = 15):
    items = []
    root = ET.fromstring(xml_text)
    for item in root.findall(".//item")[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        desc = re.sub(r"<[^>]+>", " ", (item.findtext("description") or "").strip())
        desc = re.sub(r"\s+", " ", desc).strip()
        items.append({
            "source": source_name,
            "title": title,
            "link": link,
            "pubDate": pub,
            "description_clean": desc,
            "source_text": f"{title}. {desc}".strip(),
        })
    return items


def main() -> None:
    cfg = json.loads((BASE / "paper_config.json").read_text(encoding="utf-8"))
    old_score_lines = (BASE / "data" / "score_log.jsonl").read_text(encoding="utf-8").strip().splitlines()
    old_rows = [json.loads(x) for x in old_score_lines]
    old_urls = {r["source_url"] for r in old_rows}

    now_utc = datetime.now(timezone.utc)
    errors = {}

    # 1. Fresh CoinGecko snapshot
    cg_simple = {}
    try:
        cg_simple = get_json(
            "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd"
            "&include_market_cap=true&include_24hr_vol=true&include_24hr_change=true&include_last_updated_at=true"
        ).get("bitcoin", {})
    except Exception as e:
        errors["coingecko_simple"] = str(e)

    # 2. Fresh 30d daily history for realized vol check
    ann_vol_30d = 0.8618  # fallback overwritten if fetched
    vol_source = "cached_entry1"
    try:
        cg30 = get_json("https://api.coingecko.com/api/v3/coins/bitcoin/market_chart?vs_currency=usd&days=30&interval=daily")
        dedup = {}
        for ts, pr in cg30["prices"]:
            d = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            dedup[d] = pr
        prices = [dedup[d] for d in sorted(dedup.keys())]
        rets = [math.log(prices[i] / prices[i - 1]) for i in range(1, len(prices))]
        mean_r = sum(rets) / len(rets)
        daily_vol = math.sqrt(sum((r - mean_r) ** 2 for r in rets) / (len(rets) - 1))
        ann_vol_30d = daily_vol * math.sqrt(365)
        vol_source = "fresh_coingecko_30d"
    except Exception as e:
        errors["coingecko_30d"] = str(e)

    # 3. Fresh Fear & Greed
    fng_latest = None
    try:
        fng = get_json("https://api.alternative.me/fng/?limit=1")
        fng_latest = fng.get("data", [None])[0]
    except Exception as e:
        errors["fng"] = str(e)

    # 4. Fresh RSS feeds -> detect any new articles since Entry #1
    feeds = {
        "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
        "cointelegraph": "https://cointelegraph.com/rss",
        "decrypt": "https://decrypt.co/feed",
    }
    fresh_items = []
    for name, url in feeds.items():
        try:
            fresh_items.extend(parse_rss(get_text(url), name, limit=15))
        except Exception as e:
            errors[f"rss_{name}"] = str(e)

    # Identify brand new BTC-mentioning items not yet in score_log.jsonl
    known_titles = {r["title"] for r in old_rows}
    new_btc_items = []
    for it in fresh_items:
        if it["link"] in old_urls or it["title"] in known_titles:
            continue
        txt_l = it["source_text"].lower()
        if "bitcoin" in txt_l or "btc" in txt_l:
            try:
                pub_dt = parsedate_to_datetime(it["pubDate"]).astimezone(timezone.utc)
            except Exception:
                pub_dt = None
            # Only flag items published on/after Dec 19, 2026 UTC (newer than our scored older cluster)
            if pub_dt is None or pub_dt >= datetime(2026, 12, 19, 13, 0, tzinfo=timezone.utc):
                new_btc_items.append({
                    "source": it["source"],
                    "pubDate": it["pubDate"],
                    "title": it["title"],
                    "description_clean": it["description_clean"][:240],
                    "link": it["link"],
                })

    # Compute current verified signal from existing score_log.jsonl (no unverified auto-scoring)
    verified_btc = [r for r in old_rows if r.get("quote_verified") and r.get("relevance", 0) > 0 and r.get("signal") is not None]
    agg_sum = round(sum(r["signal"] for r in verified_btc), 4)
    agg_mean = round(agg_sum / len(verified_btc), 4) if verified_btc else 0.0

    # Price comparison vs Entry #1
    ledger_path = BASE / "logs" / "paper_ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    prev_entry = ledger["entries"][-1]
    prev_price = prev_entry["price_usd_measured"]
    cur_price = cg_simple.get("usd", prev_price)
    price_diff_usd = round(cur_price - prev_price, 2)
    price_diff_pct = round(((cur_price - prev_price) / prev_price) * 100.0, 3) if prev_price else 0.0

    # Sizing & PaperRiskGuard
    raw_w, clamped_w = volatility_position_weight(
        target_vol_ann=cfg["target_vol_ann"],
        realized_asset_vol_ann=ann_vol_30d,
        max_position_pct=cfg["max_position_pct"],
    )
    guard = PaperRiskGuard(
        log_path=BASE / "logs" / "paper_guard_log.jsonl",
        allowed_assets=frozenset(cfg["allowed_assets"]),
        max_position_pct=cfg["max_position_pct"],
        daily_loss_stop_pct=cfg["daily_loss_stop_pct"],
        max_orders_per_hour=cfg["max_orders_per_hour"],
        min_signal_threshold=cfg["min_signal_threshold"],
        mode=cfg["mode"],
        allow_withdraw=cfg["allow_withdraw"],
    )
    req = PaperOrderRequest(
        asset=cfg["asset"],
        side="BUY" if agg_mean >= 0 else "SELL",
        target_weight_pct=round(clamped_w, 4),
        signal_strength=agg_mean,
        timestamp_utc=now_utc,
        live=False,
        withdraw=False,
        note=f"recheck_same_day|new_btc_headlines={len(new_btc_items)}|agg_sum={agg_sum}",
    )
    decision = guard.evaluate(req)

    same_utc_day = prev_entry["date_utc"] == now_utc.strftime("%Y-%m-%d")
    entry = {
        "entry_num": len(ledger["entries"]) + 1,
        "date_utc": now_utc.strftime("%Y-%m-%d"),
        "timestamp_utc": now_utc.isoformat(),
        "counts_as_new_daily_sample": not same_utc_day,
        "price_usd_measured": cur_price,
        "price_diff_vs_prev_usd": price_diff_usd,
        "price_diff_vs_prev_pct": price_diff_pct,
        "ann_vol_30d_pct_measured": round(ann_vol_30d * 100.0, 2),
        "vol_source": vol_source,
        "raw_vol_weight_pct": round(raw_w * 100.0, 2),
        "clamped_weight_pct": round(clamped_w * 100.0, 2),
        "fng_value": fng_latest.get("value") if fng_latest else None,
        "fng_class": fng_latest.get("value_classification") if fng_latest else None,
        "new_btc_headlines_count": len(new_btc_items),
        "agg_signal_sum": agg_sum,
        "agg_signal_mean_btc": agg_mean,
        "min_signal_threshold": cfg["min_signal_threshold"],
        "decision_status": decision.status,
        "decision_reason": decision.reason,
        "executed_weight_pct": round(clamped_w * 100.0, 2) if decision.accepted else 0.0,
        "equity_index": ledger["equity_index"],
        "drawdown_pct": ledger["current_drawdown_pct"],
        "kill_switch_status": "TRIGGERED" if ledger["kill_switch_triggered"] else "OK",
    }
    ledger["entries"].append(entry)
    ledger_path.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")

    # Save fresh RSS snapshot
    (BASE / "data" / "last_recheck_raw.json").write_text(
        json.dumps({"checked_at_utc": now_utc.isoformat(), "coingecko_simple": cg_simple, "fng": fng_latest, "new_btc_items": new_btc_items, "errors": errors}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps({
        "checked_at_utc": now_utc.isoformat(),
        "errors": errors,
        "coingecko_simple": cg_simple,
        "fng": fng_latest,
        "new_btc_items": new_btc_items,
        "entry": entry,
        "guard_decision": asdict(decision),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
