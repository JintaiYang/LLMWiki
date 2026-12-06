"""2026-12-05追加研究：Decimal复算；不改写旧基线。金额亿元，股本亿股。"""
from decimal import Decimal as D, getcontext
from datetime import date
from pathlib import Path
import json

getcontext().prec = 36
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '02_原始资料/深度研究_20261205'

def dec(x):
    if isinstance(x, dict): return {k: dec(v) for k,v in x.items()}
    if isinstance(x, list): return [dec(v) for v in x]
    if isinstance(x, (int,float)): return D(str(x))
    return x

ASSUMPTIONS = dec(json.loads((ROOT/'data/valuation_assumptions.json').read_text()))
N = D('218.66434304')
OLD = D('216.89434304')
A, H, FX = D('49.66'), D('38.34'), D('.856')
NEW_CASH = D('67.2637') * FX
STUB = D((date(2026,12,31)-date(2026,12,4)).days) / D('365.25')

def value(case, discount=None, horizon=30, capex_change=D(0), shares=N, stub=STUB):
    # Same economics as original 11/03 research; no automatic rerating/new projects.
    c=case; r=discount or c['discount']; v0=D('368.5')*4/3
    coal_delta=(c['thermal_volume']*(c['thermal_price']-c['unit_cost']-80)
                -v0*(401-D('157.5')-80))/100
    first=D('444.03')*4/3+(coal_delta+c['noncoal_pbt_delta'])*(1-c['tax'])*c['parent_share']
    pv_cf=pv_div=D(0); rows=[]
    for i in range(horizon):
        factor=(1+c['growth'])**min(i,4)*(1+c['tail_growth'])**max(i-4,0)
        profit=first*factor
        da=D('348.12')*c['parent_share']*factor
        capex=(c['capex'][min(i,4)]+capex_change)*c['parent_share']
        if i>4: capex *= (1+c['tail_growth'])**(i-4)
        repay=c['repay'][i] if i<5 else D(0)
        cf=profit+da-capex-c['wc']*factor-repay
        div=profit*c['payout']; df=(1+r)**(D(i+1)+stub)
        pv_cf+=cf/df; pv_div+=div/df
        rows.append(dict(year=2027+i,profit=profit,fcfe=cf,dividend=div,
                         capex_parent=capex,da_parent=da,repay=repay,gap=cf-div))
    return dict(name=c['name'],profit_2027=first,eps=first/shares,dps=first*c['payout']/shares,
                pe_value=first/shares*c['multiple'],ddm=pv_div/shares,fcfe=pv_cf/shares,rows=rows)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    cases=[value(c) for c in ASSUMPTIONS['cases']]
    base=ASSUMPTIONS['cases'][1]
    metrics=dict(a_price=A,h_price=H,hkd_cny=FX,h_rmb=H*FX,ah_premium=A/(H*FX)-1,
        shares=N,a_equivalent_cap=A*N,h_equivalent_cap=H*FX*N,
        actual_combined_cap=A*D('183.11952304')+H*FX*D('35.54482'),
        eps_annualized=D('444.03')*4/3/N,annualized_pe_A=A/(D('444.03')*4/3/N),
        annualized_pe_H=H*FX/(D('444.03')*4/3/N),
        historical_dps_yield_A=D('2.01')/A,historical_dps_yield_H=D('2.01')/(H*FX),
        event_ttm_yield_A=D('2.99')/A,new_cash=NEW_CASH,new_cash_per_share=NEW_CASH/N,
        new_share_growth=N/OLD-1,unchanged_profit_dilution=1-OLD/N,
        base_profit_for_5pct_A=A*D('.05')*N/D('.75'),
        base_profit_for_6pct_A=A*D('.06')*N/D('.75'),
        price_for_5pct_base_dps=cases[1]['dps']/D('.05'),
        price_for_6pct_base_dps=cases[1]['dps']/D('.06'),
        base_profit_at_13pe=A*N/13,
        dilution_offset_profit=cases[1]['profit_2027']*(N/OLD-1),
        interest_saving_3pct=NEW_CASH*D('.9')*D('.03')*D('.75'),
        debt_proxy=D('619.81')+D('760.40')+D('237.45')+D('10.87'),
        nine_month_simple_surplus=D('927')-D('471.81'),
        coal_delta_per_10=D('500')*10/100*D('.75')*D('.8'),
        base_breakeven_thermal_price=D('410')+(A*N/13-cases[1]['profit_2027'])/(D('500')/100*D('.75')*D('.8')))
    sensitivity=[]
    for r in ['.07','.08','.09','.10','.11']:
        x=value(base,discount=D(r));sensitivity.append(dict(discount=r,fcfe=x['fcfe'],ddm=x['ddm']))
    duration=[dict(years=y,fcfe=value(base,horizon=y)['fcfe']) for y in [20,30,40]]
    capex=[dict(annual_capex_change=x,fcfe=value(base,capex_change=D(x))['fcfe']) for x in [-100,0,100]]
    # Independent reconciliation with original saved model (same old date/shares).
    old=json.loads((ROOT/'data/valuation_results.json').read_text(),parse_float=D,parse_int=D)
    reconciliation=[]
    for c,o in zip(ASSUMPTIONS['cases'],old):
        result=value(c,shares=OLD,stub=D('59')/D('365.25'))
        delta=abs(result['fcfe']-o['fcfe_value'])
        assert delta<D('.000001'), (c['name'],delta)
        reconciliation.append(dict(name=c['name'],fcfe_difference=delta))
    assert D('183.11952304')+D('35.54482')==N
    result=dict(as_of='2026-12-05',valuation_date='2026-12-04',metrics=metrics,cases=cases,
                discount_sensitivity=sensitivity,duration_sensitivity=duration,
                capex_sensitivity=capex,baseline_reconciliation=reconciliation,
                limitation='预测沿用旧研究假设；配售节息未进入基准盈利；不机械加回净募现金。')
    (OUT/'decimal_model.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str))
    summary={k:v for k,v in result.items() if k!='cases'}
    summary['cases']=[{k:v for k,v in c.items() if k!='rows'} for c in cases]
    print(json.dumps(summary,ensure_ascii=False,indent=2,default=str))

if __name__=='__main__': main()
