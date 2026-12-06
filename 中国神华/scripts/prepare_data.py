"""保留API快照，另建年报原披露口径与最新可比口径；不覆盖历史版本。"""
from pathlib import Path
import json,re,csv,math
ROOT=Path(__file__).resolve().parents[1];RAW=ROOT/'02_原始资料';DATA=ROOT/'data';DATA.mkdir(exist_ok=True)
def load(n):return json.loads((RAW/'AKShare'/f'{n}.json').read_text())['records']
def save(n,v):
 (DATA/f'{n}.json').write_text(json.dumps(v,ensure_ascii=False,indent=2))
 if isinstance(v,list) and v:
  with (DATA/f'{n}.csv').open('w') as f:
   w=csv.DictWriter(f,fieldnames=list(v[0]));w.writeheader();w.writerows(v)
def num(x):return None if x is None else x/1e8
I={r['报告日']:r for r in load('sina_income')};B={r['报告日']:r for r in load('sina_balance')};C={r['报告日']:r for r in load('sina_cashflow')}
# 年报原披露值：单位百万元。2021/2022/2024/2025的API后续重述已污染原版本。
overrides={
 2021:dict(revenue=335216,profit=50269,cfo=94575,capex=23863,assets=607052,equity=376875,liabilities=161376,eps=2.530),
 2022:dict(revenue=344533,profit=69626,assets=621701,equity=393854,liabilities=162456,eps=3.504),
 2024:dict(revenue=338375,profit=58671,cfo=93348,capex=37032,assets=658068,equity=426866,liabilities=154116,eps=2.953),
 2025:dict(assets=627761,equity=409107,liabilities=146310),
}
hist=[];diffs=[]
for y in range(2016,2026):
 d=f'{y}1231';i,b,c=I[d],B[d],C[d]
 r=dict(year=y,revenue=num(i['营业收入']),profit=num(i['归属于母公司所有者的净利润']),cfo=num(c['经营活动产生的现金流量净额']),capex=num(c['购建固定资产、无形资产和其他长期资产所支付的现金']),assets=num(b['资产总计']),equity=num(b['归属于母公司股东权益合计']),liabilities=num(b['负债合计']),eps=i['基本每股收益'])
 for k,v in overrides.get(y,{}).items():
  value=v if k=='eps' else v/100
  if r[k]!=value:diffs.append(dict(year=y,metric=k,api_value=r[k],adopted_value=value,reason='恢复当年年报原披露版本',source=f'AR{y}'))
  r[k]=value
 r.update(simple_fcf=r['cfo']-r['capex'],cash_profit_ratio=r['cfo']/r['profit'],source=f'AR{y}',basis='中国准则；当年年报原披露；跨年合并范围不恒定')
 hist.append(r)
save('historical_financials',hist);save('data_conflicts',diffs)
ops=[]
patterns={'coal_output_mt':r'商品煤产量\s+百万吨\s+([\d.]+)','coal_sales_mt':r'煤炭销售量\s+百万吨\s+([\d.]+)','power_sales_twh':r'总售电量\s+十亿千瓦时\s+([\d.]+)','rail_bntkm':r'自有铁路运输周转量\s+十亿吨公里\s+([\d.]+)','coal_cost_yuan_t':r'自产煤单位生产成本\s+([\d.]+)'}
for y in range(2016,2026):
 f=next((RAW/'定期报告与公告').glob(f'AR{y}*.txt'));t=f.read_text();r={'year':y}
 for k,pat in patterns.items():
  m=re.search(pat,t[:85000]);r[k]=float(m[1]) if m else None
  if m:
   pages=re.findall(r'=== PDF页 (\d+) ===',t[:m.start()]);r[k+'_page']=int(pages[-1]) if pages else None
  else:r[k+'_page']=None
 r.update(source=f'AR{y}',basis='当年年报原披露；非恒定范围')
 ops.append(r)
# 2022销量表换行，年报公司简介明确披露417.8百万吨。
if ops[6]['coal_sales_mt'] is None:ops[6]['coal_sales_mt']=417.8;ops[6]['coal_sales_mt_page']=11
save('historical_operations',ops)
latest={
 'period':'2026-09-30','source':'N1225620903','basis':'中国准则；2026并购后范围；2025可比数已重述',
 'revenue':2960.31,'revenue_prior_restated':2716.51,'profit':444.03,'profit_prior_restated':427.80,
 'recurring_profit':428.08,'cfo':927.0,'cfo_prior_restated':753.15,'capex_cash':471.81,'assets':9151.40,'equity':4445.69,
 'assets_prior_restated':9038.30,'assets_prior_original':6277.61,'equity_prior_restated':5120.16,'equity_prior_original':4091.07,
 'liabilities':3736.46,'cash':1331.74,'cash_equivalents':597.55,'cash_equivalents_begin':504.87,
 'short_debt':619.81,'current_noncurrent_liability':237.45,'long_debt':760.40,'lease_liability':10.87,
 'minority_equity':969.25,'minority_profit':101.52,'cfi':-348.69,'cff':-482.15,'fx_cash_effect':-3.48,
 'coal_output_mt':381.9,'coal_output_prior_mt':390.9,'coal_sales_mt':460.6,'own_coal_sales_mt':376.1,'own_thermal_mt':368.5,
 'own_thermal_price':401,'own_coking_mt':7.6,'coal_cost_yuan_t':157.5,'coal_cost_prior':163.9,'power_sales_twh':203.68,
 'power_price_yuan_mwh':370,'power_cost_yuan_mwh':337.5,'rail_bntkm':242.4,
 'coal_pbt':415.24,'power_pbt':78.35,'rail_pbt':111.83,'port_pbt':21.62,'shipping_pbt':5.72,'chemical_pbt':31.01,
 'power_pbt_prior':115.04,'chemical_pbt_prior':-9.18,'shares':21689434304,'a_shares':18311952304,'h_shares':3377482000,
 'share_source':'N1225086585;N1225606806','market_date':'2026-11-02','a_price':51.84,'h_price_hkd':42.70,'hkd_cny':0.856,
 'fx_source':'IF-FX-HKD','reserves_cn_100mt':357.7,'reserves_jorc_100mt':225.9,'reserves_date':'2026-06-30',
 'capex_plan':559.87,'capex_source':'N1225531759 PDF40','group_da_annualized':348.12,
}
save('latest',latest)
divs=[]
for r in load('dividends'):
 date=r['除权除息日'][:10] if r['除权除息日'] else None
 if date and date>='2017-01-01':divs.append(dict(ex_date=date,dps=r['派息']/10,kind='普通',source='AK-DIV',profit_year='需以公告确认'))
divs.append(dict(ex_date='2017-07-10',dps=2.51,kind='特别',source='AR2017',profit_year='特别分配；不纳入常态'))
divs.sort(key=lambda x:x['ex_date']);save('dividend_events',divs)
cases=[
 dict(name='悲观',thermal_volume=480,thermal_price=350,unit_cost=170,noncoal_pbt_delta=-50,tax=.25,parent_share=.80,growth=-.01,discount=.105,tail_growth=-.02,payout=.65,multiple=10,capex=[620,580,540,500,480],wc=30,repay=[80,70,60,40,20]),
 dict(name='基准',thermal_volume=500,thermal_price=410,unit_cost=165,noncoal_pbt_delta=0,tax=.25,parent_share=.80,growth=.02,discount=.09,tail_growth=-.01,payout=.75,multiple=13,capex=[560,520,480,450,430],wc=20,repay=[60,50,40,30,20]),
 dict(name='乐观',thermal_volume=520,thermal_price=470,unit_cost=160,noncoal_pbt_delta=40,tax=.25,parent_share=.80,growth=.03,discount=.08,tail_growth=0,payout=.80,multiple=15,capex=[520,480,450,430,420],wc=10,repay=[40,30,20,10,0]),
]
anchor=dict(profit=latest['profit']*4/3,thermal_volume=latest['own_thermal_mt']*4/3,thermal_price=401,unit_cost=157.5,other_coal_unit_cost=80,group_da=348.12,shares_100m=latest['shares']/1e8,horizon=30,first_year=2027,valuation_date='2026-11-02',stub_years=59/365.25)
def calc(c,discount=None):
 k=c['discount'] if discount is None else discount
 old_margin=anchor['thermal_price']-anchor['unit_cost']-anchor['other_coal_unit_cost'];new_margin=c['thermal_price']-c['unit_cost']-anchor['other_coal_unit_cost']
 delta=(c['thermal_volume']*new_margin-anchor['thermal_volume']*old_margin)/100
 np1=anchor['profit']+(delta+c['noncoal_pbt_delta'])*(1-c['tax'])*c['parent_share']
 f=[];pv_cf=pv_div=0
 for n in range(1,31):
  factor=(1+c['growth'])**min(n-1,4)*(1+c['tail_growth'])**max(n-5,0)
  profit=np1*factor;da=anchor['group_da']*c['parent_share']*factor
  capex=c['capex'][n-1]*c['parent_share'] if n<=5 else c['capex'][4]*c['parent_share']*(1+c['tail_growth'])**(n-5)
  wc=c['wc']*factor;repay=c['repay'][n-1] if n<=5 else 0
  cf=profit+da-capex-wc-repay;div=profit*c['payout'];df=(1+k)**(n+anchor['stub_years'])
  pv_cf+=cf/df;pv_div+=div/df
  f.append(dict(year=2026+n,profit=profit,da_parent=da,capex_parent=capex,wc_parent=wc,debt_repayment_parent=repay,fcfe=cf,dividend=div,pv_fcfe=cf/df,pv_dividend=div/df,cash_dividend_gap=cf-div))
 return dict(name=c['name'],profit_2027=np1,eps_2027=np1/anchor['shares_100m'],fcfe_value=pv_cf/anchor['shares_100m'],ddm_value=pv_div/anchor['shares_100m'],pe_value=np1/anchor['shares_100m']*c['multiple'],dps_2027=np1*c['payout']/anchor['shares_100m'],rows=f)
out=[calc(c) for c in cases]
save('valuation_assumptions',{'anchor':anchor,'cases':cases,'note':'所有情景为研究假设。简化FCFE，以归母利润为起点，归属比例是D&A与资本开支估计，不是法律现金可分配额；不额外加现金、不再扣存量债务；30年后现金流为零。2026余期股息未计入。'})
save('valuation_results',out)
sens=[]
for price in [350,380,410,440,470]:
 row={'thermal_price':price}
 for k in [.08,.09,.10,.11]:
  c={**cases[1],'thermal_price':price};row[f'k_{k:.2f}']=calc(c,k)['fcfe_value']
 sens.append(row)
save('sensitivity',sens)
# 有限期分红模型要求的2027持续归母利润：每1亿元利润折现的价值倒推。
base=out[1];implied_profit=base['profit_2027']*latest['a_price']/base['ddm_value']
checks={'bs_latest_difference':latest['assets']-latest['liabilities']-latest['equity']-latest['minority_equity'],
 'cash_latest_difference':latest['cash_equivalents_begin']+latest['cfo']+latest['cfi']+latest['cff']+latest['fx_cash_effect']-latest['cash_equivalents'],
 'dividend_ttm':sum(x['dps'] for x in divs if '2025-11-02'<x['ex_date']<='2026-11-02'),
 'annual_2025_dps':2.01,'implied_profit_ddm_base':implied_profit,
 'market_cap_a_equivalent':latest['a_price']*latest['shares']/1e8,
 'market_cap_combined':(latest['a_price']*latest['a_shares']+latest['h_price_hkd']*latest['hkd_cny']*latest['h_shares'])/1e8,
 'ah_premium':latest['a_price']/(latest['h_price_hkd']*latest['hkd_cny'])-1}
assert abs(checks['bs_latest_difference'])<.001 and abs(checks['cash_latest_difference'])<.001
assert len(hist)==10
save('checks',checks)
peers=[]
for code,name in [('601225','陕西煤业'),('601898','中煤能源'),('600188','兖矿能源')]:
 ip=RAW/'AKShare'/f'peer_{code}_income.json';cp=RAW/'AKShare'/f'peer_{code}_cashflow.json'
 if ip.exists() and cp.exists():
  i=next(r for r in json.loads(ip.read_text())['records'] if r['报告日']=='20251231')
  c=next(r for r in json.loads(cp.read_text())['records'] if r['报告日']=='20251231')
  peers.append(dict(code=code,name=name,revenue=num(i['营业收入']),profit=num(i['归属于母公司所有者的净利润']),cfo=num(c['经营活动产生的现金流量净额']),capex=num(c['购建固定资产、无形资产和其他长期资产所支付的现金']),source='AK-PEERS',basis='AKShare最新2025报表快照，未逐项回查竞品原文；不用于成本排名和估值输入'))
save('peers',peers)
print(json.dumps({'results':[{k:v for k,v in x.items() if k!='rows'} for x in out],'checks':checks,'missing_ops':[(x['year'],k) for x in ops for k in patterns if x[k] is None]},ensure_ascii=False,indent=2))
