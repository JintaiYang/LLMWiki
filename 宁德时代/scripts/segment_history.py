# -*- coding: utf-8 -*-
"""地区历年及地区×业务：AKShare优先，PDF纠错补缺，金额亿元。"""
from pathlib import Path
from decimal import Decimal as D
import json,re,hashlib
NUM=r'([\d,]+(?:\.\d+)?)'
PCT=r'(-?[\d.]+)%'

def build_segments(root, financials):
    folder=root/'02_原始资料/渠道数据/地区业务_20261206'
    ak=json.loads((folder/'ak_segments.json').read_text(),parse_float=D)
    reports=json.loads((folder/'reports.json').read_text())
    values={};cross=[];conflicts=[];checks=[];report_evidence=[]
    def period_of(s):
        m=re.match(r'(20\d{2})年(半)?年度报告',s['title'])
        return m[1]+('0630' if m[2] else '1231') if m else None
    def amount(s,factor): return D(s.replace(',',''))*factor
    def factor_at(text,pos):
        units=list(re.finditer(r'单位[：:]\s*(?:人民币)?(千元|万元|元)',text[:pos]))
        if not units:raise ValueError('No source unit before region table')
        return {'元':D('0.00000001'),'千元':D('0.00001'),'万元':D('0.0001')}[units[-1][1]]
    def page_at(text,pos):return int(list(re.finditer(r'=== PDF页 (\d+) ===',text[:pos]))[-1][1])
    for r in ak.get('records',[]):
        dt=r['报告日期'][:10].replace('-','')
        if dt<'20180101' or not dt.endswith(('0630','1231')) or r['分类类型']!='按地区分类':continue
        region={'境内':'境内','境内地区':'境内','境外':'境外','境外地区':'境外'}.get(r['主营构成'])
        if not region:continue
        money=lambda k:D(str(r[k]))/D('100000000') if r[k] is not None else None
        rev,cost=money('主营收入'),money('主营成本')
        values.setdefault(dt,{})[region]=dict(name=region,revenue=rev,cost=cost,pair_revenue=rev,growth=None,prior_revenue=None,provider='AKShare',file=str((folder/'ak_segments.json').relative_to(root)),source=None,page=None,raw_name=r['主营构成'],cost_provider='AKShare')
    for s in reports:
        if s.get('error'):continue
        dt=period_of(s)
        if not dt:continue
        text=(root/s['txt']).read_text()
        # Full revenue composition has current revenue/share and prior revenue/share.
        composition={}
        for region in ['境内','境外']:
            pattern=region+r'\s+'+NUM+r'\s+'+PCT+r'\s+'+NUM+r'\s+'+PCT+r'\s+'+PCT
            m=re.search(pattern,text)
            if not m:continue
            factor=factor_at(text,m.start());rev=amount(m[1],factor);prior=amount(m[3],factor)
            composition[region]=dict(revenue=rev,prior_revenue=prior,growth=D(m[5]),source=s['id'],page=page_at(text,m.start()),provider='PDF')
            current=values.setdefault(dt,{}).setdefault(region,dict(name=region,cost=None,pair_revenue=None,cost_provider=None))
            if current.get('revenue') is None or abs(current['revenue']-rev)>D('.001'):
                if current.get('revenue') is not None:conflicts.append(dict(period=dt,region=region,ak_value=current['revenue'],pdf_value=rev,source=s['id'],page=page_at(text,m.start()),reason='AKShare主营构成地区数与财报全营业收入地区数不一致，采用法定PDF全口径收入；成本仅在同口径时使用。'))
                current.update(composition[region])
            else:current.update(prior_revenue=prior,growth=D(m[5]),source=s['id'],page=page_at(text,m.start()))
        # The regional revenue/cost table also supplies reported YoY. Paired amounts
        # are never combined with a different revenue scope (2018 overseas).
        for region in ['境内','境外']:
            pattern=region+r'\s+'+NUM+r'\s+'+NUM+r'\s+'+PCT+r'\s+'+PCT
            m=re.search(pattern,text)
            if not m:continue
            factor=factor_at(text,m.start());rev,cost=amount(m[1],factor),amount(m[2],factor)
            current=values.setdefault(dt,{}).setdefault(region,dict(name=region,revenue=rev,growth=None,prior_revenue=None,provider='PDF',source=s['id'],page=page_at(text,m.start())))
            if current.get('pair_revenue') is None or abs(current.get('pair_revenue',rev)-rev)>D('.001') or current.get('cost') is None:
                current.update(pair_revenue=rev,cost=cost,cost_provider='PDF')
            current['cost_source']=s['id'];current['cost_page']=page_at(text,m.start())
            current.setdefault('source',s['id']);current.setdefault('page',page_at(text,m.start()))
            if current.get('growth') is None and abs(current['revenue']-rev)<D('.001'):
                current['growth']=D(m[4]);current['growth_provider']='PDF报告同比'
                current['source']=s['id'];current['page']=page_at(text,m.start())
        # A full-company overseas amount can also appear in narrative disclosure.
        # In 2023H1 the regional business table is only a subtotal. Use the legal
        # overseas total and reconcile domestic as total minus overseas, explicitly
        # labelled as a calculation, never as a directly reported cross-cell.
        narrative=re.search(r'公司境外收入\s*'+NUM+r'\s*(千元|万元|元)',text)
        if narrative:
            factor={'元':D('0.00000001'),'千元':D('0.00001'),'万元':D('0.0001')}[narrative[2]]
            overseas=amount(narrative[1],factor)
            current=values.get(dt,{}).get('境外')
            if current and abs(current['revenue']-overseas)>D('.001'):
                page=page_at(text,narrative.start())
                conflicts.append(dict(period=dt,region='境外',ak_value=current['revenue'],pdf_value=overseas,source=s['id'],page=page,reason='地区业务表仅电池业务小计；正文明确披露全公司境外收入，采用正文全口径值。'))
                current.update(subtotal_revenue=current['revenue'],revenue=overseas,provider='PDF',source=s['id'],page=page,growth=None,prior_revenue=None,formula='财报正文明确披露的全公司境外收入')
                domestic=values[dt].get('境内')
                if domestic:
                    total=financials[dt]['revenue'];result=total-overseas
                    conflicts.append(dict(period=dt,region='境内',ak_value=domestic['revenue'],pdf_value=result,source=s['id'],page=page,reason='用同报告合并营业收入减正文境外收入复算全公司境内收入；计算值，不是原文交叉分项。'))
                    domestic.update(subtotal_revenue=domestic['revenue'],revenue=result,provider='计算（PDF）',source=s['id'],page=page,growth=None,prior_revenue=None,formula='同报告合并营业收入 − 正文明确披露的全公司境外收入')
        # Explicit cross-disclosures only; a geographic split is not inferred from margins.
        rows=[]
        for region,pattern,business in [
            ('境内',r'境内\s*[-－—]{2,}\s*电池业务','电池业务（未拆动力/储能）'),
            ('境内',r'(?<![-－—])[-－—]{2,}\s*(?:电池材料\s*及回收业务|材料业务)','材料业务（原披露口径）'),
            ('境外',r'境外\s*[-－—]{2,}\s*电池业务','电池业务（未拆动力/储能）')]:
            m=re.search(pattern+r'\s+'+NUM+r'\s+'+NUM+r'\s+'+PCT+r'\s+'+PCT,text)
            if not m:continue
            factor=factor_at(text,m.start());rev,cost=amount(m[1],factor),amount(m[2],factor)
            rows.append(dict(region=region,business=business,revenue=rev,cost=cost,margin=D(m[3]),growth=D(m[4]),source=s['id'],page=page_at(text,m.start()),provider='PDF',status='disclosed'))
        if rows:cross.append(dict(period=dt,source=s['id'],rows=rows,status='partial',note='只有三项明确交叉披露；电池业务未拆动力与储能，其他组合不补零。'))
        # Keep search coverage and the legal explanation for missing finer segments.
        m=re.search(r'(?:仅有一个经营|仅有一个\s*经营|一个\s*经营分部|无需披露分部数据)',text)
        report_evidence.append(dict(period=dt,source=s['id'],cross_rows=len(rows),segment_page=page_at(text,m.start()) if m else None,note='已检查地区收入表、收入附注及分部披露；未发现动力/储能×境内/境外四格完整矩阵。'))
    history=[]
    all_dates=sorted({period_of(s) for s in reports if period_of(s)}|set(values))
    for dt in all_dates:
        if dt not in financials:continue
        total=financials[dt]['revenue'];named=values.get(dt,{})
        both=all(named.get(n,{}).get('revenue') is not None for n in ['境内','境外'])
        coverage='full' if both and abs(sum(named[n]['revenue'] for n in ['境内','境外'])-total)<D('.001') else 'partial' if named else 'missing'
        unallocated=total-sum((x['revenue'] for x in named.values()),D(0))
        rows=[]
        for region in ['境内','境外']:
            r=named.get(region)
            if not r:
                rows.append(dict(name=region,revenue=None,cost=None,margin=None,gross_profit=None,growth=None,share=None,scope='missing',provider=None,source=None,page=None,scope_note='本批次未找到该地区单列值'))
                continue
            same=r.get('cost') is not None and r.get('pair_revenue') is not None and abs(r['revenue']-r['pair_revenue'])<D('.001')
            r['scope']=coverage;r['scope_note']='覆盖全公司营业收入' if coverage=='full' else '已披露地区小计，未覆盖全部营业收入'
            if not same:r['scope_note']+='；成本未与该收入同口径披露，不计算整体毛利率'
            r['margin']=(r['revenue']-r['cost'])/r['revenue']*100 if same and r['revenue']>0 else None
            r['gross_profit']=r['revenue']-r['cost'] if same else None
            r['share']=r['revenue']/total*100 if total>0 else None
            r['published_growth']=r.get('growth')
            # Partial geographic subtotals are not comparable with full-company regions.
            if coverage!='full':r['growth']=None;r['growth_method']='地区分配未覆盖全收入，整体YoY不计算；已披露业务同比见交叉表'
            elif r.get('growth') is not None:r['growth_method']='财报同表披露同比（优先使用同版本可比口径）'
            else:
                prior=values.get(str(int(dt[:4])-1)+dt[4:],{}).get(region)
                r['growth']=None;r['growth_method']='缺少同口径上年数'
                if prior and prior['revenue']>0:
                    ptotal=financials.get(str(int(dt[:4])-1)+dt[4:],{}).get('revenue')
                    pp=values.get(str(int(dt[:4])-1)+dt[4:],{})
                    if ptotal is not None and len(pp)==2 and abs(sum(x['revenue'] for x in pp.values())-ptotal)<D('.001'):
                        r['growth']=(r['revenue']/prior['revenue']-1)*100;r['growth_method']='同口径本期/上年同期-1'
            rows.append(r)
        source=next((s['id'] for s in reports if period_of(s)==dt),None)
        history.append(dict(period=dt,total_revenue=total,coverage=coverage,unallocated=unallocated,regions=rows,source=source))
        if coverage=='full':checks.append(dict(name='地区收入合计对账 / '+dt,passed=abs(sum(x['revenue'] for x in rows)-total)<D('.001'),detail='境内+境外=合并营业收入，亿元'))
        checks.append(dict(name='地区收入+未分配收入对账 / '+dt,passed=unallocated>=-D('.001'),detail=str(unallocated)+'亿元待分配；未推断所属地区'))
    for c in cross:
        for r in c['rows']:
            calculated=(r['revenue']-r['cost'])/r['revenue']*100
            checks.append(dict(name='交叉业务毛利率复算 / '+c['period']+'/'+r['region']+'/'+r['business'],passed=abs(calculated-r['margin'])<D('.02'),detail='与原文百分比舍入一致'))
    # Do not overwrite archived AKShare records with legal PDF corrections.
    payload=dict(history=history,cross=cross,conflicts=conflicts,coverage=report_evidence,source_priority='AKShare主营构成 → PDF补缺与同口径纠错 → iFinD交叉指标查询（仅返回国外合计，未采为交叉数）',raw_file=str((folder/'ak_segments.json').relative_to(root)),ifind_file=str((folder/'ifind_cross_query.json').relative_to(root)),cross_note='仅2022H1、2023H1有已核验的部分地区×业务交叉值；没有完整动力/储能×境内/境外矩阵，未知不填零、不用边际占比推算。')
    file=folder/'ak_segments.json'
    raw_source=dict(id='ak_segments',title='主营构成 / 地区与产品',provider='AKShare → 东方财富 → 公司披露',function=ak['function'],version=ak['version'],retrieved_at=ak['retrieved_at'],rows=len(ak['records']),file=str(file.relative_to(root)),sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    return payload,reports,raw_source,checks
