"""核验来源文件、Obsidian双链、现金勾稽、模型一致性及XLSX原生敏感性。"""
from pathlib import Path
import json,re,collections,zipfile,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
files=list(ROOT.rglob('*.md'));byname={f.stem:f for f in files};inbound=collections.Counter();unresolved=[];count=0
for f in files:
 for m in re.finditer(r'\[\[([^\]]+)\]\]',f.read_text()):
  raw=m[1].split('|')[0].split('#')[0].strip();count+=1
  target=byname.get(raw) or byname.get(Path(raw).stem)
  if not target:unresolved.append({'file':str(f.relative_to(ROOT)),'target':raw})
  elif target!=f:inbound[target]+=1
orphans=[str(f.relative_to(ROOT)) for f in files if not inbound[f] and f.name not in ['AGENTS.md','Home.md']]
sources=json.loads((ROOT/'data/source_registry.json').read_text());missing=[];bad_pdf=[]
for s in sources:
 for p in s['files']:
  f=ROOT/p
  if not f.exists():missing.append(p)
  elif f.suffix=='.pdf' and not f.read_bytes().startswith(b'%PDF'):bad_pdf.append(p)
 # 来源节点附件是普通Markdown链接，亦验证相对路径。
for f in files:
 for m in re.finditer(r'\]\(([^\)]+)\)',f.read_text()):
  link=m[1]
  if '://' not in link and not link.startswith('#') and not (f.parent/link).resolve().exists():missing.append(str(f.relative_to(ROOT))+': '+link)
checks=json.loads((ROOT/'data/checks.json').read_text());assert abs(checks['bs_latest_difference'])<1e-6;assert abs(checks['cash_latest_difference'])<1e-6
hist=json.loads((ROOT/'data/historical_financials.json').read_text());assert [r['year'] for r in hist]==list(range(2016,2026))
assert len({r['year'] for r in hist})==10
ops=json.loads((ROOT/'data/historical_operations.json').read_text());assert all(r['coal_output_mt']>0 and r['coal_cost_yuan_t']>0 for r in ops)
results=json.loads((ROOT/'data/valuation_results.json').read_text());qa=json.loads((ROOT/'14_质量检查/workbook_checks.json').read_text())
assert '0 entries' in qa['errors'];assert qa['input_change']['after']>qa['input_change']['before'];assert abs(qa['input_change']['restored']-results[1]['fcfe_value'])<1e-7
for a,b in zip(results,qa['computed']):
 for x,y in zip([a['fcfe_value'],a['ddm_value'],a['pe_value']],b['actual']):assert abs(x-y)<1e-7
xlsx=ROOT/'08_估值/中国神华_长期价值与分红模型_20261103.xlsx'
ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'};error_cells=[];native_tables=0;formula_count=0
with zipfile.ZipFile(xlsx) as z:
 for f in z.namelist():
  if re.match(r'xl/worksheets/sheet\d+\.xml$',f):
   tree=ET.fromstring(z.read(f))
   for cell in tree.findall('.//m:c',ns):
    if cell.attrib.get('t')=='e':error_cells.append((f,cell.attrib.get('r')))
    for formula in cell.findall('m:f',ns):
     formula_count+=1
     if formula.attrib.get('t')=='dataTable':native_tables+=1
assert not error_cells
assert native_tables>=1,'原生双变量敏感性未导出'
with zipfile.ZipFile(xlsx) as z:
 tree=ET.fromstring(z.read('xl/worksheets/sheet2.xml'))
 cache={c.attrib['r']:float(c.find('m:v',ns).text) for c in tree.findall('.//m:c',ns) if c.find('m:v',ns) is not None and c.attrib.get('t') not in ['s','str','inlineStr']}
 for row,r in enumerate(json.loads((ROOT/'data/sensitivity.json').read_text()),7):
  for col,k in zip(['K','L','M','N'],[.08,.09,.10,.11]):assert abs(cache[f'{col}{row}']-r[f'k_{k:.2f}'])<1e-7
summary={'as_of':'2026-11-03','markdown_files':len(files),'source_nodes':len(sources),'wikilinks':count,'resolved_wikilinks':count-len(unresolved),'unresolved':unresolved,'orphan_pages':orphans,'missing_files':sorted(set(missing)),'invalid_pdfs':bad_pdf,'formula_errors':error_cells,'native_data_tables':native_tables,'formula_count':formula_count,'financial_reconciliations':checks,'xlsx_matches_python':True,'input_change_test':qa['input_change'],'visual_review':'工作簿五张表已渲染检查；源PDF关键表格另有图像核验','limitations':['未在Excel桌面应用执行原生重算测试','维持性CapEx、完整债务到期及子公司上划预算仍为数据缺口','独立行业供需、一致预期和完整同行量化校准尚缺']}
(ROOT/'14_质量检查/health_check.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
body=f'''---
type: health-check
company: 中国神华
as_of: 2026-11-03
---

# 健康检查

| 检查 | 结果 |
| --- | --- |
| Markdown页面 | {len(files)} |
| 来源节点 | {len(sources)} |
| 双链总数 / 解析成功 | {count} / {count-len(unresolved)} |
| 失效双链 | {len(unresolved)} |
| 孤立研究/来源页 | {len(orphans)} |
| 缺失附件或本地链接 | {len(set(missing))} |
| 2026Q3资产负债勾稽差 | {checks['bs_latest_difference']:.8f}亿元 |
| 现金流至现金等价物勾稽差 | {checks['cash_latest_difference']:.8f}亿元 |
| XLSX公式错误 | {len(error_cells)} |
| 已导出原生双变量敏感性表 | {native_tables} |
| Python与XLSX三情景 | 各方法逐项一致，误差小于1e-7元/股 |
| 参数变动 | 煤价+10，基准FCFE价值上升，恢复后回到原值 |

## 核验范围与限制

原始法定PDF22份均下载并逐页抽取，十年原年报摘要和最新财务/分部重点核验；未宣称逐页人工精读全部附件。工作簿五张表均已渲染检查。计算验证使用artifact-tool与Python独立算式，未在Excel桌面应用执行原生回归。

维持性资本开支、债务逐年到期、子公司现金上划、独立行业供需、一致预期和完整同行量化校准仍有缺口，见 [[研究待办]]。模型假设不是这些证据的替代品。

[[数据冲突与修正]] · [[操作日志]] · [[来源索引]] · [[导航首页]]
'''
(ROOT/'14_质量检查/健康检查.md').write_text(body)
print(json.dumps(summary,ensure_ascii=False,indent=2))
assert not unresolved and not orphans and not missing and not bad_pdf
