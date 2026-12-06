"""从AKShare公告索引下载巨潮原文并逐页抽取文本，保留PDF页码。"""
from pathlib import Path
from urllib.parse import urlparse,parse_qs
import json,re,concurrent.futures,requests,logging
from pypdf import PdfReader
logging.getLogger('pypdf').setLevel(logging.ERROR)
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'02_原始资料'
rows=[]
for f in ['reports','latest']:
 rows+=json.loads((RAW/'AKShare'/f'{f}.json').read_text())['records']
chosen={}
for r in rows:
 title=re.sub('<.*?>','',r['公告标题'])
 annual=re.search(r'(201[6-9]|202[0-5])年?年度报告$',title)
 recent=any(w in title for w in ['2026年半年度报告','2026年第三季度报告','2026年第一季度报告','2026年9月份主要运营','权益分派实施公告','发行结果暨股本变动公告','标的资产过户完成','收购国能新疆煤制气','注册发行债务融资','2026年度“提质增效'])
 if ('摘要' in title) or not(annual or recent):continue
 aid=parse_qs(urlparse(r['公告链接']).query)['announcementId'][0]
 chosen[aid]={**r,'title':title,'id':aid,'source_id':f'AR{annual[1]}' if annual else f'N{aid}'}
def download(r):
 folder=RAW/'定期报告与公告';folder.mkdir(exist_ok=True)
 path=folder/f"{r['source_id']}-{r['title']}.pdf"
 url=f"https://static.cninfo.com.cn/finalpage/{r['公告时间']}/{r['id']}.PDF"
 try:
  if not path.exists():
   x=requests.get(url,timeout=50);x.raise_for_status()
   if not x.content.startswith(b'%PDF'):raise ValueError('not PDF')
   path.write_bytes(x.content)
  pdf=PdfReader(path)
  texts=[f'\n\n=== PDF页 {i+1} ===\n'+(p.extract_text() or '') for i,p in enumerate(pdf.pages)]
  path.with_suffix('.txt').write_text(''.join(texts))
  return {**r,'url':url,'path':str(path.relative_to(ROOT)),'pages':len(pdf.pages),'status':'已下载并抽取'}
 except Exception as e:return {**r,'url':url,'status':'失败','error':str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 result=list(ex.map(download,chosen.values()))
(RAW/'报告清单.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
for r in result:print(r['source_id'],r['title'],r['status'],r.get('pages'),r.get('error',''))
