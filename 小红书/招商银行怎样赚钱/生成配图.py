# -*- coding: utf-8 -*-
from pathlib import Path
import json, re, math
from PIL import Image, ImageDraw, ImageFont

ROOT = Path('/Users/yangjintai/Documents/LLM wiki')
OUT = ROOT / '小红书/招商银行怎样赚钱'
OUT.mkdir(parents=True, exist_ok=True)
(OUT/'配图').mkdir(exist_ok=True)
S=2
FONT='/System/Library/Fonts/STHeiti Medium.ttc'
LIGHT='/System/Library/Fonts/STHeiti Light.ttc'
INK='#17283e'; MUTED='#607187'; BLUE='#2f6fed'; CYAN='#0ea5e9'; ORANGE='#e49a11'; GREEN='#159766'; RED='#c95048'; BG='#f5f6f2'

def font(size,bold=False): return ImageFont.truetype(FONT if bold else LIGHT, int(size*S))
def new(n,title,sub=''):
    im=Image.new('RGB',(1080*S,1440*S),BG); d=ImageDraw.Draw(im)
    d.rounded_rectangle((60*S,60*S,68*S,90*S),radius=4*S,fill=BLUE)
    text(d,86,61,'银行研究手记 / 招商银行',24,MUTED)
    text(d,922,61,f'{n:02d} / 08',23,MUTED)
    text(d,60,135,title,55,INK,True)
    if sub: text(d,60,215,sub,25,MUTED)
    d.line((60*S,1335*S,1020*S,1335*S),fill='#d4dce3',width=2)
    text(d,60,1360,'2025年报 · 集团口径 · 金额单位：亿元',23,MUTED)
    return im,d
def text(d,x,y,s,size=30,color=INK,bold=False):
    d.text((x*S,y*S),s,font=font(size,bold),fill=color,stroke_width=0)
def box(d,x,y,w,h,fill='#ffffff'):
    d.rounded_rectangle((x*S,y*S,(x+w)*S,(y+h)*S),radius=20*S,fill=fill)
def wrap(d,s,maxw,size):
    lines=[];line=''
    for c in s:
        if c=='\n': lines.append(line);line='';continue
        if d.textlength(line+c,font=font(size))>maxw*S and line:
            lines.append(line);line=c
        else: line+=c
    if line:lines.append(line)
    return lines
def para(d,x,y,s,size=30,width=900,color=INK,line=1.55,bold=False):
    for t in wrap(d,s,width,size):
        text(d,x,y,t,size,color,bold);y+=size*line
    return y
def save(im,n,name): im.save(OUT/'配图'/f'{n:02d}_{name}.png')
def pill(d,x,y,w,label,color):
    box(d,x,y,w,56,color);text(d,x+20,y+12,label,25,'#ffffff',True)

# Preserve the original chart, including its labels, node geometry and ribbons.
svg=json.load(open(OUT/'原图导出快照.json'))['data']['result']
svg=svg.replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" ',1)
svg=svg.replace('class="pnl-svg"','class="pnl-svg" style="font-family:Arial,\'Heiti SC\',sans-serif"')
(OUT/'招商银行2025利润流向_网页原图.svg').write_text(svg)
(OUT/'招商银行2025利润流向_完整画布.svg').write_text(svg.replace('viewBox="0 0 1180 680"','viewBox="0 0 1180 740"'))
html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><style>*{box-sizing:border-box}html,body{margin:0;background:#fff;font-family:Arial,"Heiti SC",sans-serif;color:#18283b}body{width:2400px;height:1920px;padding:55px 65px}.eyebrow{font-size:25px;letter-spacing:3px;color:#607087}.title{font-size:60px;margin:16px 0 7px;font-weight:700}.sub{font-size:28px;color:#607087;margin-bottom:22px}img{display:block;width:2270px;height:auto}.notes{border-top:2px solid #dde4eb;padding-top:18px;font-size:25px;line-height:1.7;color:#596779}.num{float:right;font-size:30px;color:#8292a5}</style><body><div class="eyebrow">银行研究手记 · 招商银行 · 2025年报 <span class="num">02 / 08</span></div><div class="title">钱从哪里来，又流向哪里？</div><div class="sub">保留原网页桑基图 · 单位：亿元 · 集团口径 · 建议横屏放大阅读</div><img src="招商银行2025利润流向_完整画布.svg"><div class="notes">阅读顺序：左侧收入 → 扣利息等支出后形成营业收入 → 扣运营成本、信用损失及税费 → 归母净利润。<br>注意：色带用于展示金额流向，不代表某类收入与某项支出存在专门对应关系。<br>图源：本地银行研究台 / 600036 / 利润流向；数据对照《招商银行2025年度报告》。</div></body></html>'''
(OUT/'桑基图导出.html').write_text(html)
d=json.load(open(ROOT/'银行/dashboard/stock_data/600036.json'))['pnl_sankey']
(OUT/'网页数据快照.json').write_text(json.dumps({'source_url':'http://localhost:8000/stock.html?code=600036#group-pnl','unit':'亿元','scope':'集团','years':{y:d['years'][y] for y in ['2024','2025']}},ensure_ascii=False,indent=2))

# 1. Cover: the three accounting revenue buckets.
im=Image.new('RGB',(1080*S,1440*S),'#122337');d=ImageDraw.Draw(im)
text(d,70,72,'价值投资 / 银行研究手记 001',27,'#a9c2d8')
text(d,70,175,'招商银行',90,'#ffffff',True)
text(d,70,300,'怎样赚钱？',90,'#ffffff',True)
text(d,75,440,'沿着一张桑基图，看懂收入、成本与风险',29,'#b9cbdc')
box(d,65,555,950,555,'#1c344c')
text(d,100,595,'每100元营业收入，来自哪里？',34,'#ffffff',True)
for i,(label,v,col) in enumerate([('净利息收入',63.87,BLUE),('净手续费及佣金',22.30,CYAN),('其他净收入',13.83,'#a28ae9')]):
    y=687+i*126
    text(d,100,y,label,30,'#dbe7ef')
    text(d,820,y,f'{v:.0f}元',34,'#ffffff',True)
    d.rounded_rectangle((100*S,(y+51)*S,950*S,(y+68)*S),radius=8*S,fill='#2d4862')
    d.rounded_rectangle((100*S,(y+51)*S,(100+850*v/100)*S,(y+68)*S),radius=8*S,fill=col)
text(d,75,1162,'3375亿营业收入 → 1502亿归母净利润',35,'#ffffff',True)
para(d,75,1230,'真正值得研究的，是这些钱怎样赚来，\n又靠什么留得住。',29,920,'#bbd0df')
text(d,75,1372,'2025年报 · 集团口径 · 图文共8页',23,'#91a8bc')
save(im,1,'封面_招商银行怎样赚钱')

# 3. Interest engine.
im,d=new(3,'第一台引擎：资金的生意','利息收入很大，但必须先扣掉资金成本。')
for y,label,value,col in [(310,'收到的利息','3513.51',BLUE),(520,'付出的利息','1357.58',ORANGE),(730,'留下的净利息收入','2155.93',GREEN)]:
    box(d,60,y,960,170)
    text(d,90,y+30,label,31,MUTED)
    text(d,570,y+40,value,60,col,True)
text(d,510,479,'−',44,MUTED);text(d,510,689,'＝',40,MUTED)
para(d,80,955,'钱投向哪里？\n贷款利息2335亿；投资利息915亿；\n存放央行与同业等利息263亿。',31,900)
box(d,60,1153,960,130,'#e8eefb')
para(d,87,1175,'投资利息主要包括债券等资产的利息。\n它与“投资收益”是不同的会计项目。',27,900,BLUE)
save(im,3,'净利息收入_资金的生意')

# 4. Deposit funding cost: average balances vs annual expense, matched periods.
im,d=new(4,'活期存款，为什么重要？','资金占比相近，付出的利息却相差很大。')
for y,title,active,fixed in [(320,'日均存款余额占比',49.4,50.6),(565,'全年存款利息支出占比',13.6,86.4)]:
    text(d,75,y,title,32,INK,True)
    bx,by,bw=75,y+78,930
    a=bw*active/100
    d.rounded_rectangle((bx*S,by*S,(bx+bw)*S,(by+84)*S),radius=12*S,fill=ORANGE)
    d.rectangle((bx*S,by*S,(bx+a)*S,(by+84)*S),fill=BLUE)
    text(d,bx+12,by+23,f'{active:.1f}%',28,'#ffffff',True)
    text(d,bx+a+20,by+23,f'{fixed:.1f}%',28,'#ffffff',True)
    text(d,75,by+108,'蓝色：活期     橙色：定期',25,MUTED)
box(d,60,850,960,200)
text(d,90,878,'全年存款利息支出：1078.69亿元',33,INK,True)
para(d,90,945,'其中活期约147亿，定期约932亿。',33,870)
para(d,75,1102,'理解：客户愿意留下低成本活期资金，\n有助于银行降低融资成本。\n但获取和维护客户，也要投入服务成本。',31,930)
text(d,75,1281,'余额采用日均口径，不与年末存款占比混用。',23,MUTED)
save(im,4,'存款成本_活期与定期')

# 5. Non-interest revenues with explicit gross/net differences.
im,d=new(5,'第二台引擎：服务与投资','非利息收入，也要区分持续性和波动性。')
box(d,60,300,960,375)
pill(d,88,328,260,'为客户提供服务',CYAN)
text(d,90,423,'842.65 − 90.07 = 752.58',48,CYAN,True)
text(d,90,493,'手续费收入 − 手续费支出 = 净手续费',26,MUTED)
para(d,90,550,'代销基金、保险、理财，以及结算、托管、\n资产管理等，都可能带来相应费用收入。',29,870)
box(d,60,710,960,360)
pill(d,88,738,260,'投资及其他业务','#8063ce')
text(d,90,833,'368.37 + 180.04 − 81.60',43,'#8063ce',True)
text(d,90,903,'投资收益 + 其他项目 − 公允价值损失',26,MUTED)
text(d,90,970,'= 466.81亿元其他净收入',38,'#8063ce',True)
para(d,75,1127,'服务收入依赖客户需求与收费水平；\n投资、估值和汇兑等项目受市场影响。\n不能把所有非息收入，都当成稳定服务费。',30,920)
text(d,75,1280,'其他项目含汇兑净收益、其他业务收入等。',23,MUTED)
save(im,5,'非息收入_服务与投资')

# 6. Year-on-year change, not a marginal profitability claim.
im,d=new(6,'少收利息，为什么还能多赚？','2025年对比2024年 · 净利息收入的变化')
rows=[('利息收入减少','−229.20亿',BLUE),('利息支出减少','−272.36亿',ORANGE),('净利息收入增加','+43.16亿',GREEN)]
for i,(label,val,col) in enumerate(rows):
    y=320+i*180;box(d,60,y,960,145)
    text(d,90,y+47,label,32,INK,True);text(d,620,y+40,val,43,col,True)
para(d,75,906,'白话解释：收的钱变少了，付出去的钱\n减少得更多，因此利息净额仍有增长。',33,920)
box(d,60,1050,960,220,'#e9effb')
text(d,90,1080,'但单位资产的赚钱效率仍在下降',33,BLUE,True)
text(d,90,1148,'净息差：1.98% → 1.87%',40,BLUE,True)
text(d,90,1215,'规模增长也在支撑总量；总额与效率要分开看。',24,MUTED)
save(im,6,'收入下降与净额增长')

# 7. Full accounting bridge to profit.
im,d=new(7,'营业收入，还不是股东利润','还要扣运营费用、预期信用损失及税费等。')
rows=[('营业收入',3375.32,BLUE),('减：业务及管理费',1079.52,ORANGE),('减：信用减值损失',395.86,RED),('减：其他成本及净支出',110.01,'#788597'),('税前利润',1789.93,GREEN),('减：所得税费用',278.67,'#788597'),('减：少数股东损益',9.45,'#788597'),('归母净利润',1501.81,GREEN)]
for i,(label,val,col) in enumerate(rows):
    y=300+i*101
    if i in [0,4,7]: box(d,60,y,960,88,'#e6eee8' if i in [4,7] else '#e7edfa')
    text(d,85,y+23,label,31,INK,i in [0,4,7])
    text(d,780,y+21,f'{val:,.2f}',33,col,True)
para(d,75,1151,'信用减值：对贷款等资产的预期信用损失计提。\n既不是已经发生的全部坏账，也不等于当期\n同额现金流出。',27,920)
text(d,75,1288,'其他成本含税金及附加、其他减值及营业外净支出等。',21,MUTED)
save(im,7,'收入到归母利润的桥梁')

# 8. Research synthesis.
im,d=new(8,'看懂赚钱方式，继续问三件事','理解商业模式，只是投资研究的起点。')
cards=[(310,'01 资金成本','服务能否留住低成本存款？','跟踪活期存款日均占比、存款成本率。',BLUE),(590,'02 盈利质量','收入增长，靠什么驱动？','分开看净息差、规模、手续费与投资波动。',CYAN),(870,'03 风险与资本','收入能否转成可持续回报？','跟踪新生不良、拨备、资本与分红约束。',GREEN)]
for y,tag,q,desc,col in cards:
    box(d,60,y,960,240)
    text(d,90,y+30,tag,27,col,True)
    text(d,90,y+90,q,36,INK,True)
    para(d,90,y+160,desc,26,870,MUTED)
para(d,75,1185,'研究判断：招行的客户关系，能否同时支撑\n低成本资金与服务收入，是值得持续验证的线索。',28,920)
save(im,8,'研究框架_接下来跟踪什么')

# A contact sheet for visual QA (the Sankey is added after browser export).
def contact_sheet():
    files=sorted((OUT/'配图').glob('*.png'))
    sheet=Image.new('RGB',(1200,math.ceil(len(files)/4)*450),'#dce1e5')
    for i,p in enumerate(files):
        im=Image.open(p);im.thumbnail((288,410))
        x=(i%4)*300+(300-im.width)//2;y=(i//4)*450+15
        sheet.paste(im,(x,y))
        ImageDraw.Draw(sheet).text((i%4*300+12,y+415),p.name[:23],font=ImageFont.truetype(FONT,14),fill=INK)
    sheet.save(OUT/'全套配图预览.jpg')
contact_sheet()
print(OUT)
