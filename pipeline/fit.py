import pickle, numpy as np, pandas as pd, model as M
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge, LinearRegression
S = int(M.load_games().dropna(subset=['result']).season.max())
rows, games, snaps = M.build_all(range(2019,S+1))
rows.to_parquet(f'{M.DATA}/rows.parquet'); pickle.dump(snaps, open(f'{M.DATA}/snaps.pkl','wb'))
r = rows.dropna(subset=M.FEATS)
# walk-forward: each test season trained on all prior seasons
preds=[]
for s in range(2022,S+1):
    tr=r[(r.season<s)&r.pts.notna()]; te=r[r.season==s]
    m=make_pipeline(StandardScaler(),Ridge(alpha=40)).fit(tr[M.FEATS],tr.pts)
    preds.append(te.assign(pred=m.predict(te[M.FEATS])))
p=pd.concat(preds)
w=p.pivot_table(index='game_id',columns='side',values='pred'); w.columns=['pa','ph']
g=games.set_index('game_id')
w=w.join(g[['season','week','spread_line','total_line','result','total','home_moneyline','away_moneyline']])
w['mm']=w.ph-w.pa; w['mt']=w.ph+w.pa
d=w.dropna(subset=['result','spread_line'])
print('n',len(d),'MAE model',(d.mm-d.result).abs().mean().round(3),'mkt',(d.spread_line-d.result).abs().mean().round(3))
print('resid SD model',(d.result-d.mm).std().round(2),'mkt',(d.result-d.spread_line).std().round(2))
lr=LinearRegression().fit(d[['mm','spread_line']],d.result); print('margin blend coefs',lr.coef_.round(3),lr.intercept_.round(2))
lt=LinearRegression().fit(d[['mt','total_line']],d.total); print('total blend coefs',lt.coef_.round(3),lt.intercept_.round(2))
# ATS by edge bucket (model vs market)
d=d.assign(edge=d.mm-d.spread_line, cover=np.sign(d.result-d.spread_line))
d=d[d.cover!=0]
for lo,hi in [(0,1.5),(1.5,3),(3,5),(5,99)]:
    s=d[d.edge.abs().between(lo,hi)]
    hit=(np.sign(s.edge)==s.cover).mean(); print(f'spread edge {lo}-{hi}: n={len(s)} hit={hit:.3f}')
t=w.dropna(subset=['total','total_line']); t=t.assign(edge=t.mt-t.total_line, res=np.sign(t.total-t.total_line)); t=t[t.res!=0]
for lo,hi in [(0,1.5),(1.5,3),(3,5),(5,99)]:
    s=t[t.edge.abs().between(lo,hi)]
    print(f'total edge {lo}-{hi}: n={len(s)} hit={(np.sign(s.edge)==s.res).mean():.3f}')
w.to_parquet(f'{M.DATA}/wf_preds.parquet')
final=make_pipeline(StandardScaler(),Ridge(alpha=40)).fit(r[r.pts.notna()][M.FEATS], r[r.pts.notna()].pts)
pickle.dump(final, open(f'{M.DATA}/points_model.pkl','wb'))
co=final[-1].coef_/final[0].scale_
print(dict(zip(M.FEATS,np.round(co,3))))
