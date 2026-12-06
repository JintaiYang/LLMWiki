"""宁德时代初始研究取数：原始渠道数据与法定PDF，保留错误和日期。"""
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import concurrent.futures,json,datetime,hashlib,requests,akshare as ak,re
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'02_原始资料/渠道数据'
DOC=ROOT/'02_原始资料/定期报告与公告'
original=requests.sessions.Session.request
def timed(self,*args,**kwargs):
    kwargs.setdefault('timeout',25)
    return original(self,*args,**kwargs)
requests.sessions.Session.request=timed

TASKS={
 'annual_index':lambda:ak.stock_zh_a_disclosure_report_cninfo(symbol='300750',start_date='20210101',end_date='20261206',keyword='年度报告'),
 'latest_index':lambda:ak.stock_zh_a_disclosure_report_cninfo(symbol='300750',start_date='20260801',end_date='20261206'),
 'a_history':lambda:ak.stock_zh_a_hist(symbol='300750',start_date='20261201',end_date='20261204',adjust=''),
 'sina_income':lambda:ak.stock_financial_report_sina(stock='sz300750',symbol='利润表'),
 'sina_balance':lambda:ak.stock_financial_report_sina(stock='sz300750',symbol='资产负债表'),
 'sina_cashflow':lambda:ak.stock_financial_report_sina(stock='sz300750',symbol='现金流量表'),
 'dividends':lambda:ak.stock_history_dividend_detail(symbol='300750',indicator='分红'),
}
def fetch(name):
    meta=dict(retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),task=name,akshare_version=ak.__version__)
    try:
        df=TASKS[name]();rows=json.loads(df.to_json(orient='records',force_ascii=False,date_format='iso'))
        meta['records']=rows;df.to_csv(RAW/(name+'.csv'),index=False)
    except Exception as e:meta['error']=str(e)
    (RAW/(name+'.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2))
    print(name,len(meta.get('records',[])),meta.get('error',''),flush=True)
    return meta

def download(item):
    title=re.sub('<[^>]+>','',item['公告标题']);dt=item['公告时间'][:10];aid=parse_qs(urlparse(item['公告链接']).query)['announcementId'][0]
    stem='N'+aid;url=f'https://static.cninfo.com.cn/finalpage/{dt}/{aid}.PDF'
    row=dict(id=stem,title=title,date=dt,url=url)
    try:
        resp=requests.get(url);resp.raise_for_status();assert resp.content.startswith(b'%PDF')
        p=DOC/(stem+'.pdf');p.write_bytes(resp.content)
        reader=PdfReader(str(p));text='\n'.join(f'\n=== PDF页 {i+1} ===\n'+(page.extract_text() or '') for i,page in enumerate(reader.pages))
        (DOC/(stem+'.txt')).write_text(text)
        row.update(pdf=str(p.relative_to(ROOT)),txt=str((DOC/(stem+'.txt')).relative_to(ROOT)),pages=len(reader.pages),sha256=hashlib.sha256(resp.content).hexdigest())
        print('PDF',dt,title,stem,len(reader.pages),flush=True)
    except Exception as e:row['error']=str(e);print('PDF ERROR',title,str(e),flush=True)
    return row

if __name__=='__main__':
    RAW.mkdir(exist_ok=True,parents=True);DOC.mkdir(exist_ok=True,parents=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results=list(ex.map(fetch,TASKS))
    candidates=[]
    for result in results:
        if result['task'] not in ['annual_index','latest_index']:continue
        for row in result.get('records',[]):
            t=re.sub('<[^>]+>','',row['公告标题'])
            annual=any(f'{year}年年度报告' in t or f'{year}年度报告' in t for year in range(2021,2026))
            interim=('2026年半年度报告' in t or '2026年第三季度报告' in t or '2026年三季度报告' in t)
            if (annual or interim) and not any(x in t for x in ['摘要','英文','取消','更正前','审计报告','提示性']):candidates.append(row)
    seen=set();candidates=[x for x in candidates if not (x['公告链接'] in seen or seen.add(x['公告链接']))]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:docs=list(ex.map(download,candidates))
    (RAW/'report_manifest.json').write_text(json.dumps(docs,ensure_ascii=False,indent=2))
