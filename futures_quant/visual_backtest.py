#!/usr/bin/env python3
"""
CTA可视化回测 - 实时仪表盘
"""
import argparse, sys, threading, io, time
from pathlib import Path
from datetime import date, datetime
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')


# ============================ 全局状态 ============================
class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()
    def reset(self):
        self.eq = []       # [(date, balance), ...]
        self.trades = []   # [{date,action,symbol,price,qty}, ...]
        self.logs = []     # [{time,msg}, ...]  ← 系统日志
        self.pos = {}
        self.bal = 0; self.avail = 0; self.peak = 0
        self.sc = 0; self.run = False; self.done = False; self.pct = 0
        self.sym = ""; self.err = ""
    def upd(self, **kw):
        with self.lock:
            for k,v in kw.items(): setattr(self,k,v)
    def add_log(self, msg):
        now = datetime.now().strftime("%H:%M:%S")
        with self.lock:
            self.logs = self.logs + [{"time":now,"msg":msg}]
    def snap(self):
        with self.lock:
            return {k:getattr(self,k) for k in ['eq','trades','logs','pos',
                'bal','avail','peak','sc','run','done','pct','sym','err']}

S = State()


# ============================ 回测线程 ============================
def run_bt(sym, sd, ed, cash):
    import sys as _s
    _s.stderr.write("[BT] start\n"); _s.stderr.flush()
    try:
        import yaml
        with open(Path(__file__).parent/'config.yaml','r',encoding='utf-8') as f:
            cfg = yaml.safe_load(f)
        from tqsdk import TqApi,TqSim,TqBacktest,TqAuth,TargetPosTask
        from tqsdk.exceptions import BacktestFinished
        from tqsdk.tafunc import ma

        def atr(h,l,c,n=14):
            import pandas as _p
            p_ = c.shift(1)
            t_ = _p.concat([h-l,(h-p_).abs(),(l-p_).abs()],axis=1).max(axis=1)
            return ma(t_,n)

        S.add_log("Connecting TqSdk...")
        S.upd(run=True,sc=cash,peak=cash,sym=sym,bal=cash,
              eq=[(str(sd),cash)])  # ← 立即放一个初始点，图表就不会空白了

        api = TqApi(TqSim(init_balance=cash),
                    backtest=TqBacktest(start_dt=sd,end_dt=ed),
                    auth=TqAuth(cfg['account']['username'],cfg['account']['password']))

        S.add_log("Downloading historical data...")
        kl = api.get_kline_serial(sym,86400,100)
        qt = api.get_quote(sym)
        pt = TargetPosTask(api,sym)

        # 等待初始数据下载完成 (最多等30秒), 同时更新进度
        for i in range(300):
            try:
                api.wait_update()
                n = len(kl['close'])
                S.upd(pct=min(10, int(n/40*10)))  # 下载进度: 0~10%
                if n >= 40:
                    break
            except:
                pass
            if i % 30 == 0 and i > 0:
                S.add_log(f"Downloading... {len(kl['close'])} bars loaded")

        pos = 0; ep = None; td = max((ed-sd).days,1)
        S.add_log(f"Ready! {len(kl['close'])} bars loaded, running {sym} {sd}~{ed}")

        while True:
            try: api.wait_update()
            except BacktestFinished: break
            if not api.is_changing(kl.iloc[-1],"datetime"): continue

            c = kl['close']
            if len(c) < 40: continue   # 只需40根K线(比60更快启动)

            # --- 10/30 双均线 (更灵敏) ---
            mf = ma(c,10)    # 快线
            ms = ma(c,30)    # 慢线
            last = c.iloc[-1]
            atrv = atr(kl['high'],kl['low'],c,14)
            atrv = atrv.iloc[-1] if atrv is not None and len(atrv)>0 else 0

            # 金叉: 快线上穿慢线
            gold = mf.iloc[-1] > ms.iloc[-1] and mf.iloc[-2] <= ms.iloc[-2]
            # 死叉: 快线下穿慢线
            dead = mf.iloc[-1] < ms.iloc[-1] and mf.iloc[-2] >= ms.iloc[-2]

            sig = 0
            if gold and pos <= 0: sig = 1   # 金叉做多
            elif dead and pos >= 0: sig = -1 # 死叉做空
            elif pos > 0 and mf.iloc[-1] < ms.iloc[-1]: sig = -1  # 多头反转平仓
            elif pos < 0 and mf.iloc[-1] > ms.iloc[-1]: sig = 1   # 空头反转平仓
            if ep and pos != 0 and atrv:
                sd2 = atrv * 2
                if pos > 0 and last < ep - sd2: sig = -1
                if pos < 0 and last > ep + sd2: sig = 1

            if sig != 0:
                old = pos
                new = 2 if sig == 1 else -2 if sig == -1 else 0
                pt.set_target_volume(new)
                pos = new; ep = last
                act = "BUY" if sig==1 else ("SELL" if sig==-1 else "CLOSE")
                S.upd(trades=S.trades+[{
                    'date':str(kl.iloc[-1].name)[:10],'action':act,
                    'symbol':sym.split('.')[1],'price':round(last,1),
                    'qty':abs(new-old),
                }])
                S.add_log(f"{act} {sym.split('.')[1]} @ {last:.1f}")
                _s.stderr.write(f"[TRADE] {act}\n"); _s.stderr.flush()

            S.upd(pos={sym:pos})
            try:
                ac = api.get_account()
                b = float(ac.get('balance',0)); a = float(ac.get('available',0))
                dt_ = str(kl.iloc[-1].name)[:10]
                try:
                    ts = kl.iloc[-1].name
                    cd_ = ts.to_pydatetime().date() if hasattr(ts,'to_pydatetime') else ts.date() if hasattr(ts,'date') else sd
                    pct = min(95, int((cd_-sd).days/td*100))
                except: pct = 0
                S.upd(bal=b,avail=a,eq=list(S.eq)+[(dt_,b)],peak=max(S.peak,b),pct=pct)
            except: pass

        try:
            ac = api.get_account(); b = float(ac.get('balance',0))
            S.upd(bal=b,eq=list(S.eq)+[(str(ed),b)])
        except: pass
        S.upd(pct=100,run=False,done=True)
        S.add_log(f"Done! Final: ${b:,.0f}")
        api.close()
        _s.stderr.write("[BT] done\n"); _s.stderr.flush()
    except Exception as e:
        S.upd(err=str(e)); S.add_log(f"ERROR: {e}")
        import traceback; traceback.print_exc()


# ============================ Dash仪表盘 ============================
def create_app():
    import dash
    from dash import dcc,html,Input,Output
    import plotly.graph_objs as go

    app = dash.Dash(__name__,title="CTA Backtest")
    app.config.suppress_callback_exceptions = True
    app.layout = html.Div([
        # 进度条 + 头部
        html.Div(id='pbar'),
        html.Div([
            html.H2("CTA Futures Backtest",style={'margin':0,'fontWeight':300,'color':'#fff'}),
            html.Div(id='hdr',style={'fontSize':13,'color':'#999','marginTop':4}),
        ],style={'background':'linear-gradient(135deg,#1a237e,#311b92)','padding':'12px 20px','borderRadius':'0 0 8px 8px','marginBottom':10}),
        # 指标卡
        html.Div(id='cards',style={'display':'flex','gap':6,'marginBottom':10,'flexWrap':'wrap'}),
        # 图表 + 信息
        html.Div([
            html.Div([
                html.H5("Equity Curve",style={'margin':'0 0 6px 0','color':'#ccc','fontSize':14}),
                dcc.Graph(id='eq_chart',style={'height':300},config={'displayModeBar':False}),
            ],style={'flex':7,'background':'#252830','borderRadius':8,'padding':10}),
            html.Div([
                html.H5("Positions & Trades",style={'margin':'0 0 6px 0','color':'#ccc','fontSize':14}),
                html.Div(id='pos_info',style={'fontSize':13,'lineHeight':1.6}),
                html.Hr(style={'borderColor':'#3a3d45','margin':'6px 0'}),
                html.Div(id='trade_list',style={'fontSize':12,'maxHeight':150,'overflowY':'auto','lineHeight':1.5}),
            ],style={'flex':3,'background':'#252830','borderRadius':8,'padding':10}),
        ],style={'display':'flex','gap':10,'marginBottom':10}),
        # 盈亏分布 + 统计 + 日志
        html.Div([
            html.Div([
                html.H5("Trade P&L",style={'margin':'0 0 6px 0','color':'#ccc','fontSize':14}),
                dcc.Graph(id='pnl_chart',style={'height':200},config={'displayModeBar':False}),
            ],style={'flex':1,'background':'#252830','borderRadius':8,'padding':10}),
            html.Div([
                html.H5("Statistics",style={'margin':'0 0 6px 0','color':'#ccc','fontSize':14}),
                html.Div(id='stats'),
            ],style={'flex':1,'background':'#252830','borderRadius':8,'padding':10}),
            html.Div([
                html.H5("System Log",style={'margin':'0 0 6px 0','color':'#ccc','fontSize':14}),
                html.Div(id='syslog',style={
                    'fontSize':12,'maxHeight':180,'overflowY':'auto',
                    'lineHeight':1.4,'fontFamily':'Consolas,monospace','color':'#aaa',
                }),
            ],style={'flex':1.5,'background':'#252830','borderRadius':8,'padding':10}),
        ],style={'display':'flex','gap':10}),
        html.Div(id='err',style={'color':'#ff5252','marginTop':6,'fontSize':13}),
        dcc.Interval(id='tick',interval=800,n_intervals=0),
    ],style={'background':'#1a1d23','minHeight':'100vh','padding':'0 12px 20px','fontFamily':"'Segoe UI',sans-serif"})

    @app.callback(
        [Output('pbar','children'),Output('hdr','children'),Output('cards','children'),
         Output('eq_chart','figure'),Output('pos_info','children'),Output('trade_list','children'),
         Output('pnl_chart','figure'),Output('stats','children'),Output('syslog','children'),Output('err','children')],
        [Input('tick','n_intervals')]
    )
    def up(_n):
        s = S.snap()
        sc = s['sc'] or 1; bal = s['bal'] or sc; ret = (bal-sc)/sc*100

        pbar = html.Div(style={'width':f'{s["pct"]}%','height':3,
            'background':'#00c853' if s['pct']>=100 else 'linear-gradient(90deg,#00c853,#00e676)',
            'transition':'width .5s'})

        if s['err']: st = f"ERROR: {s['err']}"
        elif s['done']: st = f"Completed | {s['sym']} | {s['pct']}%"
        elif s['run']: st = f"Running {s['pct']}% | {s['sym']}"
        else: st = f"Waiting | {s['sym']}"
        hdr = st

        # 指标卡
        ret_c = '#00c853' if ret>=0 else '#ff5252'
        fp = bal-s['avail']; fp_c = '#00c853' if fp>=0 else '#ff5252'
        dd = (s['peak']-bal)/s['peak']*100 if s['peak']>0 else 0

        def mk(l,v,c=''):
            return html.Div([
                html.Div(v,style={'fontSize':22,'fontWeight':700,'color':c or '#e0e0e0'}),
                html.Div(l,style={'fontSize':10,'color':'#888','textTransform':'uppercase'}),
            ],style={'flex':'1 0 100px','background':'#252830','borderRadius':6,'padding':'8px 12px','textAlign':'center'})

        cards = html.Div([mk("Balance", f"${bal:,.0f}"), mk("Return", f"{ret:+.2f}%",ret_c),
            mk("Trades", str(len(s['trades']))), mk("Win Rate",
            f"{sum(1 for t in s['trades'] if t.get('pnl',0)>0)/max(len(s['trades']),1)*100:.0f}%"
            if s['trades'] else "-"), mk("Drawdown", f"{dd:.2f}%",'#ffd740'),
            mk("Progress", f"{s['pct']}%")], style={'display':'flex','gap':6,'flexWrap':'wrap'})

        # Equity Curve
        eq = s['eq']; fig = go.Figure()
        # 始终显示基准线
        if eq:
            xs=[e[0] for e in eq]; ys=[e[1] for e in eq]
            fig.add_trace(go.Scatter(x=[xs[0], eq[-1][0] if len(eq)>1 else xs[0]],
                y=[sc, sc], mode='lines',
                line=dict(color='#555',dash='dash'), showlegend=False))
            fig.add_trace(go.Scatter(x=xs, y=ys, mode='lines', fill='tozeroy',
                line=dict(color='#00c853', width=2), fillcolor='rgba(0,200,83,0.1)'))
            fig.update_layout(yaxis=dict(range=[sc*0.99, max(ys)*1.01]))
        fig.update_layout(template='plotly_dark',margin=dict(l=0,r=0,t=0,b=0),
            paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
            xaxis=dict(showgrid=False),yaxis=dict(showgrid=True,gridcolor='#333'))

        # Positions
        if s['pos']:
            pi = [html.Div(f"{'LONG' if q>0 else 'SHORT'} {sym} x{abs(q)}",
                style={'color':'#00c853' if q>0 else '#ff5252'}) for sym,q in s['pos'].items()]
        else: pi = [html.Div("No position",style={'color':'#888'})]

        # Trade log
        tl = [html.Div(f"{t['date']} {t['action']} {t['symbol']} @ {t['price']}",
            style={'color':'#00c853' if t['action']=='BUY' else '#ff5252','padding':'2px 0','borderBottom':'1px solid #333'})
            for t in reversed(s['trades'][-15:])]
        if not tl: tl = [html.Div("No trades",style={'color':'#888'})]

        # P&L chart
        pnls = [t.get('pnl',0) for t in s['trades'] if t.get('pnl',0)!=0]
        pfig = go.Figure()
        if pnls:
            colors_ = ['#00c853' if p>=0 else '#ff5252' for p in pnls]
            pfig.add_trace(go.Bar(x=list(range(len(pnls))),y=pnls,marker_color=colors_))
        pfig.update_layout(template='plotly_dark',margin=dict(l=0,r=0,t=0,b=0),
            paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
            xaxis=dict(showgrid=False),yaxis=dict(showgrid=True,gridcolor='#333'),showlegend=False)

        # Statistics
        win = sum(1 for t in s['trades'] if t.get('pnl',0)>0); tot = len(s['trades'])
        wr = win/tot*100 if tot else 0
        stats = html.Table([html.Tr([html.Td(k,style={'color':'#888','padding':'3px 16px','borderBottom':'1px solid #333','fontSize':12}),
            html.Td(v,style={'textAlign':'right','padding':'3px 16px','borderBottom':'1px solid #333','fontWeight':600,'fontSize':12})])
            for k,v in [("Win Rate",f"{wr:.0f}%"),("Trades",str(tot)),("Return",f"{ret:+.2f}%"),
                ("Drawdown",f"{dd:.2f}%"),("Balance",f"${bal:,.0f}")]],
            style={'width':'100%'})

        # System log
        logs = s['logs'][-30:]
        log_html = [html.Div(f"[{lg['time']}] {lg['msg']}",style={'padding':'1px 0'}) for lg in logs]
        if not log_html: log_html = [html.Div("System started...",style={'color':'#666'})]

        err = html.Div(s['err']) if s['err'] else html.Div()
        return pbar,hdr,cards,fig,pi,tl,pfig,stats,log_html,err

    return app


# ============================ 入口 ============================
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--symbol", default="DCE.c2501")
    p.add_argument("--start", type=int, default=20240901)
    p.add_argument("--end", type=int, default=20241201)
    p.add_argument("--cash", type=float, default=1000000)
    p.add_argument("--port", type=int, default=8050)
    a = p.parse_args()
    sd = date(a.start//10000,(a.start%10000)//100,a.start%100)
    ed = date(a.end//10000,(a.end%10000)//100,a.end%100)
    t = threading.Thread(target=run_bt,args=(a.symbol,sd,ed,a.cash),daemon=True)
    t.start()
    app = create_app()
    import webbrowser; webbrowser.open(f'http://127.0.0.1:{a.port}')
    print(f"\n[WEB] http://127.0.0.1:{a.port}\n")
    app.run(debug=False,host='127.0.0.1',port=a.port)

if __name__ == "__main__":
    main()
