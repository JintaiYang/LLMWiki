"""Tax-free, fractional-share dividend reinvestment using unadjusted daily closes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import csv
import json
from pathlib import Path
import subprocess
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / '02_原始资料/04_AkShare数据/shareholder_return/600519'
REPORTS = ROOT / '04_运维报告'
PRICE_URL = 'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get'
SPECIALS = [
    {'date': '2006-05-24', 'dps': .591, 'bonus': 0, 'source': 'https://money.finance.sina.com.cn/corp/view/vISSUE_ShareBonusDetail.php?stockid=600519&type=1&end_date=2006-05-22', 'note': '股改现金对价；新浪分红表与详细记录，未取得原公告PDF'},
    {'date': '2022-12-27', 'dps': 21.91, 'bonus': 0, 'source': 'https://pdf.dfcfw.com/pdf/H2_AN202212201581235627_1.pdf'},
    {'date': '2023-12-20', 'dps': 19.106, 'bonus': 0, 'source': 'https://pdf.dfcfw.com/pdf/H2_AN202312131614080930_1.pdf'},
]


def fetch_year(year):
    path = RAW / f'prices_{year}.json'
    if path.exists():
        record = json.loads(path.read_text())
    else:
        url = PRICE_URL + '?' + urlencode({'param': f'sh600519,day,{year}-01-01,{year}-12-31,1000,'})
        body = subprocess.check_output(['curl', '-fLsS', '--retry', '2', '--max-time', '25', url])
        result = json.loads(body)
        if result.get('code') != 0:
            raise ValueError('Historical price request failed')
        record = {'url': url, 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'response': result}
        path.write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')
    rows = record['response']['data']['sh600519']['day']
    return {r[0]: float(r[2]) for r in rows if r[0].startswith(str(year))}


def events():
    path = ROOT / '02_原始资料/04_AkShare数据/dividend/600519.csv'
    result = []
    with path.open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['方案进度'] != '实施分配' or not r['除权除息日']:
                continue
            result.append({'date': r['除权除息日'], 'record_date': r['股权登记日'],
                           'dps': float(r['现金分红-现金分红比例'] or 0) / 10,
                           'bonus': float(r['送转股份-送转总比例'] or 0) / 10,
                           'source': str(path.relative_to(ROOT)), 'fiscal_period': r['报告期']})
    for item in SPECIALS:
        existing = [e for e in result if e['date'] == item['date']]
        if existing:
            if existing[0]['dps'] != item['dps']:
                raise ValueError('Conflicting special dividend')
        else:
            result.append(item)
    result.sort(key=lambda e: e['date'])
    if len({e['date'] for e in result}) != len(result):
        raise ValueError('Duplicate corporate action date')
    return result


def simulate(prices, actions, start, end, reinvest=True):
    if start not in prices or end not in prices or start >= end:
        raise ValueError('Invalid price endpoints')
    shares, cash, split_factor = 1., 0., 1.
    ledger, schedule = [], []
    for i, e in enumerate(actions):
        if start < e['date'] <= end:
            trade = min((d for d in prices if e['date'] <= d <= end), default=None)
            item = {**e, 'reinvest_date': trade, 'close': prices[trade] if trade else None}
            ledger.append(item)
            schedule.append((e['date'], 0, i, item))
            if reinvest and trade:
                schedule.append((trade, 1, i, item))
    for day, stage, _, item in sorted(schedule, key=lambda r: r[:3]):
        if stage == 0:
            before = shares
            distribution = before * item['dps']
            shares *= 1 + item['bonus']
            split_factor *= 1 + item['bonus']
            cash += distribution
            item.update(shares_before=before, dividend_cash=distribution, reinvest_shares=0, shares_after=shares)
        else:
            added = item['dividend_cash'] / prices[day]
            shares += added
            cash -= item['dividend_cash']
            item.update(reinvest_shares=added, shares_after=shares)
    wealth = shares * prices[end] + cash
    return {'start_date': start, 'end_date': end, 'start_price': prices[start], 'end_price': prices[end],
            'years': (date.fromisoformat(end) - date.fromisoformat(start)).days / 365.25,
            'wealth_multiple': wealth / prices[start], 'total_return': wealth / prices[start] - 1,
            'ending_shares': shares, 'cash': cash, 'split_factor': split_factor, 'ledger': ledger}


def average_dividend_yield(prices, held_cash):
    """Paid calendar-year cash converted to year-end share units, divided by actual years."""
    split_factor, annual = 1., []
    start, end = held_cash['start_date'], held_cash['end_date']
    for year in range(int(start[:4]), int(end[:4]) + 1):
        days = [d for d in prices if d.startswith(str(year)) and start <= d <= end]
        if not days:
            continue
        dividends = 0.
        for item in held_cash['ledger']:
            if item['date'].startswith(str(year)):
                dividends += item['dividend_cash']
                split_factor *= 1 + item['bonus']
        last = max(days)
        annual.append({'year': year, 'cash_per_initial_share': dividends,
                       'year_end_split_factor': split_factor, 'price_date': last,
                       'price': prices[last], 'yield': dividends / (split_factor * prices[last])})
    return sum(r['yield'] for r in annual) / held_cash['years'], annual


def eps_pe_decomposition(start_price, end_price, start_eps, end_eps, split_factor, years, avg_yield):
    eps = (end_eps * split_factor / start_eps) ** (1 / years) - 1
    pe = ((end_price / end_eps) / (start_price / start_eps)) ** (1 / years) - 1
    return eps, pe, (1 + eps) * (1 + pe) * (1 + avg_yield) - 1


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        yearly = list(pool.map(fetch_year, range(2001, 2026)))
    prices = {day: value for series in yearly for day, value in series.items()}
    actions = events()
    latest = max(prices)
    if latest != '2025-12-31':
        raise ValueError('Expected full 2025 year-end price')
    if min(prices) != '2001-08-27':
        raise ValueError('Expected first listing trading day')
    annual = {r['year']: r for r in json.loads((ROOT / 'dashboard/stock_data/600519.json').read_text())['annual']}
    with (ROOT / '02_原始资料/04_AkShare数据/dividend/600519.csv').open(encoding='utf-8-sig') as stream:
        ipo_eps = float(next(r for r in csv.DictReader(stream) if r['报告期'] == '2001-12-31')['每股收益'])
    results = []
    for label, start_year in [('近1年', 2024), ('近3年', 2022), ('近5年', 2020), ('近10年', 2015), ('上市以来', None)]:
        start = min(prices) if start_year is None else max(d for d in prices if d.startswith(str(start_year)))
        reinvested = simulate(prices, actions, start, latest)
        held_cash = simulate(prices, actions, start, latest, False)
        n = reinvested['years']
        row = {**reinvested, 'label': label, 'annualized_return': reinvested['wealth_multiple'] ** (1/n) - 1,
               'cash_annualized_return': held_cash['wealth_multiple'] ** (1/n) - 1,
               'cash_dividends_per_initial_share': held_cash['cash'],
               'dividend_reinvestment_annual_factor': (reinvested['ending_shares']/reinvested['split_factor']) ** (1/n) - 1}
        avg_yield, yield_ledger = average_dividend_yield(prices, held_cash)
        start_eps = annual[start_year]['basic_eps'] if start_year in annual else ipo_eps
        end_eps = annual[2025]['basic_eps']
        eps, pe, approx = eps_pe_decomposition(prices[start], prices[latest], start_eps, end_eps,
                                              row['split_factor'], n, avg_yield)
        row.update(eps_cagr=eps, pe_cagr=pe, avg_dividend_yield=avg_yield, decomposition_annual_return=approx,
                   start_eps=start_eps, end_eps=end_eps, start_pe=prices[start]/start_eps,
                   end_pe=prices[latest]/end_eps, annual_dividend_yields=yield_ledger,
                   eps_basis='ex_post_fiscal_year_basic_eps_adjusted_for_bonus_shares',
                   decomposition_gap=approx-row['annualized_return'])
        reconstructed = (1+eps)*(1+pe)*(1+row['dividend_reinvestment_annual_factor']) - 1
        if abs(reconstructed - row['annualized_return']) > 1e-10:
            raise AssertionError('Exact return decomposition does not reconcile')
        results.append(row)
    pack = {'generated_at': datetime.now(timezone.utc).isoformat(), 'cutoff': latest,
            'method': 'gross_dividends_reinvested_at_ex_date_or_next_trade_close_fractional_shares_no_costs',
            'special_dividends_added': SPECIALS, 'results': results}
    output = REPORTS / '贵州茅台分红再投资回测_20261117.json'
    output.write_text(json.dumps(pack, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    pct = lambda v: '—' if v is None else f'{v*100:.2f}%'
    lines = ['# 贵州茅台股东回报：分红再投资回测', '',
             '截止日：2025-12-31，与上一版相同；不是截至2026-11-17的滚动收益。', '',
             '## 五个区间', '',
             '| 区间 | EPS年化增长 | PE年化变化 | 平均股息率 | 分解年化回报（近似） | 现金分红再投入年化 | 现金分红不再投入年化 |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for r in results:
        lines.append('| ' + r['label'] + ' | ' + ' | '.join(pct(r[key]) for key in ['eps_cagr', 'pe_cagr', 'avg_dividend_yield', 'decomposition_annual_return', 'annualized_return', 'cash_annualized_return']) + ' |')
    lines += ['', '| 区间 | 起始日 | 起点全年EPS（事后） | 终点全年EPS | 期初PE | 期末PE | 送转倍数 |', '| --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for r in results:
        lines.append(f"| {r['label']} | {r['start_date']} | {r['start_eps']:.2f} | {r['end_eps']:.2f} | {r['start_pe']:.4f} | {r['end_pe']:.4f} | {r['split_factor']:.7f} |")
    lines += ['', '## 计算方法', '',
              '初始买入1股。每笔事件以事件发生前持股计算现金分红，送转先按原持股增加股份，再把税前分红按除息日未复权收盘价买回股票，允许碎股；如停牌则延至首个交易日买回。未使用复权价格，避免再加分红导致重复计算。', '',
              '持股更新：Q新 = Q旧 × (1 + 送转比例) + Q旧 × 每股现金分红 / 除息日收盘价。', '',
              '年化总回报 = [期末持股 × 期末未复权收盘价 / 初始买入价格]^(1/实际持有年数) − 1，实际年数为持有天数/365.25。', '',
              '该口径为理论除息日再投资，不逐笔核对红利实际到账日；不扣税费、不限制100股交易单位、不计滑点。严格到账日回测需补全所有历史现金发放日期。', '',
              'EPS年化增长 = [期末EPS × 累计送转倍数 / 期初EPS]^(1/实际年数) − 1；PE年化变化 = [(期末价/期末EPS)/(期初价/期初EPS)]^(1/实际年数) − 1。采用事后全年EPS，不表示买入时可得。上市以来起点使用本地分红表2001年全年EPS1.59元，不是IPO当日已知EPS或TTM；早期EPS原年报未另行核对。', '',
              '平均股息率 = 区间内各公历年（实际取得现金分红 / 按送转调整后的当年末持股市值）之和 / 实际持有年数。不复投持仓用于计量现金；无分红年份计零。股改现金对价也计入现金分配，因此上市以来此列为含对价的平均现金分配率。', '',
              '分解年化回报（近似）= (1 + EPS年化增长) × (1 + PE年化变化) × (1 + 平均股息率) − 1。平均股息率不能精确刻画每笔买回价格和分红时点，故与直接模拟复投的年化不必相等；这也不构成对截图未知公式的完全复现。', '',
              '| 区间 | EPS年化增长（送转归一） | PE年化变化 | 分红再投资等效年化因子 |',
              '| --- | ---: | ---: | ---: |']
    for r in results:
        lines.append(f"| {r['label']} | {pct(r['eps_cagr'])} | {pct(r['pe_cagr'])} | {pct(r['dividend_reinvestment_annual_factor'])} |")
    lines += ['', '分红再投资等效因子是持股增长剔除送转后的年化因子，不是平均股息率。EPS、PE与此等效因子三者的增长因子乘积与模拟复投总回报严格闭合；六项总表使用平均股息率的分解回报则为近似。', '',
              '## 更正上一版', '',
              '- 上一版按利润归属年度累加DPS，与实际持有期间取得的红利不同。现按实施除息日期归档。',
              '- 原分红表漏了2022年12月27日21.91元/股和2023年12月20日19.106元/股特别分红，已核对实施公告补入本次事件表。',
              '- 2006年5月24日每股0.591元股改现金对价，已按新浪分红详细记录补入。该项尚未取得原始公告PDF；上市以来结果包含这一来源限制。2006年5月19日至24日期间停牌，两笔现金分别按各自权益持股计算，到5月25日复牌收盘再买回，未在停牌期虚构成交。',
              '- 长期持有必须处理2011、2014、2015等送股，不能只比较未复权价格。上市以来现从2001-08-27首日收盘买入，不用发行价，也不再用2006年冒充。',
              '- 所有年末端点均重新取腾讯未复权日线；若与旧快照不一致，以本次保存的日线为本回测数据，不修改研究台原快照。', '',
              '## 数据与可复算记录', '',
              '- 每年行情请求、原始响应和抓取时间保存在 `02_原始资料/04_AkShare数据/shareholder_return/600519/prices_*.json`。',
              '- 常规分红及送转来自本地已实施事件表；两次特别分红来源如下。',
              *[f"- [{e['date']}现金事件来源]({e['source']})：{e['dps']}元/股。" for e in SPECIALS],
              '- 同名JSON保存五个区间的每笔分红、送转、买回价格及前后持股数量。图片未给出截止日与交易规则，不能认定已复现图片数值。']
    target = REPORTS / '贵州茅台分红再投资回测_20261117.md'
    target.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    old = REPORTS / '贵州茅台股东回报回测_20261116.md'
    if old.exists() and not old.read_text().startswith('> 已更正'):
        old.write_text('> 已更正：本报告未按实际除息事件复投，且漏算特别分红及长期送转。请使用《贵州茅台分红再投资回测_20261117.md》，旧数字不作为收益结论。\n\n'+old.read_text(), encoding='utf-8')
    print(json.dumps({'report':str(target), 'results':[{k:r[k] for k in ['label','start_date','start_price','end_price','annualized_return','cash_annualized_return','total_return','ending_shares']} for r in results]},ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
