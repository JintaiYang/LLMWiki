import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const read=async n=>JSON.parse(await fs.readFile(path.join(root,'data',n+'.json'),'utf8'));
const {anchor,cases}=await read('valuation_assumptions'), hist=await read('historical_financials'), latest=await read('latest'), expected=await read('valuation_results');
const wb=Workbook.create();const names=['估值总览','情景测算','现金流明细','历史数据','来源与口径'];const ss=Object.fromEntries(names.map(n=>[n,wb.worksheets.add(n)]));
const val=(s,a,v)=>ss[s].getRange(a).values=[[v]], formula=(s,a,f)=>ss[s].getRange(a).formulas=[[f]];
for(const s of Object.values(ss)){s.showGridLines=false;s.getRange('A1:Q140').format.font={name:'Arial',size:11,color:'#172A3A'};s.getRange('A1:B140').format.columnWidthPx=14;s.getRange('C1:C140').format.columnWidthPx=220;s.getRange('D1:Q140').format.columnWidthPx=115;s.getRange('A1:Q140').format.rowHeight=23;s.getRange('D1:Q140').format.numberFormat='#,##0.00;(#,##0.00);"-"';}
function title(n,t){val(n,'C2',t);ss[n].getRange('C2').format.font={size:16,bold:true};}
function head(n,r,labels){ss[n].getRangeByIndexes(r-1,2,1,labels.length).values=[labels];ss[n].getRangeByIndexes(r-1,2,1,labels.length).format={fill:'#23364D',font:{color:'#FFFFFF',bold:true},horizontalAlignment:'center'};}
title('估值总览','中国神华：长期价值与分红');val('估值总览','C4','估值日 2026-11-02；财务截至2026Q3；人民币元/股');
head('估值总览',6,['方法','悲观','基准','乐观']);
['正常化盈利PE','有限期分红折现','简化股东现金流折现','2027假设每股股息','相对A股价格的FCFE空间'].forEach((x,i)=>val('估值总览',`C${7+i}`,x));
for(const col of ['D','E','F']){
 for(const [r,target] of [[7,25],[8,24],[9,23],[10,26]])formula('估值总览',`${col}${r}`,`='情景测算'!${col}${target}`);
 formula('估值总览',`${col}11`,`=${col}9/'来源与口径'!$D$6-1`);
}
ss['估值总览'].getRange('D11:F11').format.numberFormat='0.0%';
const marketLabels=['A股收盘价','H股收盘价（HKD）','汇率（CNY/HKD）','A股较H股折算价格溢价','过去十二个月已实施股息','TTM股息率（含两次中期）','2025盈利年度股息','2025盈利年度股息/现价'];marketLabels.forEach((x,i)=>val('估值总览',`C${15+i}`,x));
for(const [r,f] of [[15,"='来源与口径'!D6"],[16,"='来源与口径'!D7"],[17,"='来源与口径'!D8"],[18,'=D15/(D16*D17)-1'],[19,"='来源与口径'!D10"],[20,'=D19/D15'],[21,"='来源与口径'!D9"],[22,'=D21/D15']])formula('估值总览',`D${r}`,f);
for(const r of [18,20,22])ss['估值总览'].getRange(`D${r}`).format.numberFormat='0.0%';
val('估值总览','C25','研究判断：当前A股价格高于基准情景，需更强盈利或更低回报要求支撑。');
val('估值总览','C27','三种方法独立展示；不平均为目标价。现金流与分红不相加。');
val('估值总览','C28','TTM含两次中期分红。DDM未限制资金缺口，须结合FCFE判断。');
ss['估值总览'].getRange('D17').format.numberFormat='0.0000';
title('情景测算','三情景假设与测算');val('情景测算','C4','蓝色为研究假设；绿色为跨表引用；金额亿元、煤量百万吨。');head('情景测算',6,['驱动或结果','悲观','基准','乐观']);
const labels={7:'自产动力煤销量',8:'自产动力煤不含税均价',9:'自产煤生产成本（元/吨）',10:'非煤业务税前利润变化',11:'税率（边际估计）',12:'增量利润及资本归属比例',13:'2028—2031盈利增速',14:'第6—30年增速',15:'分红率（研究假设）',16:'股权折现率',17:'正常化PE倍数',18:'年营运资金追加（归母）',20:'2027正常化归母净利润',21:'2027每股收益',23:'有限期股东现金流价值',24:'有限期分红价值',25:'正常化PE价值',26:'2027每股股息'};
for(const [r,l] of Object.entries(labels))val('情景测算',`C${r}`,l);
const inputKeys={7:'thermal_volume',8:'thermal_price',9:'unit_cost',10:'noncoal_pbt_delta',11:'tax',12:'parent_share',13:'growth',14:'tail_growth',15:'payout',16:'discount',17:'multiple',18:'wc'};
for(let ci=0;ci<3;ci++){
 const col=['D','E','F'][ci],c=cases[ci];for(const [r,k] of Object.entries(inputKeys))val('情景测算',`${col}${r}`,c[k]);
 formula('情景测算',`${col}20`,`='来源与口径'!$D$12+((${col}7*(${col}8-${col}9-'来源与口径'!$D$16)-'来源与口径'!$D$13*('来源与口径'!$D$14-'来源与口径'!$D$15-'来源与口径'!$D$16))/100+${col}10)*(1-${col}11)*${col}12`);
 formula('情景测算',`${col}21`,`=${col}20/'来源与口径'!$D$11`);
 formula('情景测算',`${col}25`,`=${col}21*${col}17`);formula('情景测算',`${col}26`,`=${col}21*${col}15`);
 for(let j=0;j<5;j++){val('情景测算',`C${30+j}`,`${2027+j}合并现金资本开支`);val('情景测算',`${col}${30+j}`,c.capex[j]);val('情景测算',`C${37+j}`,`${2027+j}归母口径净偿债`);val('情景测算',`${col}${37+j}`,c.repay[j]);}
 const start=7+ci*35,end=start+29;
 formula('情景测算',`${col}23`,`=SUM('现金流明细'!L${start}:L${end})/'来源与口径'!$D$11`);
 formula('情景测算',`${col}24`,`=SUM('现金流明细'!M${start}:M${end})/'来源与口径'!$D$11`);
 for(let j=0;j<30;j++){
  const r=start+j,n=j+1,prior=r-1;val('现金流明细',`C${r}`,c.name);val('现金流明细',`D${r}`,2027+j);
  formula('现金流明细',`E${r}`,j===0?`='情景测算'!${col}20`:`=E${prior}*(1+'情景测算'!${col}${j<5?13:14})`);
  formula('现金流明细',`F${r}`,`='来源与口径'!$D$17*'情景测算'!${col}12*E${r}/'情景测算'!${col}20`);
  formula('现金流明细',`G${r}`,j<5?`='情景测算'!${col}${30+j}*'情景测算'!${col}12`:`=G${prior}*(1+'情景测算'!${col}14)`);
  formula('现金流明细',`H${r}`,`='情景测算'!${col}18*E${r}/'情景测算'!${col}20`);
  formula('现金流明细',`I${r}`,j<5?`='情景测算'!${col}${37+j}`:'=0');
  formula('现金流明细',`J${r}`,`=E${r}+F${r}-G${r}-H${r}-I${r}`);formula('现金流明细',`K${r}`,`=E${r}*'情景测算'!${col}15`);
  formula('现金流明细',`L${r}`,`=J${r}/(1+'情景测算'!${col}16)^(${n}+'来源与口径'!$D$18)`);
  formula('现金流明细',`M${r}`,`=K${r}/(1+'情景测算'!${col}16)^(${n}+'来源与口径'!$D$18)`);
  formula('现金流明细',`N${r}`,`=J${r}-K${r}`);
 }
}
ss['情景测算'].getRange('D7:F18').format.font.color='#0000FF';ss['情景测算'].getRange('D30:F41').format.font.color='#0000FF';
for(const r of [11,12,13,14,15,16])ss['情景测算'].getRange(`D${r}:F${r}`).format.numberFormat='0.0%';
val('情景测算','C44','30年有限期；第31年起现金流及残值为0；不额外加存量现金或重复扣净债务。');
val('情景测算','C45','D&A、资本归属、营运资金、偿债均为简化假设；分红高于FCFE时需额外资金。');
val('情景测算','J5','基准FCFE敏感性：煤价×股权折现率');formula('情景测算','J6','=E23');
ss['情景测算'].getRange('K6:N6').values=[[.08,.09,.10,.11]];ss['情景测算'].getRange('J7:J11').values=[[350],[380],[410],[440],[470]];
ss['情景测算'].dataTables.add('J6:N11',{rowInput:'E16',columnInput:'E8'});ss['情景测算'].getRange('K6:N6').format.numberFormat='0.0%';
title('现金流明细','归母口径现金流：2027—2056');head('现金流明细',6,['情景','年度','归母利润','归属D&A','归属CapEx','追加营运资金','净偿债','简化FCFE','现金股利','FCFE现值','股利现值','FCFE减股利']);ss['现金流明细'].freezePanes.freezeRows(6);ss['现金流明细'].getRange('D7:D106').format.numberFormat='0';ss['现金流明细'].getRange('N7:N106').conditionalFormats.add('cellIs',{operator:'lessThan',formula:0,format:{fill:'#FCE8E6',font:{color:'#B91C1C'}}});
title('历史数据','十年原披露财务摘要');val('历史数据','C4','亿元；各年原年报口径，合并范围不同；不可直接当作同口径增长。');head('历史数据',6,['年度','营业收入','归母利润','经营现金流','现金CapEx','CFO-CapEx','总资产','归母权益','负债','EPS','来源']);
hist.forEach((r,i)=>{const row=7+i;ss['历史数据'].getRange(`C${row}:M${row}`).values=[[r.year,r.revenue,r.profit,r.cfo,r.capex,null,r.assets,r.equity,r.liabilities,r.eps,r.source]];formula('历史数据',`H${row}`,`=F${row}-G${row}`);});ss['历史数据'].getRange('C7:C16').format.numberFormat='0';ss['历史数据'].freezePanes.freezeRows(6);
title('来源与口径','输入、证据与计算边界');head('来源与口径',5,['输入','数值','证据 / 定义']);
const inputs=[['A股收盘价',latest.a_price,'AK-A；2026-11-02；不复权'],['H股收盘价',latest.h_price_hkd,'AK-H；2026-11-02；港币'],['CNY/HKD',latest.hkd_cny,'IF-FX-HKD；中国外汇交易中心中间价'],['2025盈利年度DPS',2.01,'AR2025 PDF86；0.98+1.03；两次股本不同'],['过去12个月DPS',2.99,'AK-DIV；含2025与2026两次中期'],['总股本（亿股）',latest.shares/1e8,'N1225086585 PDF7；21,689,434,304股'],['2026Q3归母利润年化',anchor.profit,'N1225620903 PDF1；444.03×4/3；非预测'],['自产动力煤销量年化',anchor.thermal_volume,'N1225620903 PDF9；368.5×4/3'],['自产动力煤均价',401,'N1225620903 PDF9；非港口5500大卡报价'],['自产煤生产成本',157.5,'N1225620903 PDF10；非全链条销售成本'],['其他单位煤成本假设',80,'研究假设；运输销售等增量成本，非披露数'],['合并D&A年化',348.12,'N1225531759现金流附注；174.06×2'],['估值日至2027年初年数',anchor.stub_years,'2026-11-02至2026-12-31；59/365.25']];
inputs.forEach((r,i)=>ss['来源与口径'].getRange(`C${6+i}:F${6+i}`).values=[[r[0],r[1],null,r[2]]]);ss['来源与口径'].getRange('E1:E35').format.columnWidthPx=20;ss['来源与口径'].getRange('F1:F35').format.columnWidthPx=570;ss['来源与口径'].getRange('D6:D18').format.font.color='#0000FF';ss['来源与口径'].getRange('D8').format.numberFormat='0.0000';ss['来源与口径'].getRange('E5').values=[[null]];ss['来源与口径'].getRange('E5').format.fill='#FFFFFF';val('来源与口径','F5','证据 / 定义');ss['来源与口径'].getRange('F5').format={fill:'#23364D',font:{color:'#FFFFFF',bold:true}};
const notes=['研究假设与实际值分开；所有估值不是公司指引或一致预期。','利润已含利息。归母FCFE扣未来偿债，不再次扣存量债务；现金未证明可分配，未加回。','归属比例0.8是简化估计，不保证子公司资金能够上划；不能代替母公司现金预算。','现金资本开支与公司项目完成额口径不同；维持性CapEx未披露，未虚构拆分。','分红折现假设第6—30年延续同一分红率，2028年后不属于已承诺政策。','有限期只是研究约束，并非矿山评估寿命；2026H1 JORC可售储量225.9亿吨。','现金流明细完整保留负FCFE；分红超额缺口不以借款自动填平。','A股等价市值与A/H实际合计市值分别计算，禁止将A价乘A股数当作公司总价值。','修改情景参数或原始输入后，摘要和现金流公式联动；同步Markdown需重新运行生成脚本。'];notes.forEach((n,i)=>val('来源与口径',`C${22+i}`,n));
for(const [n,rng] of [['情景测算','D20:F26'],['现金流明细','E7:M106']])ss[n].getRange(rng).format.font.color='#008000';
wb.recalculate();
let computed=[];for(let i=0;i<3;i++){const col=['D','E','F'][i];let actual=ss['情景测算'].getRange(`${col}23:${col}25`).values.flat();let exp=[expected[i].fcfe_value,expected[i].ddm_value,expected[i].pe_value];for(let j=0;j<3;j++)if(Math.abs(actual[j]-exp[j])>1e-7)throw new Error('independent calculation mismatch '+i+' '+j+' '+actual[j]+' '+exp[j]);computed.push({case:cases[i].name,actual});}
// 验证可编辑参数会更新同一模型，并恢复原始输入。
const original=cases[1].thermal_price, before=ss['情景测算'].getRange('E23').values[0][0];val('情景测算','E8',original+10);wb.recalculate();const after=ss['情景测算'].getRange('E23').values[0][0];if(!(after>before))throw new Error('price change did not update valuation');val('情景测算','E8',original);wb.recalculate();
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:30},summary:'最终公式检查'});
const out=path.join(root,'08_估值');await fs.mkdir(out,{recursive:true});const qa=path.join(root,'14_质量检查');await fs.mkdir(qa,{recursive:true});
await fs.writeFile(path.join(qa,'workbook_checks.json'),JSON.stringify({computed,input_change:{before,after,restored:ss['情景测算'].getRange('E23').values[0][0]},errors:errors.ndjson},null,2));
ss['历史数据'].getRange('L7:L16').format.numberFormat='0.000';
for(const [n,r] of [['估值总览','C2:H28'],['情景测算','C6:F26'],['现金流明细','C6:N12'],['历史数据','C6:M16'],['来源与口径','C5:F18']]){const b=await wb.render({sheetName:n,range:r,scale:1.5,format:'png'});await fs.writeFile(path.join(qa,n+'.png'),new Uint8Array(await b.arrayBuffer()));}
await(await SpreadsheetFile.exportXlsx(wb)).save(path.join(out,'中国神华_长期价值与分红模型_20261103.xlsx'));
console.log(JSON.stringify({computed,errors:errors.ndjson,sensitivity:ss['情景测算'].getRange('J6:N11').values},null,2));
