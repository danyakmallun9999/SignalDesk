"""Minimal, pure-code research & PAPER_ONLY trading lab for BTC (20 rules @kocer_eth).

Strict boundary:
- AI is restricted to Data (reading) and Signal (scoring).
- All verification, sizing, baselines, risk limits, and PAPER_ONLY execution live here.
- No live exchange calls, no API keys, and no withdraw capability.
"""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

MODE = "PAPER_ONLY"
ALLOWED_ASSETS = frozenset({"BTC", "ETH", "SOL"})
MAX_POSITION_PCT = 0.20
DAILY_LOSS_STOP_PCT = 0.02
MAX_ORDERS_PER_HOUR = 10
ALLOW_WITHDRAW = False


@dataclass(frozen=True)
class ScoreRecord:
    id: str
    published_at_utc: str
    scored_at_utc: str
    asset: str
    source_url: str
    prompt_version: str
    model_version: str
    score: int
    relevance: float
    novelty: float
    signal: Optional[float]
    quote: str
    quote_verified: bool
    masked_test: bool
    split_bucket: str


@dataclass(frozen=True)
class PriceEvent:
    entry_time_utc: datetime
    exit_time_utc: datetime
    asset: str
    fwd_return: float
    signal: Optional[float]
    keyword_score: int = 0


@dataclass(frozen=True)
class WalkForwardSplit:
    fold: int
    train: list[PriceEvent]
    test: list[PriceEvent]
    max_train_exit_utc: datetime
    min_test_entry_utc: datetime
    gap_hours: float


@dataclass(frozen=True)
class PaperOrderRequest:
    asset: str
    side: str  # "BUY" | "SELL"
    target_weight_pct: float
    signal_strength: float
    timestamp_utc: datetime
    live: bool = False
    withdraw: bool = False
    note: str = ""


@dataclass
class GuardDecision:
    accepted: bool
    status: str  # "ACCEPTED_PAPER" | "REJECTED" | "NO_ACTION"
    reason: str
    order: dict
    logged_at_utc: str


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def verify_quote(quote: str, source_text: str) -> bool:
    """Exact substring check after whitespace normalization (keeps invisible chars strict)."""
    if not isinstance(quote, str) or not isinstance(source_text, str):
        return False
    q = _norm_ws(quote)
    src = _norm_ws(source_text)
    return len(q) > 0 and q in src


def compute_signal(
    score: int,
    relevance: float,
    novelty: float,
    quote_verified: bool,
) -> Optional[float]:
    """Validate score bounds and compute signal = score * relevance * novelty in code."""
    if not isinstance(score, int) or isinstance(score, bool) or not (-2 <= score <= 2):
        raise ValueError(f"score must be integer in [-2, 2], got {score!r}")
    if not (0.0 <= float(relevance) <= 1.0):
        raise ValueError(f"relevance must be in [0, 1], got {relevance!r}")
    if not (0.0 <= float(novelty) <= 1.0):
        raise ValueError(f"novelty must be in [0, 1], got {novelty!r}")
    if not quote_verified:
        return None
    return round(score * float(relevance) * float(novelty), 4)


def break_even_probability(avg_win: float, avg_loss: float, cost_rt: float) -> float:
    """Rule 04: break_even_p = (L + c) / (W + L)."""
    if avg_win <= 0 or avg_loss <= 0:
        raise ValueError("avg_win and avg_loss must be positive")
    if cost_rt < 0:
        raise ValueError("cost_rt cannot be negative")
    return (avg_loss + cost_rt) / (avg_win + avg_loss)


def expected_value(p: float, avg_win: float, avg_loss: float, cost_rt: float) -> float:
    """Rule 04: EV = p * W - (1 - p) * L - c."""
    return p * avg_win - (1.0 - p) * avg_loss - cost_rt


def volatility_position_weight(
    target_vol_ann: float,
    realized_asset_vol_ann: float,
    max_position_pct: float = MAX_POSITION_PCT,
) -> tuple[float, float]:
    """Rule 13: raw = target_vol / asset_vol, clamped to max_position_pct."""
    if target_vol_ann <= 0 or realized_asset_vol_ann <= 0:
        raise ValueError("volatilities must be positive")
    if not (0.0 < max_position_pct <= 1.0):
        raise ValueError("max_position_pct must be in (0, 1]")
    raw = target_vol_ann / realized_asset_vol_ann
    return raw, min(raw, max_position_pct)


def walk_forward_splits(
    events: Iterable[PriceEvent],
    train_size: int,
    test_size: int,
    min_gap_hours: float,
) -> list[WalkForwardSplit]:
    """Rule 08: chronological split with mandatory gap >= holding period (never shuffled)."""
    ev_list = list(events)
    if len(ev_list) < train_size + test_size:
        raise ValueError("not enough events for even one fold")
    if train_size <= 0 or test_size <= 0 or min_gap_hours < 0:
        raise ValueError("invalid split parameters")

    # Strict timestamp validation: no duplicates, no backwards order, exit > entry.
    prev_entry: Optional[datetime] = None
    for ev in ev_list:
        if ev.exit_time_utc <= ev.entry_time_utc:
            raise ValueError(f"exit_time must be after entry_time for {ev.entry_time_utc}")
        if prev_entry is not None and ev.entry_time_utc <= prev_entry:
            raise ValueError("events must be strictly increasing by entry_time_utc (no duplicates/backwards)")
        prev_entry = ev.entry_time_utc

    splits: list[WalkForwardSplit] = []
    start = 0
    fold = 0
    gap_td = timedelta(hours=min_gap_hours)

    while start + train_size < len(ev_list):
        train = ev_list[start : start + train_size]
        max_train_exit = max(e.exit_time_utc for e in train)
        test_start_idx = None
        for idx in range(start + train_size, len(ev_list)):
            if ev_list[idx].entry_time_utc >= max_train_exit + gap_td:
                test_start_idx = idx
                break
        if test_start_idx is None or test_start_idx + test_size > len(ev_list):
            break
        test = ev_list[test_start_idx : test_start_idx + test_size]
        min_test_entry = min(e.entry_time_utc for e in test)
        gap_hours = (min_test_entry - max_train_exit).total_seconds() / 3600.0
        splits.append(
            WalkForwardSplit(
                fold=fold,
                train=train,
                test=test,
                max_train_exit_utc=max_train_exit,
                min_test_entry_utc=min_test_entry,
                gap_hours=gap_hours,
            )
        )
        fold += 1
        start += test_size

    if not splits:
        raise ValueError("no valid walk-forward fold satisfied the gap requirement")
    return splits


def evaluate_vs_baselines(
    events: list[PriceEvent],
    cost_rt: float = 0.0010,
    signal_threshold: float = 0.25,
) -> dict:
    """Rule 10: compare strategy against coin flip, buy-and-hold, and 10-line keyword rule."""
    if not events:
        raise ValueError("events cannot be empty")

    def _stats(rets: list[float]) -> dict:
        if not rets:
            return {"n_trades": 0, "total_return_pct": 0.0, "hit_rate_pct": 0.0, "avg_win_pct": 0.0, "avg_loss_pct": 0.0}
        eq = 1.0
        for r in rets:
            eq *= 1.0 + r
        wins = [r for r in rets if r > 0]
        losses = [-r for r in rets if r <= 0]
        return {
            "n_trades": len(rets),
            "total_return_pct": round((eq - 1.0) * 100.0, 3),
            "hit_rate_pct": round((len(wins) / len(rets)) * 100.0, 2),
            "avg_win_pct": round((sum(wins) / len(wins) * 100.0) if wins else 0.0, 3),
            "avg_loss_pct": round((sum(losses) / len(losses) * 100.0) if losses else 0.0, 3),
        }

    strat_rets: list[float] = []
    kw_rets: list[float] = []
    bah_rets: list[float] = [e.fwd_return for e in events]
    if bah_rets:
        bah_rets[0] -= cost_rt * 0.5
        bah_rets[-1] -= cost_rt * 0.5

    # Deterministic coin-flip expectation across events (mean of +r and -r minus cost_rt)
    coin_rets: list[float] = [-cost_rt for _ in events]

    for e in events:
        if e.signal is not None and abs(e.signal) >= signal_threshold:
            direction = 1.0 if e.signal > 0 else -1.0
            strat_rets.append(direction * e.fwd_return - cost_rt)
        if e.keyword_score != 0:
            kw_dir = 1.0 if e.keyword_score > 0 else -1.0
            kw_rets.append(kw_dir * e.fwd_return - cost_rt)

    strat = _stats(strat_rets)
    coin = _stats(coin_rets)
    bah = _stats(bah_rets)
    kw = _stats(kw_rets)
    best_baseline = max(coin["total_return_pct"], bah["total_return_pct"], kw["total_return_pct"])

    return {
        "strategy": strat,
        "baselines": {
            "coin_flip_ev": coin,
            "buy_and_hold": bah,
            "keyword_10line": kw,
        },
        "best_baseline_return_pct": best_baseline,
        "excess_vs_best_baseline_pct": round(strat["total_return_pct"] - best_baseline, 3),
        "cost_rt_pct": round(cost_rt * 100.0, 3),
        "signal_threshold": signal_threshold,
    }


def monte_carlo_drawdown(
    p: float,
    avg_win: float,
    avg_loss: float,
    cost_rt: float,
    n_trades: int = 250,
    n_runs: int = 5000,
    seed: int = 42,
) -> dict:
    """Rule 18: simulate bad runs before paper trading."""
    rng = random.Random(seed)
    final_returns: list[float] = []
    max_dds: list[float] = []
    losing_runs = 0
    for _ in range(n_runs):
        eq = 1.0
        peak = 1.0
        worst_dd = 0.0
        for _ in range(n_trades):
            eq *= (1.0 + avg_win - cost_rt) if rng.random() < p else (1.0 - avg_loss - cost_rt)
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak
            if dd > worst_dd:
                worst_dd = dd
        ret = eq - 1.0
        final_returns.append(ret)
        max_dds.append(worst_dd)
        if ret < 0:
            losing_runs += 1
    final_returns.sort()
    max_dds.sort()
    return {
        "label": "simulated",
        "median_return_pct": round(final_returns[n_runs // 2] * 100.0, 1),
        "p05_unlucky_return_pct": round(final_returns[int(n_runs * 0.05)] * 100.0, 1),
        "losing_runs_pct": round((losing_runs / n_runs) * 100.0, 1),
        "median_max_dd_pct": round(max_dds[n_runs // 2] * 100.0, 1),
        "p95_worst_dd_pct": round(max_dds[int(n_runs * 0.95)] * 100.0, 1),
    }


@dataclass
class PaperRiskGuard:
    """Rule 14: hard deterministic limits isolated outside any LLM prompt."""

    log_path: Optional[Path] = None
    allowed_assets: frozenset[str] = ALLOWED_ASSETS
    max_position_pct: float = MAX_POSITION_PCT
    daily_loss_stop_pct: float = DAILY_LOSS_STOP_PCT
    max_orders_per_hour: int = MAX_ORDERS_PER_HOUR
    min_signal_threshold: float = 0.25
    mode: str = MODE
    allow_withdraw: bool = ALLOW_WITHDRAW
    daily_realized_loss_pct: float = 0.0
    _accepted_times: list[datetime] = field(default_factory=list)

    def record_daily_pnl(self, pnl_pct: float) -> None:
        if pnl_pct < 0:
            self.daily_realized_loss_pct += abs(pnl_pct)

    def _log(self, decision: GuardDecision) -> GuardDecision:
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(decision), ensure_ascii=False) + "\n")
        return decision

    def evaluate(self, req: PaperOrderRequest) -> GuardDecision:
        now = datetime.now(timezone.utc).isoformat()
        order_dict = {
            "asset": req.asset,
            "side": req.side,
            "target_weight_pct": req.target_weight_pct,
            "signal_strength": req.signal_strength,
            "timestamp_utc": req.timestamp_utc.isoformat(),
            "live": req.live,
            "withdraw": req.withdraw,
            "note": req.note,
        }

        if self.mode != "PAPER_ONLY" or req.live:
            return self._log(GuardDecision(False, "REJECTED", "LIVE_ORDER_BLOCKED_PAPER_ONLY", order_dict, now))
        if req.withdraw or self.allow_withdraw:
            return self._log(GuardDecision(False, "REJECTED", "WITHDRAW_DISABLED", order_dict, now))
        if req.asset not in self.allowed_assets:
            return self._log(GuardDecision(False, "REJECTED", f"ASSET_NOT_ALLOWED:{req.asset}", order_dict, now))
        if req.side not in {"BUY", "SELL"}:
            return self._log(GuardDecision(False, "REJECTED", f"INVALID_SIDE:{req.side}", order_dict, now))
        if abs(req.signal_strength) < self.min_signal_threshold:
            return self._log(GuardDecision(False, "NO_ACTION", f"WEAK_SIGNAL:{req.signal_strength:.4f}", order_dict, now))
        if not (0.0 < req.target_weight_pct <= self.max_position_pct):
            return self._log(
                GuardDecision(
                    False,
                    "REJECTED",
                    f"POSITION_LIMIT_EXCEEDED:{req.target_weight_pct:.4f}>{self.max_position_pct:.4f}",
                    order_dict,
                    now,
                )
            )
        if self.daily_realized_loss_pct >= self.daily_loss_stop_pct:
            return self._log(
                GuardDecision(
                    False,
                    "REJECTED",
                    f"DAILY_LOSS_STOP_HIT:{self.daily_realized_loss_pct:.4f}>={self.daily_loss_stop_pct:.4f}",
                    order_dict,
                    now,
                )
            )
        cutoff = req.timestamp_utc - timedelta(hours=1)
        recent = [t for t in self._accepted_times if t > cutoff]
        if len(recent) >= self.max_orders_per_hour:
            return self._log(
                GuardDecision(
                    False,
                    "REJECTED",
                    f"RATE_LIMIT_EXCEEDED:{len(recent)}>={self.max_orders_per_hour}/h",
                    order_dict,
                    now,
                )
            )

        self._accepted_times = recent + [req.timestamp_utc]
        return self._log(GuardDecision(True, "ACCEPTED_PAPER", "PASSED_ALL_HARD_LIMITS", order_dict, now))


def run_btc_paper_check(data_dir: Path, log_path: Path) -> dict:
    """Evaluate today's measured BTC snapshot + verified score log under PAPER_ONLY guard."""
    report = json.loads((data_dir / "btc_analysis_report.json").read_text(encoding="utf-8"))
    ann_vol_30d = report["market"]["stats_measured"]["ann_vol_30d_pct"] / 100.0
    agg_mean = report["news"]["agg_signal_mean_btc"]
    agg_sum = report["news"]["agg_signal_sum"]

    raw_w, clamped_w = volatility_position_weight(target_vol_ann=0.10, realized_asset_vol_ann=ann_vol_30d)
    be_1d_sym = report["market"]["stats_measured"]["horizon_cost_table_c010"]["1 hari"]["breakeven_p_pct"]

    guard = PaperRiskGuard(log_path=log_path)
    req = PaperOrderRequest(
        asset="BTC",
        side="BUY" if agg_mean >= 0 else "SELL",
        target_weight_pct=round(clamped_w, 4),
        signal_strength=agg_mean,
        timestamp_utc=datetime.now(timezone.utc),
        live=False,
        withdraw=False,
        note=f"snapshot_agg_sum={agg_sum}",
    )
    decision = guard.evaluate(req)
    return {
        "mode": MODE,
        "asset": "BTC",
        "price_usd_measured": report["market"]["coingecko"]["price_usd"],
        "ann_vol_30d_pct_measured": round(ann_vol_30d * 100, 2),
        "raw_vol_weight_pct": round(raw_w * 100, 2),
        "clamped_weight_pct": round(clamped_w * 100, 2),
        "agg_signal_sum": agg_sum,
        "agg_signal_mean_btc": agg_mean,
        "min_signal_threshold": guard.min_signal_threshold,
        "breakeven_1d_c010_pct": be_1d_sym,
        "paper_decision": asdict(decision),
    }


if __name__ == "__main__":
    base = Path(__file__).parent
    result = run_btc_paper_check(base / "data", base / "logs" / "paper_guard_log.jsonl")
    print(json.dumps(result, indent=2, ensure_ascii=False))
