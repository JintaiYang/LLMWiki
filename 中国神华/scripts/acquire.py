"""AKShare优先获取；原始结果保留。运行：python3 scripts/acquire.py [任务名...]。"""
from pathlib import Path
import sys,json,datetime,concurrent.futures
import requests
import akshare as ak

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'02_原始资料'/'AKShare'
RAW.mkdir(parents=True,exist_ok=True)
original=requests.sessions.Session.request
def timed(self,*a,**kw):
    kw.setdefault('timeout',25)
    return original(self,*a,**kw)
requests.sessions.Session.request=timed
TASKS={
 'sina_income':lambda:ak.stock_financial_report_sina(stock='sh601088',symbol='利润表'),
 'sina_balance':lambda:ak.stock_financial_report_sina(stock='sh601088',symbol='资产负债表'),
 'sina_cashflow':lambda:ak.stock_financial_report_sina(stock='sh601088',symbol='现金流量表'),
 'em_income':lambda:ak.stock_profit_sheet_by_yearly_em(symbol='SH601088'),
 'em_balance':lambda:ak.stock_balance_sheet_by_yearly_em(symbol='SH601088'),
 'em_cashflow':lambda:ak.stock_cash_flow_sheet_by_yearly_em(symbol='SH601088'),
 'dividends':lambda:ak.stock_history_dividend_detail(symbol='601088',indicator='分红'),
 'reports':lambda:ak.stock_zh_a_disclosure_report_cninfo(symbol='601088',start_date='20160101',end_date='20261103',keyword='年度报告'),
 'latest':lambda:ak.stock_zh_a_disclosure_report_cninfo(symbol='601088',start_date='20260101',end_date='20261103'),
 'hk_history':lambda:ak.stock_hk_hist(symbol='01088',start_date='20261026',end_date='20261102',adjust=''),
 'fx_hkd':lambda:ak.currency_boc_sina(symbol='港币',start_date='20261102',end_date='20261102'),
 'a_history':lambda:ak.stock_zh_a_hist(symbol='601088',start_date='20261026',end_date='20261102',adjust=''),
 'peer_601225_income':lambda:ak.stock_financial_report_sina(stock='sh601225',symbol='利润表'),
 'peer_601225_cashflow':lambda:ak.stock_financial_report_sina(stock='sh601225',symbol='现金流量表'),
 'peer_601898_income':lambda:ak.stock_financial_report_sina(stock='sh601898',symbol='利润表'),
 'peer_601898_cashflow':lambda:ak.stock_financial_report_sina(stock='sh601898',symbol='现金流量表'),
 'peer_600188_income':lambda:ak.stock_financial_report_sina(stock='sh600188',symbol='利润表'),
 'peer_600188_cashflow':lambda:ak.stock_financial_report_sina(stock='sh600188',symbol='现金流量表'),
}
def run(name):
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        df=TASKS[name]()
        records=json.loads(df.to_json(orient='records',force_ascii=False,date_format='iso'))
        out={'retrieved_at':now,'akshare_version':ak.__version__,'task':name,'records':records}
        (RAW/f'{name}.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
        df.to_csv(RAW/f'{name}.csv',index=False)
        return {'task':name,'rows':len(df),'columns':list(df.columns),'preview':records[:1]}
    except Exception as e:
        out={'retrieved_at':now,'task':name,'error':str(e)}
        (RAW/f'{name}.error.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
        return out
if __name__=='__main__':
    names=sys.argv[1:] or list(TASKS)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for result in ex.map(run,names):print(json.dumps(result,ensure_ascii=False),flush=True)
