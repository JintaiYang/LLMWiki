#!/usr/bin/env python3
"""Display rounding shared by pages, the dashboard and tests."""

from __future__ import annotations


def clean_number(value):
    if value is None or isinstance(value, str):
        return None
    number = float(value)
    if number != number:
        return None
    if abs(number) >= 1 and abs(number - round(number)) < 1e-4:
        return int(round(number))
    return number


def round_half_up(value: float, digits: int) -> float:
    factor = 10 ** digits
    return int(value * factor + (0.5 if value >= 0 else -0.5)) / factor


def yi(value, digits: int = 1):
    if value is None:
        return None
    return round_half_up(value / 1e8, digits)


def yi_text(value, digits: int = 1) -> str:
    scaled = yi(value, digits)
    if scaled is None:
        return "未知"
    return f"{scaled:,.{digits}f} 亿元"


def pct_text(value) -> str:
    if value is None:
        return "未知"
    return f"{round_half_up(value * 100, 1):.1f}%"


def per_share_text(value) -> str:
    if value is None:
        return "未知"
    return f"{round_half_up(value, 2):.2f} 元"


def share_text(value) -> str:
    if value is None:
        return "未知"
    return f"{round_half_up(value / 1e8, 2):.2f} 亿股"


def yoy(current, previous):
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1
