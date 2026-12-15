"""Build the expanded, read-only Bot 2 research universe."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from intraday_engine import NY, SYMBOLS

RESEARCH_CANDIDATES = SYMBOLS + (
    "ACHR", "AI", "ALKT", "AMBA", "APPS", "ARRY", "BBAI", "BL", "BRZE",
    "CARG", "CCOI", "CLSK", "CRNC", "CRSR", "CVNA", "DIGI", "DLO",
    "DOCN", "DV", "EOLS", "EVGO", "FIVN", "FLNC", "FOUR", "FROG",
    "GDRX", "GMED", "IAC", "INOD", "IOVA", "JAMF", "KLIC", "LZ",
    "MARA", "NABL", "NCNO", "NOVA", "NVTS", "OPEN", "OLO", "PAYO",
    "PD", "PLUG", "PRCT", "PTON", "QDEL", "RAMP", "RIOT", "ROIV",
    "RUN", "RXRX", "S", "SOUN", "SPT", "STNE", "TDOC", "TEM",
    "TMDX", "U", "VERX", "VICR", "WULF", "YEXT", "ZETA",
)


def classify(symbol):
    import yfinance as yf

    try:
        cap = Decimal(str(yf.Ticker(symbol).fast_info.market_cap))
        if not cap.is_finite() or cap <= 0:
            return symbol, "market_cap_unavailable"
    except (ArithmeticError, AttributeError, KeyError, RuntimeError, TypeError, ValueError, OSError):
        return symbol, "market_cap_unavailable"
    if 300_000_000 <= cap < 2_000_000_000:
        return symbol, "small"
    if 2_000_000_000 <= cap < 10_000_000_000:
        return symbol, "mid"
    return symbol, "outside_cap_range"


def main(destination):
    with ThreadPoolExecutor(max_workers=4) as workers:
        statuses = dict(workers.map(classify, RESEARCH_CANDIDATES))
    eligible = {symbol: band for symbol, band in statuses.items() if band in ("small", "mid")}
    report = {"session": datetime.now(NY).date().isoformat(), "eligible": eligible, "statuses": statuses}
    Path(destination).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    import sys
    main(sys.argv[1])
