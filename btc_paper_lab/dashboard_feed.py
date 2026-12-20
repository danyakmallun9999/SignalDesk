"""Zero-token local feed for OpenBot SignalDesk dashboard cards.

Reads only local btc_paper_lab files so cards stay live whenever daily
PAPER_ONLY routines update paper_ledger.json or score_log.jsonl.
Usage: python btc_paper_lab/dashboard_feed.py <mode>
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent


def load_json(rel: str):
    return json.loads((BASE / rel).read_text(encoding="utf-8"))


def load_scores():
    rows = []
    path = BASE / "data" / "score_log.jsonl"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def latest_entry(ledger):
    return ledger["entries"][-1]


def daily_series(report, ledger):
    series = list(report["market"]["stats_measured"]["last_14_daily"])
    last_e = latest_entry(ledger)
    if series and series[-1]["date"] == last_e["date_utc"]:
        series[-1] = {"date": last_e["date_utc"], "price": last_e["price_usd_measured"]}
    elif last_e["date_utc"] > (series[-1]["date"] if series else ""):
        series.append({"date": last_e["date_utc"], "price": last_e["price_usd_measured"]})
    return series[-14:]


def fng_series(report):
    items = report["market"]["fear_and_greed"]
    out = []
    for it in items:
        d = datetime.fromtimestamp(int(it["timestamp"]), tz=timezone.utc).strftime("%Y-%m-%d")
        out.append((d, int(it["value"]), it["value_classification"]))
    out.sort(key=lambda x: x[0])
    return out


def short_label(title: str, max_len: int = 24) -> str:
    t = title.replace(",", " ").replace("'", "").replace('"', "")
    mapping = {
        "Bitcoin tops": "Short Squeeze $47K",
        "Tether says": "Tether Backing Risk",
        "Texas adopts": "Texas Miner Fees",
        "Bitcoin Whale": "Whale 15y Move",
        "Why Bitcoin": "40K Zone Glassnode",
        "Bitcoin Developers": "Waystone Quantum",
        "Bank of Japan": "BoJ Rate Hike",
    }
    for prefix, label in mapping.items():
        if t.startswith(prefix):
            return label
    return (t[: max_len - 1] + "…") if len(t) > max_len else t


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python btc_paper_lab/dashboard_feed.py <mode>")
    mode = sys.argv[1]

    cfg = load_json("paper_config.json")
    ledger = load_json("logs/paper_ledger.json")
    report = load_json("data/btc_analysis_report.json")
    scores = load_scores()
    entry = latest_entry(ledger)

    if mode == "btc_price":
        price = entry["price_usd_measured"]
        diff_pct = entry.get("price_diff_vs_prev_pct")
        if diff_pct is None:
            diff_pct = report["market"]["coingecko"].get("price_change_24h_pct", 0.0)
        direction = "up" if diff_pct > 0 else ("down" if diff_pct < 0 else "flat")
        tone = "neutral"
        if diff_pct > 0.01:
            tone = "good"
        elif diff_pct < -0.01:
            tone = "bad"
        trend = [round(p["price"], 0) for p in daily_series(report, ledger)]
        print(json.dumps({
            "number": f"${price:,.0f}",
            "caption": f"USD measured · {entry['date_utc']} UTC",
            "change": {
                "text": f"{diff_pct:+.2f}% vs prev check",
                "direction": direction,
                "tone": tone,
            },
            "trend": trend,
        }))

    elif mode == "paper_status":
        status = entry["decision_status"]
        sig = entry["agg_signal_mean_btc"]
        thr = entry["min_signal_threshold"]
        eq = entry["equity_index"]
        dd = entry["drawdown_pct"]
        ks = entry["kill_switch_status"]
        print(json.dumps({
            "number": status,
            "caption": f"Sinyal {sig:+.4f} / ambang {thr:.2f} · Ekuitas {eq:.2f} · KS {ks}",
            "progress": {
                "value": round(abs(dd), 2),
                "max": round(cfg["kill_switch"]["max_drawdown_pct"] * 100, 1),
                "shape": "bar",
            },
        }))

    elif mode == "vol_position":
        w = entry["clamped_weight_pct"]
        vol = entry["ann_vol_30d_pct_measured"]
        max_p = round(cfg["max_position_pct"] * 100, 0)
        print(json.dumps({
            "number": f"{w:.2f}%",
            "caption": f"Siap pakai · Vol 30h {vol:.2f}% · Maks {max_p:.0f}%",
            "progress": {
                "value": round(w, 2),
                "max": max_p,
                "shape": "ring",
            },
        }))

    elif mode == "fng_stat":
        fs = fng_series(report)
        cur_val = int(entry["fng_value"]) if entry.get("fng_value") is not None else fs[-1][1]
        cur_cls = entry.get("fng_class") or fs[-1][2]
        prev_val = fs[-2][1] if len(fs) >= 2 else cur_val
        diff = cur_val - prev_val
        print(json.dumps({
            "number": str(cur_val),
            "caption": f"{cur_cls} · Skala 0-100 (measured)",
            "change": {
                "text": f"{diff:+d} poin vs kemarin",
                "direction": "up" if diff > 0 else ("down" if diff < 0 else "flat"),
                "tone": "good" if diff > 0 else ("bad" if diff < 0 else "neutral"),
            },
            "trend": [x[1] for x in fs],
        }))

    elif mode == "price_chart_14d":
        lines = [
            "type: line",
            "title: Harga BTC 14 Hari Terakhir (measured)",
            "unit: USD",
            "date,BTC",
        ]
        for p in daily_series(report, ledger):
            lines.append(f"{p['date']},{round(p['price'], 0):.0f}")
        print("\n".join(lines))

    elif mode == "news_signal_chart":
        verified = [r for r in scores if r.get("quote_verified") and r.get("signal") is not None]
        verified.sort(key=lambda r: r["signal"], reverse=True)
        lines = [
            "type: bar",
            "horizontal: true",
            "title: Skor Sinyal Berita BTC Terverifikasi (score x rel x nov)",
            "unit: skor",
            "berita,Signal",
        ]
        for r in verified[-10:]:
            lines.append(f"{short_label(r['title'])},{r['signal']:.3f}")
        print("\n".join(lines))

    elif mode == "breakeven_chart":
        hc = report["market"]["stats_measured"]["horizon_cost_table_c010"]
        lines = [
            "type: bar",
            "title: Beban Biaya vs Break-Even per Timeframe (c=0.10%)",
            "unit: %",
            "timeframe,Porsi Biaya,Break-Even Hit Rate",
        ]
        for k in ["1 menit", "15 menit", "1 jam", "1 hari"]:
            if k in hc:
                lines.append(f"{k},{hc[k]['cost_share_of_move_pct']},{hc[k]['breakeven_p_pct']}")
        print("\n".join(lines))

    elif mode == "fng_chart_7d":
        fs = fng_series(report)
        lines = [
            "type: area",
            "title: Crypto Fear & Greed Index 7 Hari (measured)",
            "unit: skor",
            "date,Fear & Greed",
        ]
        for d, v, _ in fs:
            lines.append(f"{d},{v}")
        print("\n".join(lines))

    elif mode == "mc_chart":
        mc = report["monte_carlo"]
        lines = [
            "type: bar",
            "title: Simulasi Monte Carlo 5000 Run (simulated Rule 18)",
            "unit: %",
            "skenario,Persen",
            f"Sial p05 Return,{mc['p05_unlucky_return_pct']}",
            f"Median Return,{mc['median_return_pct']}",
            f"Median Max DD,{-mc['median_max_dd_pct']}",
            f"Buruk p95 DD,{-mc['p95_worst_dd_pct']}",
        ]
        print("\n".join(lines))

    elif mode == "progress_text":
        unique_days = len({e["date_utc"] for e in ledger["entries"]})
        total_checks = len(ledger["entries"])
        verified_n = sum(1 for r in scores if r.get("quote_verified"))
        rejected_n = sum(1 for r in scores if not r.get("quote_verified"))
        ks_dd = cfg["kill_switch"]["max_drawdown_pct"] * 100
        ks_hr = cfg["kill_switch"]["min_hit_rate_after_100_trades_pct"]
        print(
            f"MODE: {cfg['mode']} (tanpa live order & withdraw)\n"
            f"Sampel harian unik: {unique_days} / 240 (target 58% vs 50%)\n"
            f"Total cek tercatat: {total_checks} entri\n"
            f"Berita terverifikasi: {verified_n} lolos, {rejected_n} ditolak\n"
            f"Sinyal BTC rata-rata: {entry['agg_signal_mean_btc']:+.4f} (ambang {cfg['min_signal_threshold']:.2f})\n"
            f"Rem keras: maks posisi {cfg['max_position_pct']*100:.0f}%, stop harian {cfg['daily_loss_stop_pct']*100:.0f}%, {cfg['max_orders_per_hour']} order/jam\n"
            f"Kill switch: DD >= {ks_dd:.0f}% atau HR < {ks_hr:.1f}% (100 trade)\n"
            f"Rutin aktif: 07:05 (Daily) | 15:00 (London) | 21:30 (US) WIB\n"
            f"Update terakhir: {entry['timestamp_utc'][:16].replace('T', ' ')} UTC"
        )
    else:
        raise SystemExit(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
