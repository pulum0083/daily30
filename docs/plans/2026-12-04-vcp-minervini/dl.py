# S&P 500 OHLCV 2015~ 와 편입일 피클 만들기
import sys, pandas as pd, yfinance as yf
S=sys.argv[1]; R=sys.argv[2]
a=pd.read_csv(R+"/docs/plans/2026-11-29-vcp-watch/sp500_added_20261129.csv")
print(a.columns.tolist(), len(a))
tick=[str(t).replace('.','-') for t in a.iloc[:,0]]
D=yf.download(tick,start="2015-01-01",end="2026-11-29",auto_adjust=True,progress=False,threads=True)
D.to_pickle(S+"/sp.pkl")
a=a.rename(columns={a.columns[0]:"t",a.columns[1]:"added"}); a["t"]=tick; a["added"]=pd.to_datetime(a["added"],errors="coerce")
a.to_pickle(S+"/added.pkl"); print(D["Close"].shape)
