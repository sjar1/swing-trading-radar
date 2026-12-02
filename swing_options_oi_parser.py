"""Strict options open-interest parser for broker metadata (no I/O).

Only native nonboolean integers and plain ASCII decimal digit strings are accepted.
No floats, negative values, exponent notation, whitespace, nulls, or booleans.
Returns None for invalid or unavailable values; never relaxes OI thresholds.
"""


def parse_open_interest(value):
    if type(value) is int:
        return value if value >= 0 else None
    if type(value) is str and value and value.isascii() and value.isdecimal() and len(value) <= 12:
        return int(value)
    return None
