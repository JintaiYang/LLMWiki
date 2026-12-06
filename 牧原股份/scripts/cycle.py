#!/usr/bin/env python3
"""生猪周期的可复算规则。官方存栏和行情序列由调用方传入，本文件不访问网络。"""

from __future__ import annotations

NORMAL_SOWS_WAN = 3750.0


def capacity_zone(sows_wan: float, normal: float = NORMAL_SOWS_WAN) -> dict:
    ratio = sows_wan / normal
    if ratio > 1.06:
        zone = "红色"
        side = "高于正常保有量"
    elif ratio > 1.03:
        zone = "黄色"
        side = "高于正常保有量"
    elif ratio >= 0.92:
        zone = "绿色"
        side = "正常波动"
    elif ratio >= 0.88:
        zone = "黄色"
        side = "低于正常保有量"
    else:
        zone = "红色"
        side = "低于正常保有量"
    return {
        "sows_wan": sows_wan,
        "normal_wan": normal,
        "ratio": round(ratio, 4),
        "zone": zone,
        "side": side,
        "green_low_wan": round(normal * 0.92, 1),
        "green_high_wan": round(normal * 1.03, 1),
        "yellow_floor_wan": round(normal * 0.88, 1),
    }


def add_months(period_end: str, months: int) -> str:
    year = int(period_end[:4])
    month = int(period_end[5:7])
    month += months
    year += (month - 1) // 12
    month = (month - 1) % 12 + 1
    return f"{year:04d}-{month:02d}"


def quarter_label(year_month: str) -> str:
    month = int(year_month[5:7])
    quarter = (month - 1) // 3 + 1
    return f"{year_month[:4]}Q{quarter}"


def supply_window(sow_period_end: str, lag_months: int = 10) -> dict:
    """母猪存栏变化传导到商品猪上市的经验窗口。10 个月是妊娠加育肥的生物学滞后，不是拟合出来的预测日。"""
    landed = add_months(sow_period_end, lag_months)
    return {
        "sow_period_end": sow_period_end,
        "lag_months": lag_months,
        "first_supply_month": landed,
        "first_supply_quarter": quarter_label(landed),
    }


def percentile(values: list[float], current: float) -> float | None:
    sample = [value for value in values if value is not None]
    if not sample:
        return None
    return sum(1 for value in sample if value <= current) / len(sample)


def yoy(current: float | None, previous: float | None):
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1
