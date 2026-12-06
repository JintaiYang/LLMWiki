"""指定investment-research Skill补充复算；旧模型/旧报告不覆盖。"""
from pathlib import Path
from decimal import Decimal as D
import importlib.util,json,copy,subprocess

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('base',ROOT/'scripts/model_20261206.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
RAW=ROOT/'02_原始资料/investment-research_20261206'
RAW.mkdir(exist_ok=True,parents=True)

def main():
    old=json.loads((ROOT/'08_估值/估值与财务复算-20261206.json').read_text(),parse_float=D)
    m=old['metrics'];N=base.N;A=base.A
    f=lambda kind,dt:base.get(kind,dt)
    bn=base.billion
    quarters=[]
    for label,dt,prior in [('2025Q4','20251231','20250930'),('2026Q1','20260331',None),('2026Q2','20260630','20260331'),('2026Q3','20260930','20260630')]:
        i=f('income',dt);c=f('cashflow',dt)
        pi=f('income',prior) if prior else {};pc=f('cashflow',prior) if prior else {}
        d=lambda v,p,k:bn(v[k]-(p[k] if p else D(0)))
        rev=d(i,pi,'营业收入');cost=d(i,pi,'营业成本');op=d(i,pi,'营业利润')
        quarters.append(dict(period=label,revenue=rev,gross_margin=(rev-cost)/rev,operating_profit=op,operating_margin=op/rev,profit=d(i,pi,'归属于母公司所有者的净利润'),cfo=d(c,pc,'经营活动产生的现金流量净额'),capex=d(c,pc,'购建固定资产、无形资产和其他长期资产所支付的现金')))
    i=f('income','20260930');b=f('balance','20260930')
    ttm_revenue=bn(f('income','20251231')['营业收入']+i['营业收入']-f('income','20250930')['营业收入'])
    cap=D(m['a_equivalent_cap']);debt=D(m['financial_debt_proxy']);cash=D(m['cash']);trading=bn(b['交易性金融资产']);minority=bn(b['少数股东权益'])
    metrics=dict(ttm_revenue=ttm_revenue,ps=cap/ttm_revenue,pb=cap/bn(b['归属于母公司股东权益合计']),
       ttm_pe=D(m['ttm_pe_A']),recurring_pe=cap/D(m['ttm_recurring_profit']),
       surplus_yield=D(m['ttm_simple_surplus'])/cap,
       cash_only_net_proxy=cash-debt,cash_and_trading_net_proxy=cash+trading-debt,
       ev_cash_only=cap+debt+minority-cash,ev_cash_and_trading=cap+debt+minority-cash-trading,
       ev_revenue=(cap+debt+minority-cash-trading)/ttm_revenue,
       peg_using_ytd_profit_growth=D(m['ttm_pe_A'])/D('31.60'))
    cases=copy.deepcopy(base.CASES)
    # 统一15%的终态ROIC作为可比研究假设；旧乐观20%未获项目证据锚定，降为附加敏感性。
    for c in cases:c['terminal_roic']=D('.15')
    long=[base.value(c) for c in cases]
    sensitivity=[]
    weights=[('对称演示',[D('.25'),D('.5'),D('.25')]),('偏悲观演示',[D('.5'),D('.4'),D('.1')])]
    for r in ['.06','.07','.08','.09','.10']:
        rows=[base.value(c,D(r)) for c in cases]
        means={name:sum(w*x['dividend_only_irr_A'] for w,x in zip(ws,rows)) for name,ws in weights}
        sensitivity.append(dict(discount=r,cases=[dict(name=x['name'],dcf=x['dcf'],dividend_irr=x['dividend_only_irr_A']) for x in rows],weighted_arithmetic_irr=means))
    three=[]
    for c in cases:
        profits=[c['profit_2027']*(1+c['growth_2028_2031'])**i for i in range(3)]
        future=profits[-1]/N*c['static_pe'];divs=[x*c['payout']/N for x in profits]
        equivalent=(profits[-1]/D(m['ttm_profit']))**(D(1)/3)-1
        pv=sum(divs[i]/(1+D('.08'))**(D(i+1)+base.STUB) for i in range(3))+future/(1+D('.08'))**(3+base.STUB)
        three.append(dict(name=c['name'],profit_2029=profits[-1],eps_2029=profits[-1]/N,pe=c['static_pe'],future_price_2029=future,dividends=divs,equivalent_cagr_from_ttm=equivalent,
            pv_at_8pct=pv,price_upside=future/A-1,dividend_irr=base.irr([-A]+divs[:-1]+[divs[-1]+future])))
    metrics['peg_using_base_3y_cagr']=D(m['ttm_pe_A'])/(three[1]['equivalent_cagr_from_ttm']*100)
    metrics['base_3y_start_profit_breakeven']=cases[1]['profit_2027']*A/three[1]['pv_at_8pct']
    metrics['base_10y_start_profit_breakeven']=cases[1]['profit_2027']*A/long[1]['dcf']
    result=dict(research_date='2026-12-06',market_date='2026-12-04',quarters=quarters,metrics=metrics,
         assumptions=cases,three_year=three,long_term=long,sensitivity=sensitivity,
         weights={name:ws for name,ws in weights},weight_note='仅为未校准的情景权重演示，不是经验概率；算术IRR均值不等于组合保证回报。',
         model_revision='本版终态ROIC三档统一15%，旧版乐观20%仍只作附加敏感性；显式现金转化、盈利路径不改。')
    (ROOT/'08_估值/investment-research复算-20261206.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str))
    # 运行指定工具的三情景计算，保持与独立Decimal模型相同终点。
    optimistic,neutral,pessimistic=three[2],three[1],three[0]
    cmd=['python3','/tmp/ai-berkshire-source-study/tools/financial_rigor.py','three-scenario','--price',str(A),'--eps',str(D(m['ttm_profit'])/N),'--shares',str(N),'--growth',*[str(x['equivalent_cagr_from_ttm']) for x in [optimistic,neutral,pessimistic]],'--pe','20','16','13','--years','3','--currency','CNY']
    p=subprocess.run(cmd,capture_output=True,text=True);assert p.returncode==0
    (RAW/'three-scenario-tool.txt').write_text(p.stdout+'\n注：输入增速由各情景2029终点反解等效CAGR；工具只算未来价，不是当期内在价值。\n')
    # 上游flip是常量股息近似，另存与完整逐年现金模型区别，不强行等同。
    rows10=[base.value(c,D('.10')) for c in cases]
    irrs=','.join(str(x['dividend_only_irr_A']*100) for x in rows10)
    cmd=['python3','/tmp/ai-berkshire-source-study/tools/terminal_value.py','flip','--name','宁德时代演示','--r','.08','--delta','.02','--currency','CNY','--roic','.15','--g','0,.01,.02','--p','.25,.5,.25','--irr10='+irrs,'--k','.04','--g-shift','0']
    p=subprocess.run(cmd,capture_output=True,text=True);assert p.returncode==0,(p.stdout,p.stderr)
    (RAW/'flip-tool.txt').write_text(p.stdout+'\n限制：上游flip以常量k近似；本研究主表用逐年分红，不能把两组输出冒充相同算法。权重非经验证概率。工具内置Rf未当本次市场事实。\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['long_term','assumptions']},ensure_ascii=False,indent=2,default=str))

if __name__=='__main__':main()
