"""Bot 1 price and average daily dollar-volume screening limits."""

import math
import re


def valid_symbol(symbol):
    return isinstance(symbol, str) and bool(re.fullmatch(r"[A-Z0-9]+(?:[.-][A-Z0-9]+)*", symbol)) and len(symbol) <= 20


def valid_price(price):
    return isinstance(price, (int, float)) and math.isfinite(price) and price > 0

MIN_AVERAGE_DOLLAR_VOLUME = 4_000_000
LIQUIDITY_SESSIONS = 15



def meets_universe_limits(price, average_dollar_volume):
    return (valid_price(price)
            and average_dollar_volume >= MIN_AVERAGE_DOLLAR_VOLUME)
