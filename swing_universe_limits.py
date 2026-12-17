"""Bot 1 price and average daily dollar-volume screening limits."""

MIN_PRICE = 0.50
MAX_PRICE = 55.0
MIN_AVERAGE_DOLLAR_VOLUME = 4_000_000
LIQUIDITY_SESSIONS = 15
MAX_UNIVERSE_SYMBOLS = 100


def meets_universe_limits(price, average_dollar_volume):
    return (MIN_PRICE <= price <= MAX_PRICE
            and average_dollar_volume >= MIN_AVERAGE_DOLLAR_VOLUME)
