# -*- coding: utf-8 -*-
"""从已归档年报、半年报抽出电池产销和分部毛利。金额为亿元，电量为 GWh。"""
from decimal import Decimal
from pathlib import Path
import json, re
D = Decimal
NUM = r'[\d,]+(?:\.\d+)?'
ALIASES = [
    ('电池材料及回收、矿产资源', '电池材料及回\\s*收、矿产资源'),
    ('电池材料及回收', '电池材料及回收'),
    ('电池矿产资源', '电池矿产资源'),
    ('动力电池系统', '动力电池系统'),
    ('储能电池系统', '储能电池系统'),
    ('储能系统', '储能系统'),
    ('锂电池材料', '锂电池材料'),
    ('其他业务', '其他业务'),
]
CANON = {
    '动力电池系统': '动力电池系统',
    '储能电池系统': '储能电池系统',
    '储能系统': '储能电池系统',
    '锂电池材料': '电池材料及回收',
    '电池材料及回收': '电池材料及回收',
    '电池矿产资源': '电池矿产资源',
    '电池材料及回收、矿产资源': '电池材料及回收、矿产资源',
    '其他业务': '其他业务',
}

def money(token, divisor):
    return D(token.replace(',', '')) / divisor

def unit_divisor(window):
    found = list(re.finditer(r'单位\s*[:：]\s*(千元|万元|元)', window))
    if not found:
        raise ValueError('未找到金额单位')
    unit = found[-1].group(1)
    return {'千元': D(100000), '万元': D(10000), '元': D(100000000)}[unit], unit

def load_reports(root):
    reports = json.loads((root / '02_原始资料/渠道数据/地区业务_20261206/reports.json').read_text())
    return {r['id']: r for r in reports}

def read_text(root, report):
    return (root / report['txt']).read_text()

def composition_block(text):
    start = text.find('营业收入整体情况')
    if start < 0:
        start = text.find('营业收入构成')
    if start < 0:
        raise ValueError('没有营业收入构成')
    end = text.find('占公司营业收入', start)
    if end < 0:
        end = start + 6000
    return text[start:end]

def margin_block(text):
    start = text.find('占公司营业收入')
    if start < 0:
        raise ValueError('没有10%以上业务表')
    end = text.find('实物销售收入是否大于劳务收入', start)
    if end < 0:
        end = text.find('不同产品或业务的产销情况', start)
    if end < 0:
        end = start + 8000
    return text[start:end]

def volume_block(text):
    start = text.find('实物销售收入是否大于劳务收入')
    if start < 0:
        return ''
    end = text.find('相关数据同比发生变动', start)
    if end < 0:
        end = start + 2500
    return text[start:end]

def capacity_block(text):
    start = text.find('不同产品或业务的产销情况')
    if start < 0:
        return ''
    return text[start:start + 800]

def parse_composition(block, divisor):
    rows = []
    for raw, pattern in ALIASES:
        match = re.search(pattern + rf'\s+({NUM})\s+([\d.]+)\s*%', block)
        if not match:
            continue
        rows.append(dict(raw=raw, name=CANON[raw], revenue=money(match.group(1), divisor), share=D(match.group(2))))
    # 2019 年报写“其他”，不写“其他业务”。
    if not any(r['name'] == '其他业务' for r in rows):
        match = re.search(rf'(?<!其他)其他\s+({NUM})\s+([\d.]+)\s*%', block)
        if match:
            rows.append(dict(raw='其他', name='其他业务', revenue=money(match.group(1), divisor), share=D(match.group(2))))
    total = re.search(rf'营业收入合计\s+({NUM})', block)
    if not total:
        raise ValueError('没有营业收入合计')
    return rows, money(total.group(1), divisor)

def parse_margins(block, divisor):
    found = {}
    for raw, pattern in ALIASES:
        match = re.search(pattern + rf'\s+({NUM})\s+({NUM})\s+([\d.\-]+)\s*%(?:\s+([\d.\-]+)\s*%)?', block)
        if not match:
            continue
        found[CANON[raw]] = dict(
            revenue=money(match.group(1), divisor),
            cost=money(match.group(2), divisor),
            margin=D(match.group(3)),
            growth=D(match.group(4)) if match.group(4) else None,
        )
    total = re.search(rf'电\s*气\s*机\s*械\s*及\s*器\s*材\s*制\s*造\s*业\s+({NUM})\s+({NUM})\s+([\d.\-]+)\s*%', block)
    if not total:
        raise ValueError('没有电气机械成本行')
    mine = re.search(rf'采选冶炼(?:行业)?\s+({NUM})\s+({NUM})\s+([\d.\-]+)\s*%', block)
    cost = money(total.group(2), divisor) + (money(mine.group(2), divisor) if mine else 0)
    revenue = money(total.group(1), divisor) + (money(mine.group(1), divisor) if mine else 0)
    regions = []
    for name in ['境内', '境外']:
        match = re.search(rf'{name}\s+({NUM})\s+({NUM})\s+([\d.\-]+)\s*%', block)
        if match:
            regions.append(dict(name=name, revenue=money(match.group(1), divisor), margin=D(match.group(3))))
    return found, revenue, cost, regions

def parse_volume(text):
    block = volume_block(text)
    if not block:
        return dict(sales=None, production=None, inventory=None, volume_scope=None)
    sales = re.search(r'销售量\s+GW[Hh]\s+([\d.]+)', block)
    production = re.search(r'生产量\s+GW[Hh]\s+([\d.]+)', block)
    inventory = re.search(r'库存量\s+GW[Hh]\s+([\d.]+)', block)
    scope = '动力电池系统' if re.search(r'动力电池系统\s+销售量', block) else '电池系统' if sales else None
    return dict(
        sales=D(sales.group(1)) if sales else None,
        production=D(production.group(1)) if production else None,
        inventory=D(inventory.group(1)) if inventory else None,
        volume_scope=scope,
    )

def parse_capacity(text):
    block = capacity_block(text)
    match = re.search(r'(动力电池系统|电池系统)\s*[（(]\s*GWh\s*[)）]\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*%\s+([\d.]+)', block)
    if not match:
        return dict(capacity=None, building=None, utilization=None, capacity_production=None, capacity_scope=None)
    return dict(
        capacity_scope=match.group(1),
        capacity=D(match.group(2)),
        building=D(match.group(3)),
        utilization=D(match.group(4)),
        capacity_production=D(match.group(5)),
    )

def narrative_split(text):
    cut = text.find('收入与成本')
    scope = text[:cut] if cut > 0 else text[:25000]
    power = re.search(r'动力电池\s*(?:系统)?\s*销量\s*([\d.]+)\s*GWh', scope)
    storage = re.search(r'储能电池\s*(?:系统)?\s*销量\s*([\d.]+)\s*GWh', scope)
    return (D(power.group(1)) if power else None, D(storage.group(1)) if storage else None)

ORDER = ['动力电池系统', '储能电池系统', '电池材料及回收', '电池矿产资源', '电池材料及回收、矿产资源', '其他业务']

def build_period(root, reports, period, sid, half):
    report = reports[sid]
    text = read_text(root, report)
    if '营业收入整体情况' in text or '营业收入构成' in text:
        composition = composition_block(text)
        divisor, unit = unit_divisor(composition)
        mix, total_revenue = parse_composition(composition, divisor)
        margins, stated_revenue, total_cost, regions = parse_margins(margin_block(text), divisor)
        for name in ['境内', '境外']:
            if any(region['name'] == name for region in regions):
                continue
            match = re.search(rf'{name}\s+({NUM})\s+([\d.]+)\s*%', composition)
            if match:
                regions.append(dict(name=name, revenue=money(match.group(1), divisor), margin=None))
    else:
        block = margin_block(text)
        divisor, unit = unit_divisor(block)
        margins, total_revenue, total_cost, regions = parse_margins(block, divisor)
        stated_revenue = total_revenue
        mix = [dict(raw=name, name=name, revenue=item['revenue'], share=None) for name, item in margins.items()]
    volume = parse_volume(text)
    capacity = parse_capacity(text)
    # 2026H1 没有实物产销表，产量在产能表。
    if volume['production'] is None and capacity['capacity_production'] is not None:
        volume['production'] = capacity['capacity_production']
        volume['volume_scope'] = capacity['capacity_scope'] or '电池系统'
    if capacity['capacity_production'] is not None and volume['production'] is not None and capacity['capacity_production'] != volume['production']:
        raise ValueError(f'{period} 产能表产量 {capacity["capacity_production"]} 与实物表 {volume["production"]} 不一致')
    power_sales, storage_sales = narrative_split(text)
    if volume['volume_scope'] == '动力电池系统':
        power_sales = volume['sales']
        storage_sales = None
    products = []
    for row in mix:
        if row['name'] == '其他业务':
            continue
        margin = margins.get(row['name'])
        item = dict(name=row['name'], raw_name=row['raw'], revenue=row['revenue'], cost=None, margin=None, growth=None, gross_profit=None, gross_share=None, margin_basis=None)
        if margin:
            item.update(cost=margin['cost'], margin=margin['margin'], growth=margin['growth'], margin_basis='disclosed')
        products.append(item)
    named = sum(p['revenue'] for p in products)
    other_row = next((r for r in mix if r['name'] == '其他业务'), None)
    other_revenue = other_row['revenue'] if other_row else total_revenue - named
    products.append(dict(name='其他业务', raw_name='其他业务', revenue=other_revenue, cost=None, margin=None, growth=None, gross_profit=None, gross_share=None, margin_basis=None))
    gross_profit = total_revenue - total_cost
    for item in products:
        if item['cost'] is not None:
            item['gross_profit'] = item['revenue'] - item['cost']
            item['gross_share'] = item['gross_profit'] / gross_profit * 100
    known = sum(p['gross_profit'] for p in products if p['gross_profit'] is not None)
    if all(p['name'] == '其他业务' or p['cost'] is not None for p in products):
        other = next(p for p in products if p['name'] == '其他业务')
        other['gross_profit'] = gross_profit - known
        other['gross_share'] = other['gross_profit'] / gross_profit * 100
        other['margin_basis'] = 'residual'
    products.sort(key=lambda item: ORDER.index(item['name']) if item['name'] in ORDER else 99)
    def page_of(marker):
        hit = text.find(marker)
        if hit < 0:
            return None
        pages = list(re.finditer(r'=== PDF页 (\d+) ===', text[:hit]))
        return int(pages[-1].group(1)) if pages else None
    page = page_of('营业收入整体情况') or page_of('占公司营业收入')
    return dict(
        period=period, source=sid, half=half, unit=unit, page=page,
        capacity_page=page_of('不同产品或业务的产销情况'),
        inventory_page=page_of('实物销售收入是否大于劳务收入'),
        revenue=total_revenue, cost=total_cost, gross_profit=gross_profit,
        gross_margin=gross_profit / total_revenue * 100,
        stated_revenue=stated_revenue,
        products=products, regions=regions,
        volume_scope=volume['volume_scope'],
        sales=volume['sales'], production=volume['production'], inventory=volume['inventory'],
        capacity=capacity['capacity'], building=capacity['building'], utilization=capacity['utilization'],
        capacity_scope=capacity['capacity_scope'],
        power_sales=power_sales, storage_sales=storage_sales,
    )

PERIODS = [
    ('20181231', 'N1206093043', False),
    ('20191231', 'N1207613154', False),
    ('20201231', 'N1209834834', False),
    ('20211231', 'N1213027750', False),
    ('20221231', 'N1216084559', False),
    ('20231231', 'N1219313047', False),
    ('20241231', 'N1222806982', False),
    ('20251231', 'N1225002214', False),
    ('20260630', 'N1225441586', True),
]

def build_operating(root):
    reports = load_reports(root)
    rows = [build_period(root, reports, period, sid, half) for period, sid, half in PERIODS]
    industry = json.loads((root / '02_原始资料/渠道数据/行业产量出货_20261206.json').read_text())
    return rows, industry

if __name__ == '__main__':
    rows, _ = build_operating(Path(__file__).resolve().parents[1])
    for row in rows:
        names = ' / '.join(f"{p['name']} {p['revenue']:.2f}" + (f" 毛利率{p['margin']}" if p['margin'] is not None else ' 毛利率未单列') for p in row['products'])
        print(row['period'], row['unit'], '收入', row['revenue'], '成本', row['cost'], '毛利', row['gross_profit'], '销量', row['sales'], '产量', row['production'], '产能', row['capacity'], '利用率', row['utilization'], '范围', row['volume_scope'], '动力', row['power_sales'], '储能', row['storage_sales'])
        print('   ', names)
