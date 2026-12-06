# -*- coding: utf-8 -*-
"""构建宁德时代研究台；只读取原始快照，不覆盖采集批次。标准库即可运行。"""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import json, re, hashlib
from segment_history import build_segments
from operating_history import build_operating

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / '02_原始资料/渠道数据'
OUT = ROOT / 'dashboard'
D = Decimal

def read(path): return json.loads(path.read_text(), parse_float=D)
def normal(v):
    if v is None or isinstance(v, bool): return None
    try: return D(str(v))
    except Exception: return None

def add(*vs): return None if any(v is None for v in vs) else sum(vs, D(0))
def sub(a,b): return None if a is None or b is None else a-b
def ratio(a,b,factor=100): return a/b*factor if a is not None and b is not None and b>0 else None

def main():
    snapshots={k:read(RAW/f'sina_{k}.json') for k in ['income','balance','cashflow']}
    raw={k:{r['报告日']:r for r in p['records']} for k,p in snapshots.items()}
    dates=sorted(set(raw['income']) & set(raw['balance']) & set(raw['cashflow']))
    specs=[]
    def spec(key,label,group,unit,formula,field=None,table=None):
        specs.append(dict(key=key,label=label,group=group,unit=unit,formula=formula,field=field,table=table))
    fields={
      'income': [('revenue','营业收入','profit','营业收入'),
      ('cost','营业成本','profit','营业成本'),
      ('net_profit','归母净利润','profit','归属于母公司所有者的净利润'),
      ('consolidated_profit','合并净利润','profit','净利润'),
      ('operating_profit','营业利润','profit','营业利润'),
      ('pretax','利润总额','profit','利润总额'),
      ('tax','所得税费用','profit','所得税费用'),
      ('minority','少数股东损益','profit','少数股东损益'),
      ('rd','研发费用','expense','研发费用'),
      ('selling','销售费用','expense','销售费用'),
      ('admin','管理费用','expense','管理费用'),
      ('finance','财务费用','expense','财务费用'),
      ('tax_add','税金及附加','expense','营业税金及附加'),
      ('investment_income','投资收益','expense','投资收益'),
      ('associate_income','联营合营投资收益','expense','对联营企业和合营企业的投资收益'),
      ('other_income','其他收益','expense','其他收益'),
      ('fair_value','公允价值变动收益','expense','公允价值变动收益'),
      ('asset_impairment','资产减值损益','expense','资产减值损失'),
      ('credit_impairment','信用减值损益','expense','信用减值损失')],
      'cashflow': [('cfo','经营活动现金流净额','cash','经营活动产生的现金流量净额'),
      ('capex','现金资本开支','cash','购建固定资产、无形资产和其他长期资产所支付的现金'),
      ('cash_sales','销售收现','cash','销售商品、提供劳务收到的现金'),
      ('cfi','投资活动现金流净额','cash','投资活动产生的现金流量净额'),
      ('cff','筹资活动现金流净额','cash','筹资活动产生的现金流量净额'),
      ('cash_delta','现金及等价物净增加','cash','现金及现金等价物净增加额'),
      ('cash_equivalents','期末现金及现金等价物','balance','期末现金及现金等价物余额')],
      'balance': [('cash','货币资金','balance','货币资金'),
      ('assets','总资产','balance','资产总计'),
      ('liabilities','总负债','balance','负债合计'),
      ('equity','归母权益','balance','归属于母公司股东权益合计'),
      ('total_equity','合并所有者权益','balance','所有者权益(或股东权益)合计'),
      ('receivables','应收账款','working','应收账款'),
      ('notes_receivable','应收票据','working','应收票据'),
      ('receivable_finance','应收款项融资','working','应收款项融资'),
      ('inventory','存货','working','存货'),
      ('prepay','预付款项','working','预付款项'),
      ('payables','应付账款','working','应付账款'),
      ('notes_payable','应付票据','working','应付票据'),
      ('contract_liabilities','合同负债','working','合同负债'),
      ('provisions','预计负债','balance','预计非流动负债'),
      ('current_assets','流动资产','balance','流动资产合计'),
      ('current_liabilities','流动负债','balance','流动负债合计'),
      ('fixed_assets','固定资产','balance','固定资产及清理合计'),
      ('construction','在建工程','balance','在建工程合计'),
      ('short_debt','短期借款','balance','短期借款'),
      ('long_debt','长期借款','balance','长期借款'),
      ('bonds','应付债券','balance','应付债券'),
      ('current_long_debt','一年内到期非流动负债','balance','一年内到期的非流动负债'),
      ('leases','租赁负债','balance','租赁负债')]
    }
    for table, rows in fields.items():
        for key,label,group,field in rows:
            spec(key,label,group,'亿元','期末余额' if table=='balance' or key=='cash_equivalents' else '本窗口流量',field,table)
    derived=[('gross_profit','毛利润','profit','亿元','营业收入 − 营业成本'),
      ('gross_margin','毛利率','profit','%','毛利润 / 营业收入'),
      ('net_margin','归母净利率','profit','%','归母净利润 / 营业收入'),
      ('consolidated_margin','合并净利率','profit','%','合并净利润 / 营业收入'),
      ('operating_margin','营业利润率','profit','%','营业利润 / 营业收入'),
      ('rd_ratio','研发费用率','expense','%','研发费用 / 营业收入'),
      ('selling_ratio','销售费用率','expense','%','销售费用 / 营业收入'),
      ('admin_ratio','管理费用率','expense','%','管理费用 / 营业收入'),
      ('cash_surplus','CFO − 现金CapEx','cash','亿元','合并经营现金净额 − 购建长期资产现金支出；非归母FCFE'),
      ('cash_conversion','现金利润比（合并）','cash','%','合并经营现金净额 / 合并净利润；归属层级一致'),
      ('capex_ratio','资本开支 / 营收','cash','%','现金CapEx / 营业收入'),
      ('cash_sales_ratio','销售收现 / 营收','cash','%','销售收现（含税、跨期） / 营业收入'),
      ('debt','金融债务代理值','balance','亿元','短期借款+长期借款+应付债券+一年内到期非流动负债+租赁负债；含保守代理项'),
      ('net_cash','货币资金 − 债务代理','balance','亿元','货币资金 − 金融债务代理值；未扣受限资金，不等于可分配现金'),
      ('leverage','资产负债率','balance','%','总负债 / 总资产'),
      ('current_ratio','流动比率','balance','倍','流动资产 / 流动负债'),
      ('quick_ratio','速动比率（简化）','balance','倍','（流动资产 − 存货）/ 流动负债'),
      ('roe','平均权益回报（年化）','returns','%','归母净利润 / 期初期末平均归母权益 × 年化因子；非加权ROE'),
      ('roa','平均资产回报（年化）','returns','%','合并净利润 / 期初期末平均资产 × 年化因子'),
      ('dso','应收账款周转天数','working','天','期初期末平均应收账款 / 营业收入 × 窗口天数；不含票据'),
      ('dio','存货周转天数','working','天','期初期末平均存货 / 营业成本 × 窗口天数'),
      ('dpo','应付账款周转天数','working','天','期初期末平均应付账款 / 营业成本 × 窗口天数；不含票据'),
      ('ccc','现金转换周期（简化）','working','天','应收天数 + 存货天数 − 应付天数；不含票据及融资款')]
    for args in derived: spec(*args)
    stock_keys={s['key'] for s in specs if s['table']=='balance'}|{'cash_equivalents'}
    records={mode:{} for mode in ['ytd','quarter','ttm']}
    for dt in dates:
        year=int(dt[:4]); month=int(dt[4:6]); prev=f'{year-1}{dt[4:]}'; annual=f'{year-1}1231'
        qprev=f'{year}{(month-3):02d}'+('31' if month==6 else '30') if month>3 else None
        for mode in records:
            r={};flow_complete=True
            for s in specs:
                if not s['table']:continue
                table=s['table']; key=s['key'];field=s['field']; value=normal(raw[table][dt].get(field))
                if key not in stock_keys:
                    if mode=='quarter' and qprev:
                        value=sub(value,normal(raw[table].get(qprev,{}).get(field)))
                    if mode=='ttm' and month!=12:
                        value=sub(add(normal(raw[table].get(annual,{}).get(field)),value),normal(raw[table].get(prev,{}).get(field)))
                r[key]=value/D('100000000') if value is not None else None
            r['gross_profit']=sub(r['revenue'],r['cost'])
            r['cash_surplus']=sub(r['cfo'],r['capex'])
            r['debt']=add(*(r[k] for k in ['short_debt','long_debt','bonds','current_long_debt','leases']))
            r['net_cash']=sub(r['cash'],r['debt'])
            for key,a,b in [('gross_margin','gross_profit','revenue'),
      ('net_margin','net_profit','revenue'),
      ('consolidated_margin','consolidated_profit','revenue'),
      ('operating_margin','operating_profit','revenue'),
      ('rd_ratio','rd','revenue'),
      ('selling_ratio','selling','revenue'),
      ('admin_ratio','admin','revenue'),
      ('cash_conversion','cfo','consolidated_profit'),
      ('capex_ratio','capex','revenue'),
      ('cash_sales_ratio','cash_sales','revenue'),
      ('leverage','liabilities','assets'),
      ('current_ratio','current_assets','current_liabilities')]:
                r[key]=ratio(r[a],r[b],1 if key=='current_ratio' else 100)
            r['quick_ratio']=ratio(sub(r['current_assets'],r['inventory']),r['current_liabilities'],1)
            start=annual if mode=='ytd' else (qprev or annual) if mode=='quarter' else prev
            days=90 if mode=='quarter' else 365 if mode=='ttm' else D(365)*month/12
            factor=D(365)/days
            def avg(key):
                s=next(x for x in specs if x['key']==key)
                v=normal(raw['balance'].get(start,{}).get(s['field']))
                return (v/D('100000000')+r[key])/2 if v is not None and r[key] is not None else None
            r['roe']=ratio(r['net_profit'],avg('equity'))
            r['roa']=ratio(r['consolidated_profit'],avg('assets'))
            for k in ['roe','roa']: r[k]=r[k]*factor if r[k] is not None else None
            for k,a,b in [('dso','receivables','revenue'),
      ('dio','inventory','cost'),
      ('dpo','payables','cost')]: r[k]=ratio(avg(a),r[b],days)
            r['ccc']=sub(add(r['dso'],r['dio']),r['dpo'])
            records[mode][dt]=r
    # PDF supplement: literal numbers in 千元, reconciled to archived PDF text.
    sources=read(ROOT/'02_原始资料/来源登记-20261206.json')
    byid={s['id']:s for s in sources}
    def pdfpage(sid,page):
        txt=(ROOT/byid[sid]['txt']).read_text()
        match=re.search(rf'=== PDF页 {page} ===\n(.*?)(?==== PDF页|\Z)',txt,re.S)
        if not match: raise ValueError(f'Missing page {sid}/{page}')
        return match[1]
    products, industry = build_operating(ROOT)
    provision_page=pdfpage('N1225441586',148)
    provisions=[]
    for name in ['售后综合服务费','销售返利','弃置费用及其他']:
        m=re.search(name+r'\s+([\d,]+)\s+([\d,]+)',provision_page)
        if not m: raise ValueError(name)
        provisions.append(dict(name=name,value=D(m[1].replace(',',''))/100000,prior=D(m[2].replace(',',''))/100000))
    checks=[]
    def check(name,ok,detail): checks.append(dict(name=name,passed=bool(ok),detail=detail))
    for dt in dates:
        if dt<'20180101': continue
        r=records['ytd'][dt]
        if all(r[k] is not None for k in ['assets','liabilities','total_equity']):
            err=abs(r['assets']-r['liabilities']-r['total_equity'])
            check('资产=负债+权益 / '+dt,err<D('.0001'),str(err)+' 亿元舍入差')
        if all(r[k] is not None for k in ['pretax','tax','consolidated_profit']):
            err=abs(r['pretax']-r['tax']-r['consolidated_profit'])
            check('税前利润-税费=合并净利 / '+dt,err<D('.0001'),str(err)+' 亿元舍入差')
    # Verify headline values against literal amounts in Q3 PDF, not just the model.
    q3text=(ROOT/byid['N1225613175']['txt']).read_text()
    for key in ['revenue','net_profit','cfo','capex','assets']:
        s=next(x for x in specs if x['key']==key)
        amount=raw[s['table']]['20260930'][s['field']]/1000
        literal=f'{amount:,.0f}'
        check('2026Q3 PDF金额 / '+s['label'],literal in q3text,f'{literal} 千元')
    model=read(ROOT/'08_估值/估值与财务复算-20261206.json')
    for key,mkey in [('net_profit','ttm_profit'),
      ('cfo','ttm_cfo'),
      ('capex','ttm_capex')]:
        val=records['ttm']['20260930'][key]; check('TTM对照已有模型 / '+key,abs(val-D(model['metrics'][mkey]))<D('.000001'),str(val))
    check('2026H1预计负债明细合计',abs(sum(p['value'] for p in provisions)-records['ytd']['20260630']['provisions'])<D('.00001'),'PDF148页明细与三表余额')
    by_period={p['period']:p for p in products}
    check('产销覆盖2018年至2026H1', len(products)==9 and by_period['20181231']['capacity'] is None and by_period['20260630']['sales'] is None, '9期，2018无产能，2026H1无销量')
    check('2018实物表为动力电池且销量21.31', by_period['20181231']['volume_scope']=='动力电池系统' and by_period['20181231']['sales']==D('21.31'), '年报实物表')
    check('2020电池系统销量46.84且动力44.45', by_period['20201231']['sales']==D('46.84') and by_period['20201231']['power_sales']==D('44.45'), '总销量与动力分项')
    check('2024产能676利用率76.33销量475', by_period['20241231']['capacity']==676 and by_period['20241231']['utilization']==D('76.33') and by_period['20241231']['sales']==475, '2024年报产销表')
    h1_power=next(x for x in by_period['20260630']['products'] if x['name']=='动力电池系统')
    check('2026H1动力收入与毛利率', abs(h1_power['revenue']-D('1921.24890'))<D('0.0001') and h1_power['margin']==D('20.63'), '中报10%以上业务表')
    y25=by_period['20251231']
    check('2025产量748销量661利用率96.9', y25['production']==748 and y25['sales']==661 and y25['utilization']==D('96.9'), '2025年报产销表')
    manifests=[]
    for kind,snap in snapshots.items():
        file=RAW/f'sina_{kind}.json'
        manifests.append(dict(id='ak_'+kind,title={'income':'利润表','balance':'资产负债表','cashflow':'现金流量表'}[kind],provider='AKShare → 新浪财经 → 公司披露',function='stock_financial_report_sina',version=snap['akshare_version'],retrieved_at=snap['retrieved_at'],rows=len(snap['records']),file=str(file.relative_to(ROOT)),sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
    segments,segment_reports,segment_source,segment_checks=build_segments(ROOT,records['ytd'])
    sources.extend(s for s in segment_reports if s['id'] not in {x['id'] for x in sources})
    manifests.append(segment_source)
    checks.extend(segment_checks)
    out=dict(segments=segments,industry=industry,company=dict(name='宁德时代',ticker='300750.SZ',h_ticker='03750.HK'),as_of='2026-12-06',latest='20260930',unit='亿元人民币',periods=[d for d in dates if d>='20180101'],metrics=specs,records=records,groups=[dict(id=k,label=v) for k,v in [('profit','盈利能力'),
      ('expense','费用与收益'),
      ('cash','现金流量'),
      ('balance','资产与负债'),
      ('working','营运效率'),
      ('returns','资本回报')]],products=products,provisions=dict(period='20260630',source='N1225441586',page=148,items=provisions),sources=sources,raw_sources=manifests,valuation=model,checks=checks,limitations=['AKShare MCP三表请求返回相同2014—2021摘要；未作为最新三表。采用2026-12-06已归档的AKShare新浪三表快照。','新浪字段缺失保留null，不以零替代；累计差分和TTM均来自本批次聚合快照，历史重述及修订可能影响可比性。','地区历史使用2018—2025年报及2018—2026半年报；部分半年报未覆盖全收入。','电池产销和分部毛利来自2018—2025年报及2026H1原文。2018实物表是动力电池系统，未披露产能利用率；未进入10%以上成本表的业务不回填毛利率。2026H1产能是半年口径，不与全年产能比增减。','行业2018—2023为原分析表转引，未回查工信部/EVTank历史原文；2024年起分别标注EVTank出货、工信部产量和动力电池联盟口径。','现金CapEx不区分维持/扩张；CFO-CapEx为合并简化剩余现金，非归母FCFE。','金融债务代理含全部一年内到期非流动负债；货币资金含受限成分，不直接等于可分配现金。','年化回报和周转采用365天/单季90天简化约定，不是法定加权ROE。'])
    def encode(x):
        if isinstance(x,D):return float(x)
        raise TypeError(type(x).__name__)
    OUT.mkdir(exist_ok=True)
    (OUT/'data.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,default=encode))
    report=dict(as_of=out['as_of'],count=len(checks),passed=sum(c['passed'] for c in checks),checks=checks)
    (ROOT/'14_质量检查/dashboard/data_checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    assert all(c['passed'] for c in checks),[c for c in checks if not c['passed']]
    print(f'构建完成：{len(specs)} 指标，{len(out["periods"])} 报告期，{len(checks)} 数据核验通过')

if __name__=='__main__':main()
