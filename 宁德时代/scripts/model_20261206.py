"""宁德时代研究模型；Decimal运算，事实与研究假设分开。金额亿元，股本亿股。"""
from pathlib import Path
from decimal import Decimal as D,getcontext
from datetime import date
import json,csv

getcontext().prec=36
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'02_原始资料/渠道数据'
OUT=ROOT/'08_估值'
N=D('46.27249686') # 2026-11-30注册股本；不预支未来回购注销
A,H,FX=D('205.02'),D('302.8'),D('.856')
H_RMB=H*FX
STUB=D((date(2026,12,31)-date(2026,12,4)).days)/D('365.25')
CASES=[
 dict(name='悲观',profit_2027=D('650'),growth_2028_2031=D('0'),growth_2032_2036=D('-.02'),cash_conversion=D('.45'),payout=D('.4'),static_pe=D('13'),terminal_g=D('0'),terminal_roic=D('.10')),
 dict(name='基准',profit_2027=D('900'),growth_2028_2031=D('.08'),growth_2032_2036=D('.04'),cash_conversion=D('.65'),payout=D('.5'),static_pe=D('16'),terminal_g=D('.01'),terminal_roic=D('.15')),
 dict(name='乐观',profit_2027=D('1150'),growth_2028_2031=D('.12'),growth_2032_2036=D('.06'),cash_conversion=D('.8'),payout=D('.55'),static_pe=D('20'),terminal_g=D('.02'),terminal_roic=D('.20')),
]

def load(kind):return json.loads((RAW/('sina_'+kind+'.json')).read_text(),parse_float=D,parse_int=D)['records']
def get(kind,dt):return next(x for x in load(kind) if x['报告日']==dt)
def billion(x):return x/D('100000000')
def irr(flows):
    lo,hi=D('-.95'),D('2')
    def npv(r):return sum(v/(1+r)**(D(i)+STUB if i else D(0)) for i,v in enumerate(flows))
    for _ in range(180):
        mid=(lo+hi)/2
        if npv(mid)>0:lo=mid
        else:hi=mid
    return (lo+hi)/2

def value(c,r=D('.08'),terminal=True,conversion=None):
    cash=c['cash_conversion'] if conversion is None else conversion
    rows=[];pv=D(0)
    for i in range(10):
        profit=c['profit_2027']*(1+c['growth_2028_2031'])**min(i,4)*(1+c['growth_2032_2036'])**max(i-4,0)
        fcfe=profit*cash;div=profit*c['payout'];df=(1+r)**(D(i+1)+STUB)
        pv+=fcfe/df
        rows.append(dict(year=2027+i,profit=profit,owner_cash=fcfe,dividend=div,pv=fcfe/df))
    # P_(t+1)/P_t = 1+g; terminal P/E uses next year's earnings, not P_2036.
    multiple=(1-c['terminal_g']/c['terminal_roic'])/(r-c['terminal_g'])
    terminal_value=rows[-1]['profit']*(1+c['terminal_g'])*multiple if terminal else D(0)
    terminal_pv=terminal_value/(1+r)**(10+STUB)
    total=pv+terminal_pv
    terminal_weight=terminal_pv/total if total else D(0)
    cash_irr_A=[-A*N]+[x['owner_cash'] for x in rows]
    cash_irr_H=[-H_RMB*N]+[x['owner_cash'] for x in rows]
    div_irr_A=[-A*N]+[x['dividend'] for x in rows]
    div_irr_H=[-H_RMB*N]+[x['dividend'] for x in rows]
    for flows in [cash_irr_A,cash_irr_H,div_irr_A,div_irr_H]:flows[-1]+=terminal_value
    return dict(name=c['name'],discount=r,eps_2027=c['profit_2027']/N,dps_2027=c['profit_2027']*c['payout']/N,
                static_pe_value=c['profit_2027']/N*c['static_pe'],dcf=total/N,explicit_pv=pv/N,
                terminal_pv=terminal_pv/N,terminal_weight=terminal_weight,terminal_pe=multiple,
                owner_cash_irr_A=irr(cash_irr_A),owner_cash_irr_H=irr(cash_irr_H),
                dividend_only_irr_A=irr(div_irr_A),dividend_only_irr_H=irr(div_irr_H),
                rows=rows)

def main():
    OUT.mkdir(exist_ok=True)
    historical=[]
    for y in range(2021,2026):
        dt=str(y)+'1231';i,b,c=get('income',dt),get('balance',dt),get('cashflow',dt)
        row=dict(year=y,revenue=billion(i['营业收入']),profit=billion(i['归属于母公司所有者的净利润']),
                 gross_margin=(i['营业收入']-i['营业成本'])/i['营业收入'],rd=billion(i['研发费用']),
                 cfo=billion(c['经营活动产生的现金流量净额']),capex=billion(c['购建固定资产、无形资产和其他长期资产所支付的现金']),
                 cash=billion(b['货币资金']),assets=billion(b['资产总计']),equity=billion(b['归属于母公司股东权益合计']))
        row['simple_surplus']=row['cfo']-row['capex'];historical.append(row)
    i=get('income','20260930');b=get('balance','20260930');cf=get('cashflow','20260930');half=get('cashflow','20260630')
    prior_i=get('income','20250930');prior_cf=get('cashflow','20250930');annual=historical[-1]
    profit=billion(i['归属于母公司所有者的净利润']);cfo=billion(cf['经营活动产生的现金流量净额']);capex=billion(cf['购建固定资产、无形资产和其他长期资产所支付的现金'])
    ttm_profit=annual['profit']+profit-billion(prior_i['归属于母公司所有者的净利润'])
    ttm_cfo=annual['cfo']+cfo-billion(prior_cf['经营活动产生的现金流量净额'])
    ttm_capex=annual['capex']+capex-billion(prior_cf['购建固定资产、无形资产和其他长期资产所支付的现金'])
    metrics=dict(a_price=A,h_price_hkd=H,hkd_cny=FX,h_rmb=H_RMB,h_premium=H_RMB/A-1,registered_shares=N,
        non_treasury_shares=D('45.98930642'),a_shares=D('44.08949386'),h_shares=D('2.183003'),
        a_equivalent_cap=A*N,h_equivalent_cap=H_RMB*N,
        combined_cap=A*D('44.08949386')+H_RMB*D('2.183003'),
        ttm_profit=ttm_profit,ttm_cfo=ttm_cfo,ttm_capex=ttm_capex,
        ttm_simple_surplus=ttm_cfo-ttm_capex,ttm_pe_A=A*N/ttm_profit,ttm_pe_H=H_RMB*N/ttm_profit,
        ttm_recurring_profit=D('645.07864')+D('578.75782')-D('436.19225'),
        q3_cfo=cfo-billion(half['经营活动产生的现金流量净额']),
        q3_capex=capex-billion(half['购建固定资产、无形资产和其他长期资产所支付的现金']),
        q3_profit=D('212.46061'),ytd_simple_surplus=cfo-capex,
        ytd_gross_margin=(i['营业收入']-i['营业成本'])/i['营业收入'],
        prior_ytd_gross_margin=(prior_i['营业收入']-prior_i['营业成本'])/prior_i['营业收入'],
        cash=billion(b['货币资金']),cash_equivalents=D('3333.97571'),
        financial_debt_proxy=sum(billion(b[k]) for k in ['短期借款','长期借款','应付债券','一年内到期的非流动负债','租赁负债']),
        balance_reconciliation=billion(b['资产总计']-b['负债合计']-b['所有者权益(或股东权益)合计']),
        annual2025_dps=D('7.964'),ttm_dps_events=D('8.368'),
        historical_annual_yield_A=D('7.964')/A,historical_annual_yield_H=D('7.964')/H_RMB)
    cases=[value(c) for c in CASES]
    sensitivity=[dict(discount=r,results=[{k:v for k,v in value(c,D(r)).items() if k in ['name','dcf','owner_cash_irr_A','dividend_only_irr_A']} for c in CASES]) for r in ['.06','.07','.08','.09','.10']]
    base=CASES[1]
    # DCF is linear in starting earnings at fixed growth and conversion.
    reverse=dict(profit_for_A_price=base['profit_2027']*A/cases[1]['dcf'],
        profit_for_H_price=base['profit_2027']*H_RMB/cases[1]['dcf'],
        normalized_profit_for_13pe=A*N/13,normalized_profit_for_16pe=A*N/16,
        normalized_profit_for_20pe=A*N/20,
        pe_base_margin20=cases[1]['static_pe_value']*D('.8'),dcf_base_margin20=cases[1]['dcf']*D('.8'))
    tests=dict(shares_sum=D('44.08949386')+D('2.183003')==N,
               bs_balance=abs(metrics['balance_reconciliation'])<D('.0001'),
               base_increases_when_r_falls=value(base,D('.07'))['dcf']>cases[1]['dcf'],
               base_decreases_when_cash_conversion_falls=value(base,conversion=D('.55'))['dcf']<cases[1]['dcf'],
               irr_reconciles_to_discount=abs(irr([-cases[1]['dcf']*N]+[x['owner_cash'] for x in cases[1]['rows'][:-1]]+[cases[1]['rows'][-1]['owner_cash']+cases[1]['rows'][-1]['profit']*(1+base['terminal_g'])*cases[1]['terminal_pe']])-D('.08'))<D('0.000000001'))
    assert all(tests.values()),tests
    result=dict(research_date='2026-12-06',valuation_date='2026-12-04',metrics=metrics,historical=historical,
        assumptions=CASES,cases=cases,sensitivity=sensitivity,reverse=reverse,checks=tests,
        model_scope='现金转化系数为归母正常化利润到可分配现金的综合假设；非机械合并CFO乘比例。未额外加净现金或联营股权，避免重复计价。')
    (OUT/'估值与财务复算-20261206.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str))
    with (OUT/'历史财务-20261206.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(historical[0]));w.writeheader();w.writerows(historical)
    summary={k:v for k,v in result.items() if k not in ['historical','cases']}
    summary['cases']=[{k:v for k,v in c.items() if k!='rows'} for c in cases]
    print(json.dumps(summary,ensure_ascii=False,indent=2,default=str))

if __name__=='__main__':main()
