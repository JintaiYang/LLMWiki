'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const output=path.join(root,'14_质量检查/dashboard');
const data=JSON.parse(fs.readFileSync(path.join(root,'dashboard/data.json'),'utf8'));
const near=(a,b,tol=1e-7)=>assert(Math.abs(a-b)<tol,`${a} != ${b}`);
async function main(){
 const checks=[];const record=(name)=>{checks.push({name,passed:true});console.log('PASS',name);};
 // Accounting boundary tests, including Q4, historical nulls and no stock differencing.
 const raw=Object.fromEntries(['income','balance','cashflow'].map(k=>[k,JSON.parse(fs.readFileSync(path.join(root,`02_原始资料/渠道数据/sina_${k}.json`),'utf8')).records]));
 const rawAt=(k,d,f)=>raw[k].find(r=>r['报告日']===d)?.[f];
 near(data.records.quarter['20251231'].net_profit,(rawAt('income','20251231','归属于母公司所有者的净利润')-rawAt('income','20250930','归属于母公司所有者的净利润'))/1e8);record('Q4以全年减前三季度计算');
 near(data.records.quarter['20260331'].cfo,data.records.ytd['20260331'].cfo);record('Q1单季等于Q1累计');
 for(const d of data.periods)for(const mode of ['quarter','ttm'])for(const k of ['assets','cash','inventory','provisions','cash_equivalents'])assert.equal(data.records[mode][d][k],data.records.ytd[d][k]);record('全部35期存量指标不差分不累加');
 near(data.records.ttm['20260930'].net_profit,Number(data.valuation.metrics.ttm_profit));record('TTM净利匹配既有Decimal模型');
 const browser=await chromium.launch({headless:true,executablePath:process.env.CATL_CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const ready=()=>page.waitForFunction(()=>document.querySelector('#workspace')?.getAttribute('aria-busy')==='false'&&document.querySelector('#report'));
 const getText=sel=>page.locator(sel).innerText();
 try{
 await page.goto('http://127.0.0.1:8768/');await ready();assert((await getText('[data-kpi="revenue"]')).includes('4,421.37'));record('最新财务读入与头部金额');

 const annual=data.segments.history.filter(p=>p.period.endsWith('1231'));
 assert.equal(annual.length,8);assert(annual.every(p=>p.coverage==='full'));
 for(const p of annual)near(p.regions.reduce((n,r)=>n+r.revenue,0),p.total_revenue,.001);
 const first=annual[0];near(first.regions[0].revenue,285.6739608104);assert.equal(first.regions[1].margin,null);record('8期年报境内外合计对账及2018同口径纠正');
 assert.equal(data.segments.history.find(p=>p.period==='20220630').regions[0].growth,null);record('部分地区小计不冒充完整地区增长率');const h23=data.segments.history.find(p=>p.period==='20230630');near(h23.regions[1].revenue,671.689371);near(h23.regions[0].revenue+h23.regions[1].revenue,h23.total_revenue);assert.equal(h23.regions[0].provider,'计算（PDF）');assert.equal(h23.regions[1].margin,null);record('2023H1正文境外总额与境内补集同口径复算');
 assert.equal(await page.locator('[data-geo-period]').count(),8);assert((await getText('[data-geo-period="20191231"]')).includes('91.63%'));record('年报地区收入和YoY展示');
 const domestic=await page.locator('#geo-domestic').evaluate(c=>Chart.getChart(c).data.datasets.map(d=>({axis:d.yAxisID||'y',values:d.data})));
 assert.equal(domestic[0].values.length,8);assert.equal(domestic[1].axis,'y1');record('境内外收入与YoY双轴曲线');
 await page.locator('[data-geo-basis="half"]').click();assert.equal(await page.locator('[data-geo-period]').count(),9);
 const gap=await page.locator('#geo-domestic').evaluate(c=>Chart.getChart(c).data.datasets[0].data);
 assert.equal(gap[0],null);assert.equal(gap[4],null);assert.equal(gap[5],data.segments.history.find(p=>p.period==='20230630').regions[0].revenue);record('半年报独立序列及未分配地区曲线断点');
 await page.locator('#cross-period').selectOption('20230630');assert((await getText('#cross-matrix')).includes('1,017.19'));assert((await getText('#cross-matrix')).includes('656.84'));record('2023H1真实地区×业务交叉金额');
 await page.locator('#cross-period').selectOption('20220630');assert((await getText('#cross-matrix')).includes('696.24'));assert((await getText('#cross-matrix')).includes('176.51%'));record('2022H1交叉金额和原文同比');
 await page.locator('#cross-period').selectOption('20260630');assert.equal(await page.locator('#cross-matrix .cross-missing').count(),8);record('最新未披露交叉项明确缺失不按占比分摊');
 const regionDownload=page.waitForEvent('download');await page.locator('#export-geography').click();const regionFile=await regionDownload;const regionCsv=fs.readFileSync(await regionFile.path(),'utf8');assert(regionCsv.includes('收入YoY/%'));assert.equal(regionCsv.trim().split('\r\n').length,35);record('地区CSV覆盖17期并保留缺失及口径');
 await page.locator('[data-geo-basis="annual"]').click();
 await page.locator('[data-mode="quarter"]').click();assert((await getText('[data-kpi="net_profit"]')).includes('212.46'));assert((await getText('[data-kpi="cfo"]')).includes('14.09'));record('单季切换实际金额');
 await page.locator('[data-mode="ttm"]').click();assert((await getText('[data-kpi="net_profit"]')).includes('876.97'));record('TTM切换实际金额');
 await page.locator('#report').selectOption('20251231');await page.locator('[data-mode="quarter"]').click();assert((await getText('[data-kpi="net_profit"]')).includes(data.records.quarter['20251231'].net_profit.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})));record('年报单季为Q4');
 await page.locator('[data-group="working"]').click();assert(await page.locator('[data-metric-row="dso"]').count());
 await page.locator('#metric-search').fill('不存在的指标');assert((await getText('#metric-content')).includes('没有匹配'));
 await page.locator('#metric-search').fill('预计负债');assert.equal(await page.locator('[data-metric-row]').count(),1);record('分组、搜索及空态');
 await page.locator('[data-expand="metric-provisions"]').click();assert(await page.locator('#chart-dialog').evaluate(e=>e.open));await page.locator('#close-dialog').click();assert(!await page.locator('#chart-dialog').evaluate(e=>e.open));record('图表放大及关闭');
 await page.locator('#business-period').selectOption('20260630');assert((await getText('#business-content')).includes('1,921.25'));assert((await getText('#business-content')).includes('半年度口径'));record('独立业务报告期及单位');
 assert((await getText('#operating-volume')).includes('661'));assert((await getText('#operating-volume')).includes('21.31'));assert((await getText('#operating-margin')).includes('未单列'));assert((await getText('#industry-volume')).includes('1,545.1'));record('历年产销、毛利和行业表');
 await page.locator('.pnl-year-select').selectOption('2024');assert((await getText('.pnl-chart-head')).includes('2024'));record('桑基图年度选择');
 await page.locator('[data-mode="ytd"]').click();await page.locator('#report').selectOption('20260930');
 const baseValue=Number((await page.locator('.valuation-stat strong').first().innerText()).replace(/[^\d.]/g,''));near(baseValue,Number(data.valuation.cases[1].dcf),.011);record('基准DCF与既有Decimal模型对照');
 await page.locator('#assumption-conversion').fill('45');const low=Number((await page.locator('.valuation-stat strong').first().innerText()).replace(/[^\d.]/g,''));assert(low<baseValue);record('现金转化降低时价值下降');
 await page.locator('#report').selectOption('20251231');assert.equal(await page.locator('#assumption-conversion').inputValue(),'45');await page.locator('#report').selectOption('20260930');assert.equal(await page.locator('#assumption-conversion').inputValue(),'45');record('历史财报切换保留自定义估值假设');
 await page.locator('#assumption-terminal').fill('8');assert((await getText('#valuation-output')).includes('请输入有效参数'));await page.locator('[data-scenario="基准"]').click();assert(!await page.locator('[role="alert"]').count());record('终值边界校验与情景恢复');
 const download=page.waitForEvent('download');await page.locator('#download-csv').click();const file=await download;const csv=fs.readFileSync(await file.path(),'utf8');assert(csv.includes('宁德时代'));assert(csv.includes('300750.SZ'));assert.equal(csv.trim().split('\r\n').length,36);record('CSV下载包含35报告期及72指标');
 const sourceLinks=await page.locator('a[href^="/evidence/"],a[href^="/checks/"]').evaluateAll(as=>[...new Set(as.map(a=>a.getAttribute('href').split('#')[0]))]);for(const link of sourceLinks){const response=await page.request.get('http://127.0.0.1:8768'+link);assert.equal(response.status(),200,link);}record('全部本地来源链接可读取');
 await page.locator('#report').selectOption('20180331');assert((await getText('#business-content')).includes('尚无已核验'));assert(!await page.locator('.pnl-year-select').count());record('早期无业务/完整年报时明确缺失');
 await page.goto('http://127.0.0.1:8768/?report=20260930&mode=ytd&metrics=profit&range=10');await ready();
 for(const viewport of [{width:1440,height:1000},{width:768,height:900},{width:390,height:844},{width:320,height:568}]){
  await page.setViewportSize(viewport);await page.waitForTimeout(250);const width=await page.evaluate(()=>({screen:innerWidth,content:document.documentElement.scrollWidth}));assert(width.content<=width.screen+1,JSON.stringify(width));await page.screenshot({path:path.join(output,`viewport-${viewport.width}.png`),fullPage:false});record(`${viewport.width}px布局无页面横溢`);
 }
 await page.setViewportSize({width:1440,height:1000});await page.locator('#geography').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'geography.png')});await page.locator('#cross-period').selectOption('20230630');await page.locator('#cross-content').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'geography-cross.png')});await page.locator('#business').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'business.png')});await page.locator('#valuation').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'valuation.png')});
 await page.reload();await ready();assert.equal(await page.locator('#report').inputValue(),'20260930');record('URL保留财务上下文');assert(!(await getText('#sensitivity')).includes('000000000000'));record('敏感性百分比格式无浮点尾数');
 assert.deepEqual(errors,[]);record('浏览器无JavaScript运行错误');
 // Exercise missing values and nonpositive growth bases using a visibly marked test route only.
 await page.route('**/data.json',route=>{const fixture=structuredClone(data);fixture.records.ytd['20260930'].cfo=null;fixture.records.ytd['20250930'].net_profit=-10;return route.fulfill({json:fixture});});
 await page.reload();await ready();assert((await getText('[data-kpi="cfo"]')).includes('—'));assert((await getText('[data-kpi="net_profit"]')).includes('不可比'));record('缺失不补零，负基数不冒充增长率');
 fs.writeFileSync(path.join(output,'ui_checks.json'),JSON.stringify({passed:checks.length,checks,errors},null,2));console.log(`${checks.length} checks passed`);
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
