"""核对财务集中页：官方摘要、同报告勾稽、杜邦、缺失及本地附件。"""
from pathlib import Path
import json,math,csv,re,urllib.request,urllib.parse
ROOT=Path(__file__).resolve().parents[1]
d=json.loads((ROOT/'data/financial_dashboard.json').read_text());l=json.loads((ROOT/'data/latest.json').read_text());p=d['periods'][-1];v=p['values']
controls={'revenue':'revenue','profit':'profit','assets':'assets','liabilities':'liabilities','parent_equity':'equity','cash':'cash','cfo':'cfo','capex':'capex_cash','cfi':'cfi','cff':'cff','cash_end':'cash_equivalents'}
for field,key in controls.items():assert abs(v[field]-l[key])<1e-6,(field,v[field],l[key])
assert len(d['metrics'])==100 and len({m['key'] for m in d['metrics']})==100
assert len(d['periods'])==13
checks=[]
for p in d['periods']:
 v=p['values'];r={'period':p['period'],'available':sum(v.get(m['key']) is not None for m in d['metrics'])}
 for name,x in p['checks'].items():
  assert x is not None and abs(x)<.025,(p['period'],name,x)
 if all(v.get(k) is not None for k in ['cash_begin','cfo','cfi','cff','fx','cash_end']):
  adjustment=p.get('cash_adjustment');x=v['cash_begin']+v['cfo']+v['cfi']+v['cff']+v['fx']+(adjustment['value'] if adjustment else 0)-v['cash_end'];assert abs(x)<.025,(p['period'],'现金桥',x);r['cash_difference']=x;r['held_for_sale_adjustment']=adjustment
 if all(v.get(k) is not None for k in ['consolidated_roe','consolidated_margin','turnover','equity_multiplier']):
  x=v['consolidated_roe']-v['consolidated_margin']*v['turnover']*v['equity_multiplier'];assert abs(x)<1e-7;r['dupont_difference']=x
 for key,e in p['evidence'].items():
  assert e.get('source')==p['source']
  if e.get('page'):assert e['page']>0
 checks.append(r)
assert next(p for p in d['periods'] if p['period']=='2016-12-31')['values'].get('rd') is None,'未披露研发不应补零'
assert next(p for p in d['periods'] if p['period']=='2025-12-31')['values']['cfi']<0
assert abs(next(p for p in d['periods'] if p['period']=='2025-12-31')['values']['revenue_growth']-(-13.205893))<.01
rows=list(csv.DictReader((ROOT/'dashboard/财务数据.csv').open()));assert len(rows)==1300
asset_responses=[]
for rel in ['dashboard/index.html','dashboard/style.css','dashboard/app.js','dashboard/financial-data.js','dashboard/财务数据.csv']+[p['pdf'].removeprefix('../') for p in d['periods']]:
 response=urllib.request.urlopen('http://127.0.0.1:8772/'+urllib.parse.quote(rel),timeout=10);assert response.status==200
 asset_responses.append({'path':rel,'status':response.status})
for rel in ['Home.md','00_导航与规则/导航首页.md','00_导航与规则/页面索引.md']:
 text=(ROOT/rel).read_text();assert '[[财务数据看板]]' in text
 if text.startswith('---'):assert '**财务集中入口' not in text.split('---',2)[1]
out={'metrics':100,'periods':13,'csv_rows':len(rows),'latest_controls':'11项与既有核验表一致','report_checks':checks,'http_assets':asset_responses,'missing_policy':'未披露不补零','ui_checks':'另由agent-browser核验年度/季度切换、指标搜索、分组、三表切换和响应式排版'}
(ROOT/'14_质量检查/financial_dashboard_acceptance.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps(out,ensure_ascii=False,indent=2))
