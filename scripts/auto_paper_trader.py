"""Scheduled automatic paper trading for public GeckoTerminal snapshots. Never sends real orders."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

SNAPSHOT = Path("data/multichain_latest.json")
LEDGER = Path("data/auto_paper_ledger.json")
STARTING_CASH = 50.0
ORDER_USD = 0.10
FEE_RATE = 0.003
MAX_POSITIONS = 10
MIN_LIQUIDITY = 5000.0
MIN_VOLUME_1H = 1000.0
MIN_CHANGE_1H = 0.2
MAX_CHANGE_1H = 20.0
TAKE_PROFIT = 0.06
STOP_LOSS = -0.03
MAX_HOLD_MINUTES = 30

def num(v, default=0.0):
    try:
        n=float(v)
        return n if n == n and abs(n) != float("inf") else default
    except (TypeError, ValueError):
        return default

def new_ledger():
    return {"mode":"AUTO_PAPER_ONLY","enabled":True,"updated_at":None,
      "account":{"starting_cash":STARTING_CASH,"cash":STARTING_CASH,"realized_pnl":0.0,
                 "peak_equity":STARTING_CASH,"max_drawdown":0.0},
      "positions":[],"trades":[],"stats":{"cycles":0,"buys":0,"sells":0,"skipped":0},
      "rules":{"order_usd":ORDER_USD,"fee_rate_each_side":FEE_RATE,"take_profit_pct":TAKE_PROFIT*100,
               "stop_loss_pct":STOP_LOSS*100,"max_positions":MAX_POSITIONS,"max_hold_minutes":MAX_HOLD_MINUTES,
               "min_liquidity_usd":MIN_LIQUIDITY,"min_volume_1h_usd":MIN_VOLUME_1H}}

def eligible(t):
    flags=" ".join(t.get("risk_flags") or [])
    price=num(t.get("price_usd"))
    change=num(t.get("price_change_1h_pct"))
    buys=num(t.get("buys_1h")); sells=num(t.get("sells_1h"))
    return (price>0 and num(t.get("liquidity_usd"))>=MIN_LIQUIDITY
      and num(t.get("volume_1h_usd"))>=MIN_VOLUME_1H
      and MIN_CHANGE_1H<=change<=MAX_CHANGE_1H and buys>=sells
      and "新池" not in flags and "低于" not in flags)

def run_cycle(snapshot, ledger=None, now=None):
    ledger=ledger or new_ledger()
    if not ledger.get("enabled", True):
        return ledger
    now=now or datetime.now(timezone.utc).isoformat()
    acct=ledger["account"]; positions=ledger.setdefault("positions",[])
    trades=ledger.setdefault("trades",[]); stats=ledger.setdefault("stats",new_ledger()["stats"])
    ledger["rules"]=new_ledger()["rules"]
    tokens=snapshot.get("tokens",[]) if snapshot.get("status")=="success" else []
    by_id={f'{t.get("chain")}:{t.get("address")}':t for t in tokens}
    # Mark positions and apply exits before considering new entries.
    sold_this_cycle=set()
    for p in list(positions):
        t=by_id.get(p["id"])
        if t and num(t.get("price_usd"))>0:
            p["current_price"]=num(t["price_usd"])
        price=num(p.get("current_price"),num(p.get("entry_price")))
        change=price/num(p.get("entry_price"),1)-1
        opened = p.get("opened_at")
        age_minutes = 0.0
        if opened:
            try:
                opened_dt = datetime.fromisoformat(opened.replace("Z", "+00:00"))
                now_dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
                age_minutes = max(0.0, (now_dt - opened_dt).total_seconds() / 60)
            except (TypeError, ValueError):
                age_minutes = 0.0
        gross_estimate=num(p["quantity"])*price
        exit_fee_estimate=round(gross_estimate*FEE_RATE,6)
        estimated_net_pnl=gross_estimate-exit_fee_estimate-num(p["cost_basis"])
        reason = ("止损 -3%" if change <= STOP_LOSS else
                  "净利润为正，自动止盈" if estimated_net_pnl > 0 else
                  f"持仓超时 {MAX_HOLD_MINUTES} 分钟" if age_minutes >= MAX_HOLD_MINUTES else None)
        p["unrealized_pnl"]=round(gross_estimate-num(p["cost_basis"]),6)
        if reason:
            gross=num(p["quantity"])*price; fee=round(gross*FEE_RATE,6); net=gross-fee
            pnl=round(net-num(p["cost_basis"]),6)
            acct["cash"]=round(num(acct["cash"])+net,6)
            acct["realized_pnl"]=round(num(acct["realized_pnl"])+pnl,6)
            trades.append({"timestamp":now,"id":p["id"],"symbol":p["symbol"],"chain":p["chain"],
              "side":"PAPER_SELL","price":price,"quantity":p["quantity"],"notional":round(gross,6),
              "fee":fee,"realized_pnl":pnl,"reason":reason,"status":"SIMULATED","paper_only":True})
            positions.remove(p); sold_this_cycle.add(p["id"]); stats["sells"]+=1
    held={p["id"] for p in positions}
    candidates=sorted((t for t in tokens if eligible(t) and f'{t.get("chain")}:{t.get("address")}' not in held and f'{t.get("chain")}:{t.get("address")}' not in sold_this_cycle),
                      key=lambda t:(num(t.get("volume_1h_usd")),num(t.get("liquidity_usd"))),reverse=True)
    for t in candidates:
        if len(positions)>=MAX_POSITIONS: break
        amount=ORDER_USD; fee=round(amount*FEE_RATE,6)
        if num(acct["cash"])<amount+fee: break
        price=num(t.get("price_usd")); qty=round(amount/price,12)
        pid=f'{t.get("chain")}:{t.get("address")}'
        acct["cash"]=round(num(acct["cash"])-amount-fee,6)
        positions.append({"id":pid,"chain":t.get("chain"),"address":t.get("address"),
          "symbol":t.get("symbol"),"question":t.get("name") or t.get("symbol"),
          "quantity":qty,"entry_price":price,"current_price":price,
          "cost_basis":round(amount+fee,6),"unrealized_pnl":-fee,
          "opened_at":now,"paper_only":True})
        trades.append({"timestamp":now,"id":pid,"symbol":t.get("symbol"),"chain":t.get("chain"),
          "side":"PAPER_BUY","price":price,"quantity":qty,"notional":amount,"fee":fee,
          "reason":"自动策略：流动性、成交量、上涨动能及买盘过滤通过",
          "status":"SIMULATED","paper_only":True})
        held.add(pid); stats["buys"]+=1
    equity=num(acct["cash"])+sum(num(p["quantity"])*num(p["current_price"]) for p in positions)
    peak=max(num(acct.get("peak_equity"),STARTING_CASH),equity)
    acct["peak_equity"]=round(peak,6)
    dd=max(0.0,(peak-equity)/peak) if peak else 0.0
    acct["max_drawdown"]=round(max(num(acct.get("max_drawdown")),dd*STARTING_CASH),6)
    acct["unrealized_pnl"]=round(sum(num(p.get("unrealized_pnl")) for p in positions),6)
    acct["equity"]=round(equity,6)
    stats["cycles"]=int(stats.get("cycles",0))+1
    ledger["updated_at"]=now
    ledger["source_timestamp"]=snapshot.get("timestamp")
    ledger["logs"]=[{"timestamp":now,"message":f"自动模拟周期完成：持仓 {len(positions)} 个，累计买入 {stats['buys']} 次、卖出 {stats['sells']} 次。真实交易始终关闭。"}]
    # Keep a bounded history while retaining all account totals.
    ledger["trades"]=trades[-500:]
    return ledger

def main():
    if not SNAPSHOT.exists():
        raise SystemExit("multi-chain snapshot missing")
    snapshot=json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    ledger=json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else new_ledger()
    result=run_cycle(snapshot,ledger)
    LEDGER.parent.mkdir(parents=True,exist_ok=True)
    LEDGER.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"AUTO PAPER cycles={result['stats']['cycles']} positions={len(result['positions'])} buys={result['stats']['buys']} sells={result['stats']['sells']}")

if __name__=="__main__":
    main()
