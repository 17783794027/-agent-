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

    def get_date(kl, idx=-1):
        """从K线数据中提取日期"""
        import pandas as _pd
        try:
            ts = kl['datetime'].iloc[idx]
            return str(_pd.Timestamp(ts).strftime('%Y-%m-%d'))
        except:
            return str(_pd.Timestamp(kl['datetime'].iloc[idx]))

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
            trades.append({'date':get_date(kl),
                'action':'BUY' if sig==1 else 'SELL','price':round(last,1),
                'qty':abs(new-old),'pnl':pnl})
            sys.stderr.write(f"[TRADE] {'BUY' if sig==1 else 'SELL'} @ {last:.1f}\n")
        try:
            ac=api.get_account(); b=float(ac.get('balance',0))
            eq.append((get_date(kl), b))
        except: pass
    try:
        ac=api.get_account(); b=float(ac.get('balance',0))
        eq.append((str(ed),b))
    except: pass
    api.close()
    print(f"[BT] Final: ${b:,.2f}")
    return {'equity':eq,'trades':trades,'start_cash':cash,'symbol':sym}


def generate_report(result):
    import pandas as pd, numpy as np, math

    eq=result['equity']; trades=result['trades']; sc=result['start_cash']
    df=pd.DataFrame(eq,columns=['date','balance'])
    df=df[df['date'].str.match(r'^\d{4}-\d{2}-\d{2}$')]
    df['date']=pd.to_datetime(df['date'],format='%Y-%m-%d'); df=df.set_index('date')
    df['ret']=df['balance'].pct_change()
    df['dd']=(df['balance']/df['balance'].cummax()-1)*100
    fb=df['balance'].iloc[-1] if len(df)>0 else sc
    tot_ret=(fb-sc)/sc*100
    days=(df.index[-1]-df.index[0]).days if len(df)>1 else 1
    ann_ret=((1+tot_ret/100)**(365/max(days,1))-1)*100
    mdd=df['dd'].min()
    xr=df['ret'].dropna()-0.02/252
    sharpe=np.sqrt(252)*xr.mean()/max(xr.std(),1e-10)
    calmar=abs(ann_ret/max(mdd,0.01)) if mdd!=0 else 0

    # 交易统计分析
    trade_pnls=[]
    wins=0; losses=0; total_win=0; total_loss=0
    for i in range(0,len(trades)-1,2):
        if i+1<len(trades):
            entry=trades[i]['price']; exit_=trades[i+1]['price']
            if trades[i]['action']=='BUY' and trades[i+1]['action']=='SELL':
                pnl=round((exit_-entry)*trades[i]['qty']*10,2)
            elif trades[i]['action']=='SELL' and trades[i+1]['action']=='BUY':
                pnl=round((entry-exit_)*trades[i]['qty']*10,2)
            else: pnl=0
            trade_pnls.append(pnl)
            if pnl>0: wins+=1; total_win+=pnl
            elif pnl<0: losses+=1; total_loss+=abs(pnl)

    total_trades=len(trades)
    wr=wins/max(wins+losses,1)*100
    avg_win=total_win/max(wins,1); avg_loss=-total_loss/max(losses,1)
    profit_factor=total_win/max(total_loss,1)

    # 最大连续亏损
    consec_losses=0; max_cl=0
    for p in trade_pnls:
        if p<0: consec_losses+=1; max_cl=max(max_cl,consec_losses)
        else: consec_losses=0

    # 月度收益
    df['month']=df.index.to_period('M')
    monthly=df.groupby('month')['ret'].apply(lambda x:(1+x).prod()-1)*100
    hm_data=[{'year':str(ym).split('-')[0],'month':int(str(ym).split('-')[1]),
              'ret':round(float(v)*100,2)} for ym,v in monthly.items()]

    chart_data={
        'initialCash':sc,
        'finalBalance':round(fb,2),
        'equityCurve':[[e[0],round(e[1],2)] for e in eq],
        'drawdown':[[str(d)[:10],round(float(v),2)] for d,v in df['dd'].items()],
        'trades':trades,
        'tradePnls':[round(p,2) for p in trade_pnls],
        'monthlyReturns':hm_data,
        'metrics':{
            'finalBalance':round(fb,2),'totalReturn':round(tot_ret,2),
            'annualReturn':round(ann_ret,2),'maxDrawdown':round(mdd,2),
            'sharpe':round(sharpe,2),'calmar':round(calmar,2),
            'profitFactor':round(profit_factor,2),'winRate':round(wr,1),
            'totalTrades':total_trades,'avgWin':round(avg_win,2),
            'avgLoss':round(avg_loss,2),'maxConsecLosses':max_cl,
        }
    }

    template_path=Path(__file__).parent/'template.html'
    html=template_path.read_text(encoding='utf-8')
    html=html.replace('__SYMBOL__',result['symbol'])
    html=html.replace('__RANGE__',f"{eq[0][0]}~{eq[-1][0]}")
    html=html.replace('__INITIAL__',f"{sc:,.0f}")
    html=html.replace('__CHART_DATA__',json.dumps(chart_data))
    return html


def run_optimize(sym, sd, ed, cash):
    """参数优化: 搜索最优的(fast, slow)均线组合"""
    import yaml
    with open(Path(__file__).parent/'config.yaml','r',encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    from tqsdk import TqApi,TqSim,TqBacktest,TqAuth,TargetPosTask
    from tqsdk.exceptions import BacktestFinished

    results=[]
    for fast in [5,10,15,20]:
        for slow in [20,30,40,60]:
            if fast>=slow: continue
            print(f"[OPT] testing MA({fast},{slow})...")
            api=TqApi(TqSim(init_balance=cash),
                backtest=TqBacktest(start_dt=sd,end_dt=ed),
                auth=TqAuth(cfg['account']['username'],cfg['account']['password']))
            kl=api.get_kline_serial(sym,86400,200)
            pt=TargetPosTask(api,sym)
            for _ in range(600):
                try: api.wait_update()
                except: pass
                if len(kl['close'])>=max(fast,slow)+5: break
            from tqsdk.tafunc import ma
            pos,ep=0,None; start_bal=cash
            while True:
                try: api.wait_update()
                except BacktestFinished: break
                if not api.is_changing(kl.iloc[-1],"datetime"): continue
                c=kl['close']
                if len(c)<max(fast,slow)+2: continue
                mf=ma(c,fast); ms=ma(c,slow); last=c.iloc[-1]
                gold=mf.iloc[-1]>ms.iloc[-1] and mf.iloc[-2]<=ms.iloc[-2]
                dead=mf.iloc[-1]<ms.iloc[-1] and mf.iloc[-2]>=ms.iloc[-2]
                sig=0
                if gold and pos<=0: sig=1
                elif dead and pos>=0: sig=-1
                elif pos>0 and mf.iloc[-1]<ms.iloc[-1]: sig=-1
                elif pos<0 and mf.iloc[-1]>ms.iloc[-1]: sig=1
                if sig!=0:
                    new=2 if sig==1 else -2
                    pt.set_target_volume(new); pos=new; ep=last
            try:
                ac=api.get_account(); fb=float(ac.get('balance',0))
                ret=(fb-cash)/cash*100
            except: ret=0
            api.close()
            results.append({'fast':fast,'slow':slow,'return':round(ret,2)})
            print(f"  -> Return: {ret:+.2f}%")

    results.sort(key=lambda x:x['return'],reverse=True)
    print("\n[OPT] Top 5 parameter combinations:")
    for i,r in enumerate(results[:5]):
        print(f"  {i+1}. MA({r['fast']},{r['slow']}): {r['return']:+.2f}%")
    return results[0] if results else None


def main():
    p=argparse.ArgumentParser(description="CTA回测报表生成器")
    p.add_argument("--symbol",default="DCE.c2501",help="品种代码")
    p.add_argument("--start",type=int,default=20240901)
    p.add_argument("--end",type=int,default=20241201)
    p.add_argument("--cash",type=float,default=1000000)
    p.add_argument("--optimize",action="store_true",help="运行参数优化")
    a=p.parse_args()
    sd=date(a.start//10000,(a.start%10000)//100,a.start%100)
    ed=date(a.end//10000,(a.end%10000)//100,a.end%100)

    if a.optimize:
        print("="*50)
        print("Parameter Optimization")
        print("="*50)
        best=run_optimize(a.symbol,sd,ed,a.cash)
        if best:
            print(f"\nBest: MA({best['fast']},{best['slow']}) = {best['return']:+.2f}%")
        return

    result=run_backtest(a.symbol,sd,ed,a.cash)
    html=generate_report(result)
    rp=Path(__file__).parent/'backtest_report.html'
    rp.write_text(html,encoding='utf-8')
    print(f"\n[OK] Report: {rp}")
    webbrowser.open(str(rp.resolve()))

if __name__=="__main__":
    main()
