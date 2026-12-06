"""为中国神华生成完整财务单页：原报告配对数、指标、原始三表及证据。"""
from pathlib import Path
import re,json,csv,datetime,calendar,shutil
ROOT=Path(__file__).resolve().parents[1];RAW=ROOT/'02_原始资料';OUT=ROOT/'dashboard';OUT.mkdir(exist_ok=True)
manifest=json.loads((RAW/'报告清单.json').read_text());hist=json.loads((ROOT/'data/historical_financials.json').read_text())
metrics=[]
def spec(key,label,group,unit='亿元',formula='',aliases=None,stmt=None,positive=False):
 metrics.append(dict(key=key,label=label,group=group,unit=unit,formula=formula or '原报告披露；保留报告期、单位、比较数版本',aliases=aliases or [label],statement=stmt,positive=positive))
for key,label,aliases in [
 ('revenue','营业收入',['营业收入']),('cost','营业成本',['营业成本']),('tax_add','税金及附加',['税金及附加','营业税金及附加']),('sales','销售费用',None),('management','管理费用',None),('rd','研发费用',None),('finance','财务费用',None),('interest_expense','利息费用',['利息费用']),('interest_income','利息收入',None),('investment_income','投资收益',['投资收益']),('operating_profit','营业利润',None),('total_profit','利润总额',None),('income_tax','所得税费用',None),('consolidated_profit','合并净利润',['净利润']),('profit','归母净利润',['归属于母公司股东的净利润','归属于母公司所有者的净利润','归属于本公司股东的净利润']),('minority_profit','少数股东损益',None),('eps','基本每股收益',['基本每股收益'])]:spec(key,label,'利润表','元/股' if key=='eps' else '亿元',aliases=aliases,stmt='income')
for key,label,aliases in [
 ('assets','总资产',['资产总计']),('current_assets','流动资产',['流动资产合计']),('noncurrent_assets','非流动资产',['非流动资产合计']),('cash','货币资金',None),('receivables','应收账款',None),('notes_receivable','应收票据',None),('other_receivables','其他应收款',None),('prepayments','预付款项',None),('inventory','存货',None),('fixed_assets','固定资产',None),('construction','在建工程',None),('intangibles','无形资产',None),('long_investment','长期股权投资',None),('liabilities','总负债',['负债合计']),('current_liabilities','流动负债',['流动负债合计']),('noncurrent_liabilities','非流动负债',['非流动负债合计']),('short_debt','短期借款',None),('long_debt','长期借款',None),('bonds','应付债券',None),('lease_liabilities','租赁负债',None),('current_maturity','一年内到期的非流动负债',None),('payables','应付账款',None),('contract_liabilities','合同负债',None),('advances','预收款项',None),('other_payables','其他应付款',None),('parent_equity','归母权益',['归属于母公司股东权益合计','归属于母公司所有者权益合计','归属于本公司股东权益合计','归属于母公司所有者权益(或股东权益)合计']),('minority_equity','少数股东权益',None),('total_equity','全部权益',['股东权益合计','所有者权益(或股东权益)合计']),('retained_profit','未分配利润',None),('share_capital','股本金额',['股本','实收资本(或股本)'])]:spec(key,label,'资产负债表',aliases=aliases,stmt='balance')
for key,label,aliases,pos in [
 ('sales_cash','销售商品及劳务收现',['销售商品、提供劳务收到的现金'],False),('cash_suppliers','购买商品及劳务付现',['购买商品、接受劳务支付的现金'],True),('cash_staff','职工付现',['支付给职工以及为职工支付的现金'],True),('cash_tax','支付税费',['支付的各项税费'],True),('cfo','经营现金流',['经营活动产生的现金流量净额'],False),('cfi','投资现金流',['投资活动产生的现金流量净额'],False),('cff','筹资现金流',['筹资活动产生的现金流量净额'],False),('capex','现金资本开支',['购建固定资产、无形资产和其他长期资产支付的现金','购建固定资产、无形资产和其他长期资产所支付的现金'],True),('cash_borrow','新增借款收现',['取得借款收到的现金'],False),('cash_repay','偿还债务付现',['偿还债务支付的现金'],True),('cash_div_interest','分红及付息现金',['分配股利、利润或偿付利息支付的现金','分配股利、利润或偿付利息所支付的现金'],True),('fx','汇率对现金影响',['汇率变动对现金及现金等价物的影响'],False),('cash_increase','现金及等价物净增加额',['现金及现金等价物净增加额','现金及现金等价物净(减少)增加额','现金及现金等价物净增加(减少)额','现金及现金等价物净减少额'],False),('cash_begin','期初现金及现金等价物',['期初现金及现金等价物余额','年初现金及现金等价物余额'],False),('cash_end','期末现金及现金等价物',['期末现金及现金等价物余额','年末现金及现金等价物余额'],False)]:spec(key,label,'现金流量表',aliases=aliases,stmt='cashflow',positive=pos)
def compact(s):return re.sub(r'\s+','',s).replace('（','(').replace('）',')').replace('−','-')
for m in metrics:
 if m['key']=='cash_staff':m['aliases'].append('支付给职工及为职工支付的现金')
 if m['key']=='cfi':m['aliases']+=['投资活动使用的现金流量净额','投资活动使用的现金净额']
 if m['key']=='cff':m['aliases']+=['筹资活动使用的现金流量净额','筹资活动使用的现金净额']
 if m['key']=='cash_increase':m['aliases'].append('现金及现金等价物净增加/(减少)额')
def number(s):
 s=s.replace(',','').replace('，','')
 if s in ['-','—','–']:return 0.0
 return -float(s[1:-1]) if s.startswith('(') else float(s)
# 先按数字后面的下一中文标签分割，处理早期资产负债表左右并排。
def statement_rows(text):
 pages=re.split(r'=== PDF页 (\d+) ===',text);selected=[];active=None;first=None
 for j in range(1,len(pages),2):
  p=int(pages[j]);t=pages[j+1];lines=t.splitlines()
  kind=next((k for k,v in [('income','合并利润表'),('balance','合并资产负债表'),('cashflow','合并现金流量表')] if any(compact(l).replace('(未经审计)','') in [v,v+'(续)',v+'-续'] for l in lines)),None)
  if kind:active=kind;first=p if first is None else first
  elif any(re.match(r'^(母公司|公司)(资产负债表|利润表|现金流量表)|^合并股东权益变动表|^合并所有者权益变动表',compact(l)) for l in lines):active=None
  if active and first is not None and p<=first+24:selected.append((p,active,t))
 if not selected:return []
 first=selected[0][0];rows=[]
 for p,kind,t in selected:
  if p>first+24:continue
  carry=''
  for line in t.splitlines():
   line=line.replace('（','(').replace('）',')').replace('*','')
   # 一行可能是左右两张表。只在完整数值列后面的中文科目之前切分。
   parts=re.split(r'(?<=[0-9)\-])\s+(?=[\u4e00-\u9fff])',line)
   for part in parts:
    part=part.strip()
    match=re.search(r'((?:\(?-?\d[\d,]*(?:\.\d+)?\)?|[—–-])(?:\s+|$)){2,}$',part)
    if match:
     prefix=part[:match.start()].strip();vals=re.findall(r'\(?-?\d[\d,]*(?:\.\d+)?\)?|[—–-]',match[0])
     if len(vals)<2:continue
     label=compact(prefix)
     if not any(matches(label,a) for m in metrics if m['statement']==kind for a in m['aliases']):label=compact(carry+prefix)
     carry=''
     rows.append(dict(statement=kind,label=label,values=[number(x) for x in vals[-2:]],page=p,raw=(prefix+' '+match[0]).strip()))
    elif part.strip() and not re.search(r'\d{2}',part) and len(compact(part))<70:
     if re.match(r'^(?:[一二三四五六七八九十\d]+[、.]|\([一二三四五六七八九十\d]+\))',compact(part)):carry=''
     carry=(carry+part.strip())[-160:] if not any(w in part for w in ['合并','后附','人民币','附注','年度报告','项目','利润表','资产负债表','现金流量表']) else ''
    else:carry=''
 return rows
def matches(label,alias):
 a=compact(alias)
 clean=re.sub(r'^(?:[一二三四五六七八九十\d]+[、.：:]|\([一二三四五六七八九十\d]+\))','',label)
 clean=re.sub(r'^(减|加|其中)[:：]','',clean)
 return clean.startswith(a) and (len(clean)==len(a) or clean[len(a)] in '五六七八九十(元人：:/')
periods=[];audit=[]
for r in manifest:
 sid=r['source_id']
 if sid.startswith('AR'):period=sid[2:]+'-12-31'
 elif sid=='N1225185746':period='2026-03-31'
 elif sid=='N1225531759':period='2026-06-30'
 elif sid=='N1225620903':period='2026-09-30'
 else:continue
 rows=statement_rows((ROOT/r['path']).with_suffix('.txt').read_text());values={};prior={};evidence={}
 for m in metrics:
  candidates=[x for x in rows if x['statement']==m['statement'] and any(matches(x['label'],a) for a in m['aliases'])]
  if not candidates:continue
  x=min(candidates,key=lambda x:len(x['label']));a,b=x['values']
  scale=1 if m['unit']=='元/股' else .01
  if m['positive']:a,b=abs(a),abs(b)
  # “净减少额”本身若用正数列示，换成有符号增加额。
  if m['key']=='cash_increase' and '净减少额' in x['label']:a,b=-abs(a),-abs(b)
  values[m['key']]=a*scale;prior[m['key']]=b*scale
  evidence[m['key']]=dict(source=sid,page=x['page'],raw=x['raw'],status='原文提取')
 # 原披露的已核验核心值作为控制，不使用后续重述API回填原范围。
 if period.endswith('12-31'):
  h=next(x for x in hist if x['year']==int(period[:4]))
  for key,hkey in [('revenue','revenue'),('profit','profit'),('assets','assets'),('parent_equity','equity'),('liabilities','liabilities'),('cfo','cfo'),('capex','capex'),('eps','eps')]:
   if key in values and abs(values[key]-h[hkey])>1e-5:audit.append(dict(period=period,key=key,parsed=values[key],control=h[hkey]))
   if key not in values:values[key]=h[hkey];evidence[key]=dict(source=sid,page=None,raw='沿用已核验历史表',status='已核验摘要')
 if sid=='N1225531759':
  values['eps']=1.339;prior['eps']=1.302;evidence['eps']=dict(source=sid,page=7,raw='主要财务指标：基本EPS 1.339，上年重述1.302，重述前1.240',status='原文摘要核验')
 adjustments=[x for x in rows if '现金及现金等价物划分为持有待售资产' in x['label']]
 adjustment=None if not adjustments else dict(value=adjustments[0]['values'][0]/100,page=adjustments[0]['page'],raw=adjustments[0]['raw'],source=sid)
 periods.append(dict(period=period,source=sid,pdf='../'+r['path'],published=r['公告时间'],basis='本报告原披露；比较数采用同报告版本',values=values,prior=prior,evidence=evidence,cash_adjustment=adjustment))
periods.sort(key=lambda x:x['period'])
# 科目匹配异常不发布，先回查。
(ROOT/'14_质量检查/dashboard_extraction_conflicts.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2))
if audit:raise ValueError('原文提取与已核验摘要冲突，见dashboard_extraction_conflicts.json')
def ratio(a,b,mul=1):return None if a is None or b is None or b<=0 else a/b*mul
derived=[
 ('gross_margin','毛利率','盈利成长','%','(营业收入−营业成本)/营业收入'),('net_margin','归母净利率','盈利成长','%','归母净利润/营业收入'),('consolidated_margin','合并净利率','盈利成长','%','含少数股东的净利润/营业收入'),('operating_margin','营业利润率','盈利成长','%','营业利润/营业收入'),('tax_rate','实际所得税率','盈利成长','%','所得税费用/利润总额'),('revenue_growth','收入同比','盈利成长','%','本期收入/同报告上年同期收入−1'),('profit_growth','归母利润同比','盈利成长','%','本期归母净利/同报告上年同期归母净利−1'),
 ('roe','归母ROE（平均口径）','回报周转','%','归母净利润/同报告期初期末平均归母权益；累计期间不年化'),('consolidated_roe','合并ROE（平均口径）','回报周转','%','合并净利润/同报告期初期末平均全部权益；不年化'),('roa','ROA（合并利润）','回报周转','%','合并净利润/平均总资产；累计期间不年化'),('turnover','总资产周转率','回报周转','次','收入/同报告平均总资产；累计期间不年化'),('equity_multiplier','权益乘数','回报周转','倍','平均总资产/平均全部权益；匹配合并杜邦'),('ar_days','应收账款周转天数','回报周转','天','报告期间实际天数×平均应收账款/收入'),('inventory_days','存货周转天数','回报周转','天','报告期间实际天数×平均存货/营业成本'),('fixed_turnover','固定资产周转率','回报周转','次','收入/平均固定资产；不年化'),('sloan','Sloan简式应计比率','现金质量','%','(合并净利−CFO)/平均总资产；不年化'),
 ('sales_ratio','销售费用率','费用投入','%','销售费用/收入'),('management_ratio','管理费用率','费用投入','%','管理费用/收入'),('rd_ratio','研发费用率','费用投入','%','费用化研发/收入；未单列不补零'),('finance_ratio','财务费用率','费用投入','%','净财务费用/收入；负数不等于无借款'),('capex_ratio','资本开支强度','费用投入','%','现金CapEx/收入'),('capex_cfo','资本开支/CFO','费用投入','%','现金CapEx/CFO'),('fixed_construction_ratio','固定资产及在建占比','费用投入','%','(固定资产+在建工程)/总资产'),
 ('simple_fcf','资本开支后现金余量','现金质量','亿元','CFO−全部现金CapEx；非严格FCFF/FCFE'),('cash_profit','净现比（合并）','现金质量','倍','CFO/合并净利润'),('cfo_revenue','CFO/收入','现金质量','%','CFO/收入'),('sales_cash_ratio','销售收现比','现金质量','%','销售商品及劳务现金/收入；受含税及跨期影响'),('fcf_profit','现金余量/合并净利','现金质量','倍','(CFO−CapEx)/合并净利润'),('fcf_margin','现金余量/收入','现金质量','%','(CFO−CapEx)/收入'),
 ('debt_ratio','资产负债率','安全结构','%','总负债/总资产'),('current_ratio','流动比率','安全结构','倍','流动资产/流动负债'),('quick_ratio','速动比率（简式）','安全结构','倍','(流动资产−存货)/流动负债，未剔除预付'),('cash_liability','货币资金/流动负债','安全结构','%','未扣受限资金，不称现金短债覆盖'),('cfo_liability','CFO/流动负债','安全结构','%','累计CFO/期末流动负债；季度不年化'),('ar_revenue','应收账款/收入','资产结构','%','期末应收账款/期间收入'),('inventory_revenue','存货/收入','资产结构','%','期末存货/期间收入'),('contract_revenue','合同负债/收入','资产结构','%','期末合同负债/期间收入'),('other_ar_assets','其他应收/总资产','资产结构','%','其他应收款/总资产')]
for args in derived:spec(*args)
def subtract(a,b):return None if a is None or b is None else a-b
for p in periods:
 v=p['values'];pr=p['prior'];ev=p['evidence'];days=(datetime.date.fromisoformat(p['period'])-datetime.date(int(p['period'][:4]),1,1)).days+1
 avg=lambda key:None if v.get(key) is None or pr.get(key) is None else (v[key]+pr[key])/2
 def setv(key,value,inputs):
  v[key]=value;ev[key]=dict(source=p['source'],page=None,status='同报告派生计算',inputs=inputs,raw=next(m['formula'] for m in metrics if m['key']==key))
 def rr(key,a,b,mul=100):setv(key,ratio(a,b,mul),[])
 rr('gross_margin',subtract(v.get('revenue'),v.get('cost')),v.get('revenue'))
 for key,a,b in [('net_margin','profit','revenue'),('consolidated_margin','consolidated_profit','revenue'),('operating_margin','operating_profit','revenue'),('tax_rate','income_tax','total_profit'),('sales_ratio','sales','revenue'),('management_ratio','management','revenue'),('rd_ratio','rd','revenue'),('finance_ratio','finance','revenue'),('capex_ratio','capex','revenue'),('capex_cfo','capex','cfo'),('cfo_revenue','cfo','revenue'),('sales_cash_ratio','sales_cash','revenue'),('debt_ratio','liabilities','assets'),('cash_liability','cash','current_liabilities'),('cfo_liability','cfo','current_liabilities'),('ar_revenue','receivables','revenue'),('inventory_revenue','inventory','revenue'),('contract_revenue','contract_liabilities','revenue'),('other_ar_assets','other_receivables','assets')]:rr(key,v.get(a),v.get(b))
 for key,base in [('revenue_growth','revenue'),('profit_growth','profit')]:setv(key,None if ratio(v.get(base),pr.get(base)) is None else (ratio(v.get(base),pr.get(base))-1)*100,[base])
 for key,num,den,mul in [('roe',v.get('profit'),avg('parent_equity'),100),('consolidated_roe',v.get('consolidated_profit'),avg('total_equity'),100),('roa',v.get('consolidated_profit'),avg('assets'),100),('turnover',v.get('revenue'),avg('assets'),1),('equity_multiplier',avg('assets'),avg('total_equity'),1),('ar_days',avg('receivables'),v.get('revenue'),days),('inventory_days',avg('inventory'),v.get('cost'),days),('fixed_turnover',v.get('revenue'),avg('fixed_assets'),1),('sloan',subtract(v.get('consolidated_profit'),v.get('cfo')),avg('assets'),100),('cash_profit',v.get('cfo'),v.get('consolidated_profit'),1),('current_ratio',v.get('current_assets'),v.get('current_liabilities'),1),('quick_ratio',subtract(v.get('current_assets'),v.get('inventory')),v.get('current_liabilities'),1)]:rr(key,num,den,mul)
 fcf=subtract(v.get('cfo'),v.get('capex'));setv('simple_fcf',fcf,['cfo','capex']);rr('fcf_profit',fcf,v.get('consolidated_profit'),1);rr('fcf_margin',fcf,v.get('revenue'))
 fixed=None if v.get('fixed_assets') is None or v.get('construction') is None else v['fixed_assets']+v['construction'];rr('fixed_construction_ratio',fixed,v.get('assets'))
 p['checks']={}
 for name,delta in [('资产负债',None if any(v.get(x) is None for x in ['assets','liabilities','total_equity']) else v['assets']-v['liabilities']-v['total_equity']),('权益拆分',None if any(v.get(x) is None for x in ['parent_equity','minority_equity','total_equity']) else v['total_equity']-v['parent_equity']-v['minority_equity']),('净利拆分',None if any(v.get(x) is None for x in ['profit','minority_profit','consolidated_profit']) else v['consolidated_profit']-v['profit']-v['minority_profit'])]:
  p['checks'][name]=delta
  if delta is not None and abs(delta)>.025:raise ValueError(f"{p['period']} {name}勾稽失败：{delta}")
rawtables={}
for n in ['sina_income','sina_balance','sina_cashflow']:
 records=json.loads((RAW/'AKShare'/f'{n}.json').read_text())['records'];rawtables[n]=[r for r in records if r['报告日']>='20160101']
latest=json.loads((ROOT/'data/latest.json').read_text());divs=json.loads((ROOT/'data/dividend_events.json').read_text());ops=json.loads((ROOT/'data/historical_operations.json').read_text())
payload=dict(company='中国神华',ticker='601088.SH / 01088.HK',as_of='2026-11-03',metrics=metrics,periods=periods,raw=rawtables,latest=latest,dividends=divs,operations=ops,pending=['严格ROIC：缺净经营资产、超额现金及完整有息债核验','三年CAGR与累计净现比：合并范围变化，未将不同版本直接拼接','法定加权ROE与扣非归母：未批量提取的年度留待原文核验','维持性资本开支与可分红FCFE：不能以全部CapEx余量替代','每年末PE/PB与股息率：缺同日价格、真实股数及实施口径，不倒填当前价格'])
(OUT/'financial-data.js').write_text('window.SHENHUA_FINANCIALS='+json.dumps(payload,ensure_ascii=False,allow_nan=False)+';\n')
(ROOT/'data/financial_dashboard.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False))
with (OUT/'财务数据.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['报告期','指标','数值','单位','来源','页码','口径'])
 for p in periods:
  for m in metrics:w.writerow([p['period'],m['label'],p['values'].get(m['key']),m['unit'],p['source'],p['evidence'].get(m['key'],{}).get('page'),m['formula']])
counts={p['period']:sum(p['values'].get(m['key']) is not None for m in metrics) for p in periods};(ROOT/'14_质量检查/dashboard_data_checks.json').write_text(json.dumps({'metrics':len(metrics),'coverage':counts,'checks':{p['period']:p['checks'] for p in periods}},ensure_ascii=False,indent=2))
def display(v,m):return '—' if v is None else f'{v:,.{3 if m["key"]=="eps" else 2}f}'+('%' if m['unit']=='%' else '')
body='''# 财务数据看板

[打开交互财务看板](../dashboard/index.html) · [下载全部财务数据 CSV](../dashboard/财务数据.csv)

本页集中展示三张报表、盈利成长、回报周转、费用投入、现金质量、安全结构及资产结构，共100项指标。交互看板支持2016—2025年报和2026一季报/中报/三季报切换、搜索、趋势、逐项PDF证据及CSV导出。

金额为亿元；EPS为元/股；比率和天数见单位列。每份报告采用本报告自身的比较数；季度损益、现金流与收益率为累计值，不年化。归母ROE为平均期初期末权益计算值，与法定加权ROE不同。缺失保留“—”，不补零。

## 报告版本

2016—2025采用各年原披露范围。2026三份报告采用其原披露并购范围及对应重述比较数。2025原年报总资产6,277.61亿元，与2026Q3回溯重述的2025年末9,038.30亿元分别保留，不能拼接计算。详见 [[并购与财务重述桥接]]、[[数据冲突与修正]]。

## 全部基本财务指标

以下并列展示2025年报与2026累计；十年各期完整值、同报告比较数和逐行来源请打开上方交互看板或CSV。
'''
chosen=[next(p for p in periods if p['period']==date) for date in ['2025-12-31','2026-03-31','2026-06-30','2026-09-30']]
for groupname in dict.fromkeys(m['group'] for m in metrics):
 body+='\n### '+groupname+'\n\n| 指标 | 单位 | 2025年报 | 2026Q1累计 | 2026H1累计 | 2026Q3累计 | 计算或口径 |\n| --- | --- | --- | --- | --- | --- | --- |\n'
 for m in metrics:
  if m['group']==groupname:body+='| '+' | '.join([m['label'],m['unit'],*[display(p['values'].get(m['key']),m) for p in chosen],m['formula']])+' |\n'
body+='''
## 股东回报与经营补充

- 2026-11-02 A股收盘51.84元，H股42.70港元；当前股本21,689,434,304股。
- 2025盈利年度DPS为2.01元；截至2026-11-02的TTM实施股息2.99元，包含两次中期分配，不当作未来年度金额。
- 完整分红事件和煤炭、电力、铁路十年指标也集中在同一交互页面。见 [[分红可持续性]]、[[煤炭电力运输关键指标]]。

## 计算边界与待补项

平均资产和权益从同份报告期初期末计算，杜邦使用合并净利率、总资产周转率和全部权益乘数，归母ROE另列。现金余量=CFO−全部现金CapEx，不等同严格FCFF、FCFE或可分红金额。

早年未单列研发、租赁等项目以及本报告没有的科目保留缺失。2018和2020现金等价物另有划分为持有待售资产的调节项，现金桥单独保留，不强行填入其他现金流。三年CAGR、严格ROIC、维持性CapEx、年度末估值和部分法定指标尚未批量核验，未拼接不同比较版本补数。AKShare原始全字段在交互页面独立折叠展示，明确与原报告提取数区分。

## 证据入口

'''+ ' · '.join(f"[[来源_{p['source']}|{p['source']}]]" for p in periods)+' · [[来源_AK-A|A股行情]] · [[来源_AK-H|H股行情]] · [[来源_AK-DIV|分红事件]] · [[来源_IF-FX-HKD|汇率]]\n\n---\n[[导航首页]] · [[页面索引]] · [[历史财务数据]]\n'
(ROOT/'data/financial_dashboard_page.txt').write_text(body.split('\n',1)[1].strip())
(ROOT/'05_财务/财务数据看板.md').write_text('---\ntype: financial-dashboard\ncompany: 中国神华\nas_of: 2026-11-03\nstatus: 原报告财务集中页\n---\n\n'+body)
for rel in ['Home.md','00_导航与规则/导航首页.md','00_导航与规则/页面索引.md']:
 p=ROOT/rel;t=p.read_text()
 if '[[财务数据看板]]' not in t:
  if rel.endswith('页面索引.md'):t=t.replace('## 05_财务\n','## 05_财务\n\n[[财务数据看板]] · [交互页面](../dashboard/index.html)\n')
  else:
   heading=re.search(r'^# .+$',t,re.M)
   if heading:t=t[:heading.end()]+'\n\n**财务集中入口：[[财务数据看板]]**'+t[heading.end():]
  p.write_text(t)
log=ROOT/'00_导航与规则/操作日志.md';t=log.read_text()
if '新增100项财务集中看板' not in t:log.write_text(t+'\n\n## 2026-11-03 财务数据集中页\n\n新增100项财务集中看板，参考茅台指标范围，全部使用中国神华原报告与渠道数据；补充逐报告原文提取、同版本平均数、三表勾稽、交互页面及CSV。\n\n[[财务数据看板]]\n')
print(json.dumps({'metrics':len(metrics),'coverage':counts},ensure_ascii=False))
