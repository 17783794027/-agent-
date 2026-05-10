#!/usr/bin/env python3
"""
CTA回测专业报表生成器
用法: python run_report.py --symbol DCE.c2501 --start 20240901 --end 20241201
"""
import argparse, sys, json, webbrowser
from pathlib import Path
from datetime import date
sys.path.insert(0, str(Path(__file__).parent))


def run_backtest(sym, sd, ed, cash):
    import yaml
    with open(Path(__file__).parent/'config.yaml','r',encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    from tqsdk import TqApi,TqSim,TqBacktest,TqAuth,TargetPosTask
    from tqsdk.exceptions import BacktestFinished
    from tqsdk.tafunc import ma

    def atr(h,l,c,n=14):
        import pandas as _p
        p=c.shift(1); t=_p.concat([h-l,(h-p).abs(),(l-p).abs()],axis=1).max(axis=1)
        return ma(t,n)

    api = TqApi(TqSim(init_balance=cash),
                backtest=TqBacktest(start_dt=sd,end_dt=ed),
                auth=TqAuth(cfg['account']['username'],cfg['account']['password']))
    kl = api.get_kline_serial(sym,86400,200)
    pt = TargetPosTask(api,sym)
    print(f"[BT] {sym} {sd}~{ed}")
    for _ in range(600):
        try: api.wait_update()
        except: pass
        if len(kl['close'])>=40: break
    print(f"[BT] {len(kl['close'])} bars loaded")

    eq,trades,ep,pos = [],[],None,0
    while True:
        try: api.wait_update()
        except BacktestFinished: break
        if not api.is_changing(kl.iloc[-1],"datetime"): continue
        c=kl['close']
        if len(c)<40: continue
        mf=ma(c,10); ms=ma(c,30); last=c.iloc[-1]
        atrv=atr(kl['high'],kl['low'],c,14)
        atrv=atrv.iloc[-1] if atrv is not None and len(atrv)>0 else 0
        gold=mf.iloc[-1]>ms.iloc[-1] and mf.iloc[-2]<=ms.iloc[-2]
        dead=mf.iloc[-1]<ms.iloc[-1] and mf.iloc[-2]>=ms.iloc[-2]
        sig=0
        if gold and pos<=0: sig=1
        elif dead and pos>=0: sig=-1
        elif pos>0 and mf.iloc[-1]<ms.iloc[-1]: sig=-1
        elif pos<0 and mf.iloc[-1]>ms.iloc[-1]: sig=1
        if ep and pos!=0 and atrv:
            sd2=atrv*2
            if pos>0 and last<ep-sd2: sig=-1
            if pos<0 and last>ep+sd2: sig=1
        if sig!=0:
            old=pos; new=2 if sig==1 else -2 if sig==-1 else 0
            pt.set_target_volume(new)
            pnl=0
            if old!=0 and new==0:
                if old>0: pnl=round((last-ep)*old*10,2)
                else: pnl=round((ep-last)*abs(old)*10,2)
            pos=new; ep=last
            trades.append({'date':str(kl.iloc[-1].name)[:10],
                'action':'BUY' if sig==1 else 'SELL','price':round(last,1),
                'qty':abs(new-old),'pnl':pnl})
            sys.stderr.write(f"[TRADE] {'BUY' if sig==1 else 'SELL'} @ {last:.1f}\n")
        try:
            ac=api.get_account(); b=float(ac.get('balance',0))
            ts=kl.iloc[-1].name
            if hasattr(ts,'to_pydatetime'):
                ds=ts.to_pydatetime().strftime('%Y-%m-%d')
            elif hasattr(ts,'strftime'):
                ds=ts.strftime('%Y-%m-%d')
            elif len(str(ts))==10 and str(ts)[:4].isdigit():
                ds=str(ts)[:10]
            else:
                ds=str(ts)[:10]
            eq.append((ds,b))
        except: pass
    try:
        ac=api.get_account(); b=float(ac.get('balance',0))
        eq.append((str(ed),b))
    except: pass
    api.close()
    print(f"[BT] Final: ${b:,.2f}")
    return {'equity':eq,'trades':trades,'start_cash':cash,'symbol':sym}


def generate_report(result):
    import pandas as pd, numpy as np

    eq=result['equity']; trades=result['trades']; sc=result['start_cash']
    df=pd.DataFrame(eq,columns=['date','balance'])
    df=df[df['date'].str.match(r'^\d{4}-\d{2}-\d{2}$')]
    df['date']=pd.to_datetime(df['date'],format='%Y-%m-%d'); df=df.set_index('date')
    df['ret']=df['balance'].pct_change()
    df['dd']=(df['balance']/df['balance'].cummax()-1)*100
    fb=df['balance'].iloc[-1] if len(df)>0 else sc
    tr=(fb-sc)/sc*100
    days=(df.index[-1]-df.index[0]).days if len(df)>1 else 1
    ar=((1+tr/100)**(365/max(days,1))-1)*100
    mdd=df['dd'].min()
    xr=df['ret'].dropna()-0.02/252
    sp=np.sqrt(252)*xr.mean()/max(xr.std(),1e-10)
    wins=0
    for i in range(0,len(trades)-1,2):
        if i+1<len(trades):
            if trades[i]['action']=='BUY' and trades[i+1]['action']=='SELL':
                if trades[i+1]['price']>trades[i]['price']: wins+=1
            elif trades[i]['action']=='SELL' and trades[i+1]['action']=='BUY':
                if trades[i+1]['price']<trades[i]['price']: wins+=1
    wr=wins/max(len(trades)//2,1)*100
    df['month']=df.index.to_period('M')
    monthly=df.groupby('month')['ret'].apply(lambda x:(1+x).prod()-1)*100
    hm_data=[{'year':str(ym).split('-')[0],'month':int(str(ym).split('-')[1]),
              'return':round(float(v)*100,2)} for ym,v in monthly.items()]

    template_path=Path(__file__).parent/'template.html'
    html=template_path.read_text(encoding='utf-8')
    html=html.replace('__SYMBOL__',result['symbol'])
    html=html.replace('__RANGE__',f"{eq[0][0]}~{eq[-1][0]}")
    html=html.replace('__INITIAL__',f"{sc:,.0f}")
    html=html.replace('__EQ_DATA__',json.dumps([{'date':e[0],'value':round(e[1],2)} for e in eq]))
    html=html.replace('__TR_DATA__',json.dumps(trades))
    html=html.replace('__DD_DATA__',json.dumps([{'date':str(d)[:10],'dd':round(float(v),2)} for d,v in df['dd'].items()]))
    html=html.replace('__START_CASH__',str(sc))
    html=html.replace('__TOTAL_RET__',f"{tr:.2f}")
    html=html.replace('__ANN_RET__',f"{ar:.2f}")
    html=html.replace('__MAX_DD__',f"{mdd:.2f}")
    html=html.replace('__SHARPE__',f"{sp:.2f}")
    html=html.replace('__TRADES__',str(len(trades)))
    html=html.replace('__WIN_RATE__',f"{wr:.1f}")
    html=html.replace('__FINAL_BAL__',f"{fb:.2f}")
    html=html.replace('__HEATMAP__',json.dumps(hm_data))
    return html


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--symbol",default="DCE.c2501")
    p.add_argument("--start",type=int,default=20240901)
    p.add_argument("--end",type=int,default=20241201)
    p.add_argument("--cash",type=float,default=1000000)
    a=p.parse_args()
    sd=date(a.start//10000,(a.start%10000)//100,a.start%100)
    ed=date(a.end//10000,(a.end%10000)//100,a.end%100)
    result=run_backtest(a.symbol,sd,ed,a.cash)
    html=generate_report(result)
    rp=Path(__file__).parent/'backtest_report.html'
    rp.write_text(html,encoding='utf-8')
    print(f"\n[OK] Report: {rp}")
    webbrowser.open(str(rp.resolve()))

if __name__=="__main__":
    main()
