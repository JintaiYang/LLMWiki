# -*- coding: utf-8 -*-
"""增量采集主营构成及报告索引，保留独立快照和错误，不覆盖已有三表。"""
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
import json,requests,akshare as ak
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'02_原始资料/渠道数据/地区业务_20261206'
original=requests.sessions.Session.request
def timed(self,*a,**kw):kw.setdefault('timeout',18);return original(self,*a,**kw)
requests.sessions.Session.request=timed
TASKS={
 'ak_segments':lambda:ak.stock_zygc_em(symbol='SZ300750'),
 'ak_report_index':lambda:ak.stock_zh_a_disclosure_report_cninfo(symbol='300750',start_date='20180101',end_date='20261206',keyword='年度报告')
}
def run(name):
 if (OUT/(name+'.json')).exists():
  print(name,'保留现有快照；更新请另设日期目录',flush=True);return
 out=dict(provider='AKShare',function='stock_zygc_em' if name=='ak_segments' else 'stock_zh_a_disclosure_report_cninfo',retrieved_at=datetime.now(timezone.utc).isoformat(),version=ak.__version__)
 try:
  df=TASKS[name]();out['records']=json.loads(df.to_json(orient='records',date_format='iso',force_ascii=False));print(name,'rows',len(df),flush=True)
  if name=='ak_segments':print(df.head(5).to_string(index=False),flush=True)
 except Exception as e:out['error']=str(e);print(name,'ERROR',str(e)[:300],flush=True)
 (OUT/(name+'.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2))
with ThreadPoolExecutor(max_workers=2) as ex:list(ex.map(run,TASKS))
