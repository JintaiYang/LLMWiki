# -*- coding: utf-8 -*-
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from concurrent.futures import ThreadPoolExecutor
import json,re,hashlib,requests
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'02_原始资料/渠道数据/地区业务_20261206';DOC=ROOT/'02_原始资料/定期报告与公告'
existing=json.loads((ROOT/'02_原始资料/来源登记-20261206.json').read_text());byid={x['id']:x for x in existing}
rows=json.loads((OUT/'ak_report_index.json').read_text())['records'];selected=[]
for row in rows:
 title=re.sub('<[^>]+>','',row['公告标题'])
 m=re.fullmatch(r'(20\d{2})年(半)?年度报告',title)
 if not m or not 2018<=int(m[1])<=2026:continue
 aid=parse_qs(urlparse(row['公告链接']).query)['announcementId'][0];sid='N'+aid
 if sid in byid:selected.append(byid[sid]);continue
 selected.append(dict(id=sid,title=title,date=row['公告时间'][:10],url=f'https://static.cninfo.com.cn/finalpage/{row["公告时间"][:10]}/{aid}.PDF',pdf=f'02_原始资料/定期报告与公告/{sid}.pdf',txt=f'02_原始资料/定期报告与公告/{sid}.txt'))
def get(s):
 if 'sha256' in s:return s
 try:
  p=ROOT/s['pdf'];t=ROOT/s['txt']
  if not p.exists():
   r=requests.get(s['url'],timeout=25);r.raise_for_status();assert r.content.startswith(b'%PDF');p.write_bytes(r.content)
  pdf=PdfReader(p)
  if not t.exists():t.write_text('\n'.join(f'\n=== PDF页 {i+1} ===\n'+(page.extract_text() or '') for i,page in enumerate(pdf.pages)))
  s.update(pages=len(pdf.pages),sha256=hashlib.sha256(p.read_bytes()).hexdigest());print(s['title'],len(pdf.pages),flush=True)
 except Exception as e:s['error']=str(e);print('ERROR',s['title'],str(e)[:120],flush=True)
 return s
with ThreadPoolExecutor(max_workers=3) as ex:manifest=list(ex.map(get,selected))
(OUT/'reports.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print('Reports',len(manifest),'errors',sum('error' in s for s in manifest))
