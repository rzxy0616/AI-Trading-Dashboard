"""Read-only GMGN market scanner. No swap/order/portfolio mutation commands."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

CHAINS = ("sol", "bsc", "base")
OUT = Path("data/gmgn_latest.json")
CLI = "gmgn-cli"


def extract_rows(payload, depth=0):
    """Find the likely ranking array across documented CLI response wrappers."""
    if depth > 6:
        return []
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    priority = ("rank", "list", "tokens", "rows", "items", "data", "result")
    for key in priority:
        if key in payload:
            found = extract_rows(payload[key], depth + 1)
            if found:
                return found
    for value in payload.values():
        if isinstance(value, (dict, list)):
            found = extract_rows(value, depth + 1)
            if found:
                return found
    return []


def fetch_chain(chain: str) -> dict:
    # Deliberately allow only this fixed read-only command; never invoke swap/order.
    command = [
        CLI, "market", "trending",
        "--chain", chain,
        "--interval", "1h",
        "--order-by", "volume",
        "--limit", "30",
        "--raw",
    ]
    result = subprocess.run(
        command, check=False, capture_output=True, text=True, timeout=50,
        env=os.environ.copy(),
    )
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "GMGN CLI failed").strip()
        return {"chain": chain, "status": "error", "error": message[:500], "items": []}
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"chain": chain, "status": "error", "error": "GMGN CLI returned non-JSON output", "items": []}
    rows = extract_rows(payload)
    return {
        "chain": chain,
        "status": "success",
        "items_count": len(rows),
        "items": rows[:30],
        "response_shape": "list" if isinstance(payload, list) else "object",
        "response_keys": list(payload.keys())[:30] if isinstance(payload, dict) else [],
        "first_item_keys": list(rows[0].keys())[:40] if rows else [],
    }


def main():
    if not os.environ.get("GMGN_API_KEY"):
        raise SystemExit("GMGN_API_KEY is not configured")
    timestamp = datetime.now(timezone.utc).isoformat()
    run_number = int(os.getenv("GITHUB_RUN_NUMBER", "1"))
    chain = CHAINS[(run_number - 1) % len(CHAINS)]
    results = [fetch_chain(chain)]
    successes = sum(item["status"] == "success" for item in results)
    payload = {
        "provider": "GMGN Agent API via official gmgn-cli",
        "mode": "READ_ONLY_PAPER_ONLY",
        "timestamp": timestamp,
        "api_key_mode": os.getenv("GMGN_API_KEY_MODE", "unknown"),
        "chains_requested": [chain],
        "rotation_order": list(CHAINS),
        "rotation_note": "One chain is queried per run to respect GMGN rate limits; chains rotate by workflow run number.",
        "chains_succeeded": successes,
        "chains": results,
        "safety": {
            "live_trading_enabled": False,
            "wallet_connected": False,
            "private_key_loaded": False,
            "swap_commands_enabled": False,
            "order_commands_enabled": False,
            "paper_trading_only": True,
        },
        "logs": [
            {
                "timestamp": timestamp,
                "message": f"GMGN 只读扫描完成：{successes}/1 条轮换链成功（{chain}）；未调用交易或订单命令。",
            }
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"GMGN read-only scan: {successes}/1 chain succeeded ({chain})")


if __name__ == "__main__":
    main()
