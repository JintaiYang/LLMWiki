# -*- coding: utf-8 -*-
from pathlib import Path
import math,json,zipfile
from PIL import Image,ImageDraw,ImageFont
ROOT=Path('/Users/yangjintai/Documents/LLM wiki')
OUT=Path(__file__).resolve().parent
(OUT/'配图').mkdir(exist_ok=True)
S=2;FONT='/System/Library/Fonts/STHeiti Medium.ttc';LIGHT='/System/Library/Fonts/STHeiti Light.ttc'
INK='#17283e';MUTED='#607187';BLUE='#2f6fed';CYAN='#0ea5e9';ORANGE='#d89013';GREEN='#159766';RED='#c95048';BG='#f5f6f2'
def font(size,bold=False):return ImageFont.truetype(FONT if bold else LIGHT,int(size*S))
def text(d,x,y,s,size=30,color=INK,bold=False):d.text((x*S,y*S),s,font=font(size,bold),fill=color)
def box(d,x,y,w,h,fill='#fff'):d.rounded_rectangle((x*S,y*S,(x+w)*S,(y+h)*S),radius=20*S,fill=fill)
def para(d,x,y,s,size=30,width=900,color=INK):
    line='';ls=[]
    for c in s:
        if c=='\n':ls.append(line);line='';continue
        if d.textlength(line+c,font=font(size))>width*S and line:ls.append(line);line=c
        else:line+=c
    if line:ls.append(line)
    for l in ls:text(d,x,y,l,size,color);y+=size*1.55
    return y
def new(n,title,sub=''):
    im=Image.new('RGB',(2160,2880),BG);d=ImageDraw.Draw(im)
    text(d,60,65,'银行研究手记 002 / 招商银行',25,MUTED);text(d,920,65,f'{n:02d}/07',24,MUTED)
    text(d,60,145,title,53,INK,True);para(d,65,225,sub,26,945,MUTED)
    d.line((60*S,1335*S,1020*S,1335*S),fill='#d4dce3',width=2)
    text(d,60,1360,'2025年报 · 集团口径 · 单位：亿元',24,MUTED)
    return im,d
def save(im,n,name):im.save(OUT/'配图'/f'{n:02d}_{name}.png')
im,d=new(1,'招商银行赚的钱','从成本，一直看到分红与留存。')
text(d,65,270,'都去哪了？',62,INK,True)
text(d,65,355,'3375亿',100,BLUE,True);text(d,600,398,'营业收入',40,MUTED)
for y,label,value,col in [(560,'维持经营 + 承担信用风险','1475亿',ORANGE),(760,'扣其他净支出与税费等后','1502亿归母利润',GREEN),(960,'其中普通股现金分红方案','508亿',BLUE)]:
    box(d,60,y,960,170);text(d,90,y+25,label,29,MUTED);text(d,90,y+75,value,55,col,True)
para(d,70,1190,'收入 ≠ 利润 ≠ 现金\n三种概念分清，才能看懂钱的去向。',32,930)
save(im,1,'封面_赚的钱去哪了')

im,d=new(2,'每100元营业收入，去哪了？','按2025年集团利润表等比例换算 · 加总约100元')
rows=[('业务及管理费',1079.52,ORANGE),('信用减值损失',395.86,RED),('其他成本及净支出',110.01,'#7a8796'),('所得税费用',278.67,'#7a8796'),('少数股东损益',9.45,'#a5aeb7'),('归母净利润',1501.81,GREEN)]
for i,(label,v,c) in enumerate(rows):
    y=335+i*133;text(d,70,y,label,31,INK,True);text(d,830,y,f'{v/3375.32*100:.2f}元',33,c,True)
    d.rounded_rectangle((70*S,(y+59)*S,1010*S,(y+78)*S),radius=8*S,fill='#e0e4e7')
    d.rounded_rectangle((70*S,(y+59)*S,(70+940*v/3375.32)*S,(y+78)*S),radius=8*S,fill=c)
para(d,70,1170,'营业收入已经扣过资金利息等支出。\n少数股东损益是利润的归属划分。\n这张图展示会计关系，不是现金流水。',28,930)
save(im,2,'每100元收入的去向')

im,d=new(3,'运营费用，主要花在哪里？','业务及管理费1079.52亿元 · 约占营业收入32%')
for y,label,val,col in [(340,'员工费用','686.89亿',ORANGE),(610,'业务费用','392.63亿',BLUE)]:
    box(d,60,y,960,230);text(d,95,y+30,label,34,MUTED);text(d,95,y+100,val,65,col,True)
para(d,80,900,'员工费用不只是工资。\n业务费用涉及折旧、摊销、租赁\n以及其他一般及行政费用。',33,920)
box(d,60,1130,960,160,'#e9effb');para(d,85,1155,'研究重点：服务、系统和风控的投入，\n有没有转化成更好的客户关系与经营效率？',29,910,BLUE)
save(im,3,'运营费用拆解')

im,d=new(4,'信用减值，不是现金搬走','395.86亿元：基于预期信用损失的会计计提。')
for y,tag,desc,col in [(340,'先评估未来可能的损失','贷款等资产，未来可能收不回来多少？',BLUE),(590,'在当期利润中确认','计提信用减值损失，会减少当期利润。',RED),(840,'继续跟踪实际风险','结合不良、逾期、核销与拨备一起观察。',GREEN)]:
    box(d,60,y,960,210);text(d,90,y+35,tag,35,col,True);para(d,90,y+110,desc,29,870)
para(d,75,1140,'不等于当年全部实际坏账；\n不代表把同额现金打进独立账户。\n计提减少，也不自动等于业务质量改善。',30,930)
save(im,4,'信用减值的含义')

im,d=new(5,'1502亿，不全属于普通股','计算普通股分红比例，要用普通股利润口径。')
for y,label,val,col in [(330,'归属于本行股东的净利润','1501.81',GREEN),(570,'减：优先股、永续债投资者利润','63.07',ORANGE),(810,'普通股股东对应的净利润','1438.74',BLUE)]:
    box(d,60,y,960,190);text(d,90,y+25,label,30,MUTED);text(d,90,y+82,val+'亿',61,col,True)
para(d,75,1090,'63.07亿中：优先股9.96亿，永续债53.11亿。\n二者在此按权益工具分配处理，\n不能再当作经营费用重复扣减。',28,930)
text(d,75,1278,'核验：年报财务附注53，第248页。',24,MUTED)
save(im,5,'归母与普通股利润')

im,d=new(6,'普通股利润：分多少，留多少？','按年报披露的2025年度分红方案分析。')
v=[('普通股现金分红',508.43,BLUE),('扣除此分红后留存',930.31,GREEN)]
for i,(label,val,col) in enumerate(v):
    y=340+i*300;box(d,60,y,960,255);text(d,90,y+30,label,34,MUTED)
    text(d,90,y+100,f'{val:.2f}亿',66,col,True);text(d,735,y+125,f'{val/1438.74*100:.2f}%',36,col,True)
para(d,75,970,'分红比例 = 508.43 ÷ 1438.74 = 35.34%\n全年每股2.016元（含税），包含中期分红。',31,930)
box(d,60,1135,960,160,'#e9effb');para(d,85,1155,'按利润所属年度配比分红方案，\n不是2025年现金支付流水；非最新实施状态。',27,910,BLUE)
save(im,6,'普通股分红与留存')

im,d=new(7,'留存收益，不是闲置现金','账上留下的权益，不对应一个独立现金账户。')
for y,title,desc,col in [(335,'支持资本','留存收益可以补充资本，支持经营与风险承担。',BLUE),(605,'看回报质量','留下的资本是否创造价值，要结合盈利能力与风险。',GREEN),(875,'看分红约束','资本要求、资产质量与增长需求，都会影响分红空间。',ORANGE)]:
    box(d,60,y,960,230);text(d,90,y+32,title,39,col,True);para(d,90,y+105,desc,31,870)
para(d,75,1165,'下一步关注：ROE、资产质量与资本充足程度。\n没有分出来，不等于消失；\n留在银行，也不自动等于创造了价值。',29,930)
save(im,7,'留存收益与资本回报')

files=sorted((OUT/'配图').glob('*.png'));sheet=Image.new('RGB',(1200,900),'#dce1e5')
for i,p in enumerate(files):
    im=Image.open(p);im.thumbnail((285,410));sheet.paste(im,((i%4)*300+7,(i//4)*450+10))
sheet.save(OUT/'全套配图预览.jpg')
title,body=(OUT/'帖子正文.txt').read_text().split('\n',1)
(OUT/'title.txt').write_text(title+'\n');(OUT/'content.txt').write_text(body.strip()+'\n')
assert abs(1079.52+395.86+110.01+278.67+9.45+1501.81-3375.32)<0.01
assert abs(1501.81-63.07-1438.74)<0.01
assert abs(1438.74-508.43-930.31)<0.01
print('title',len(title),'content',len(body.strip()),'cards',len(files))
with zipfile.ZipFile(OUT/'图文发布包.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p in files+[OUT/'帖子正文.txt']:z.write(p,p.relative_to(OUT))
