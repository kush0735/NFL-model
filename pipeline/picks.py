"""Picks engine: a line-for-line port of the Google Sheet's Model tab formulas.

Input: week.json from run_week.py (base points, lines, QBs, injuries, reliability) plus kickoff weather.
Output: one dict per game with the projection, blended forecast, probabilities, picks and 0-10 scores.
"""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

# Settings tab, column B
S = dict(
    w_spread=0.25,      # B5  model weight vs market (spread)
    w_total=0.25,       # B6  model weight vs market (total)
    cap=4.0,            # B7  max believable model-vs-market gap
    be110=0.524,        # B8  break-even at -110
    p10=0.58,           # B9  probability that earns a 10
    ml_edge_full=0.05,  # B10 ML edge that earns full value points
    ml_conf_full=0.85,  # B11 ML win % that earns full confidence points
    inj_cap=3.5,        # B14 injury cap per team
    doubtful=1.0,       # Doubtful regulars played 1.4% of the time (2018-26, 588 cases): counts as Out
    questionable=0.33,  # Questionable regulars played 72% of the time and missed ~33% of their usual snaps (5,924 cases)
    sd_margin=13.0,     # B16
    sd_total=13.2,      # B17
    total_center=0.2,   # B18
    top_cut=5.0,        # B25 Top Pick cutoff (totals)
    top_cut_spread=4.0, # spread picks scoring 4+ won 56-62% in every season 2022-26 (walk-forward); under 4 lost
    ml_value=False,     # moneyline value bets returned -16.6% per bet over 679 backtest bets: disabled
)
# Settings tab, D:E (points for a full-time starter out)
POSVAL = {'T': 0.5, 'G': 0.3, 'C': 0.35, 'WR': 0.45, 'TE': 0.3, 'RB': 0.2, 'FB': 0.05, 'DE': 0.45, 'OLB': 0.35, 'DT': 0.3,
          'NT': 0.25, 'LB': 0.2, 'ILB': 0.2, 'MLB': 0.2, 'CB': 0.4, 'S': 0.3, 'FS': 0.3, 'SS': 0.3, 'DB': 0.3, 'K': 0.4,
          'P': 0.1, 'LS': 0.05}

_G = json.load(open(os.path.join(HERE, 'grids', 'grids.json')))
MK, MW = np.array(_G['margin_k'], float), np.array(_G['margin_w'], float)
TK, TW = np.array(_G['total_k'], float), np.array(_G['total_w'], float)
ADJ = {round(a * 2): (b, c) for a, b, c in _G['adj']}   # key: expected home margin * 2


def sround(x, nd=0):
    """Google Sheets ROUND: half away from zero."""
    m = 10 ** nd
    return math.copysign(math.floor(abs(x) * m + 0.5), x) / m


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def adj_lookup(v, col):
    k = int(sround(clamp(v, -20, 20) * 2))
    return ADJ.get(k, (0.0, 0.0))[col]


def p_home_cover(X, T):
    """Model!AA: P(home covers home line T) given expected home margin X."""
    p = np.exp(-0.5 * ((MK - X) / S['sd_margin']) ** 2) * MW
    c, l = p[MK + T > 0].sum(), p[MK + T < 0].sum()
    return clamp(c / (c + l) + adj_lookup(-T, 0), 0.01, 0.99)


def p_home_win(X):
    """Model!AI: P(home wins) given expected home margin X."""
    p = np.exp(-0.5 * ((MK - X) / S['sd_margin']) ** 2) * MW
    c, l = p[MK > 0].sum(), p[MK < 0].sum()
    return clamp(c / (c + l) + adj_lookup(X, 1), 0.01, 0.99)


def p_over(Y, U):
    """Model!AE: P(over U) given expected total Y."""
    p = np.exp(-0.5 * ((TK - Y - S['total_center']) / S['sd_total']) ** 2) * TW
    o, u = p[TK > U].sum(), p[TK < U].sum()
    return o / (o + u)


def break_even(odds):
    return -odds / (100 - odds) if odds < 0 else 100 / (odds + 100)


def fmt_line(x):
    return 'PK' if x == 0 else f'{x:+.1f}'


def fmt_num(x):
    return f'{x:g}'


def injury_points(injuries):
    """Injuries tab: impact = position value x snap share x status factor, split into Off / Def per team."""
    out = {}
    for x in injuries:
        side = 'Off' if x['side'] in ('Off', 'ST') and x['pos'] != 'P' else 'Def'
        val = POSVAL.get(x['pos'], 0.2) * x['snap'] * {'Doubtful': S['doubtful'], 'Questionable': S['questionable']}.get(x['status'], 1.0)
        out[(x['team'], side)] = out.get((x['team'], side), 0.0) + val
    return out


def kickoff_text(k):
    import datetime as dt
    d = dt.datetime.strptime(k, '%Y-%m-%d %H:%M')
    return d.strftime('%a %-m/%-d %-I:%M %p')


def game(g, coef, inj, wx):
    """All Model-tab columns for one game. wx = {'temp': F, 'wind': mph} or None."""
    a, h = g['away'], g['home']
    outdoor = g['roof'] in ('outdoors', 'open')
    wind = (wx or {}).get('wind', 0.0) if outdoor else 0.0                    # I
    temp = (wx or {}).get('temp', 65.0) if outdoor else 65.0                  # J
    if wind is None: wind = 0.0
    if temp is None: temp = 65.0
    K = 2 * (coef['wind'] * max(0, wind - 8) + coef['cold'] * max(0, 40 - temp))
    L = -min(S['inj_cap'], inj.get((a, 'Off'), 0)) + min(S['inj_cap'], inj.get((h, 'Def'), 0))
    M = -min(S['inj_cap'], inj.get((h, 'Off'), 0)) + min(S['inj_cap'], inj.get((a, 'Def'), 0))
    N = g['base_away'] + K / 2 + L
    O = g['base_home'] + K / 2 + M
    P, Q = N + O, O - N
    T, U, V, W = g['home_line'], g['total_line'], g['away_ml'], g['home_ml']
    rel = g['rel']
    X = Q if T is None else -T + S['w_spread'] * clamp(Q + T, -S['cap'], S['cap'])
    Y = P if U is None else U + S['w_total'] * clamp(P - U, -S['cap'], S['cap'])
    score = lambda pr: sround(clamp((pr - S['be110']) / (S['p10'] - S['be110']) * 10, 0, 10) * rel, 1)
    out = dict(id=g['game_id'], k=kickoff_text(g['kickoff']), kickoff=g['kickoff'], a=a, h=h, aqb=g['away_qb'] or '', hqb=g['home_qb'] or '',
               base_a=round(g['base_away'], 2), base_h=round(g['base_home'], 2), roof='outdoors' if outdoor else 'indoor',
               wind=round(wind, 1), temp=round(temp, 1), wx_adj=round(K, 2), inj_a=round(L, 2), inj_h=round(M, 2),
               pa=round(N, 2), ph=round(O, 2), ptot=round(P, 2), pmargin=round(Q, 2), pwin=h if Q >= 0 else a,
               mline=T, mtot=U, aml=V, hml=W, bm=round(X, 3), bt=round(Y, 2), rel=rel, notes=g.get('why') or '')
    # spread
    if T is not None:
        aa = p_home_cover(X, T)
        out['sp'] = f'{h} {fmt_line(T)}' if aa >= 0.5 else f'{a} {fmt_line(-T)}'
        out['spc'] = round(max(aa, 1 - aa), 4)
        out['sps'] = score(out['spc'])
        out['p_home_cover'] = round(aa, 4)
    else:
        out.update(sp='', spc=None, sps=0)
    # total
    if U is not None:
        ae = p_over(Y, U)
        out['ou'] = ('Over ' if ae >= 0.5 else 'Under ') + fmt_num(U)
        out['ouc'] = round(max(ae, 1 - ae), 4)
        out['ous'] = score(out['ouc'])
        out['p_over'] = round(ae, 4)
    else:
        out.update(ou='', ouc=None, ous=0)
    # moneyline
    ai = p_home_win(X)
    out['p_home_win'] = round(ai, 4)
    if V is not None and W is not None:
        hb, ab = break_even(W), break_even(V)
        out['mkt_p_home'] = round(hb / (hb + ab), 4)
        eh, ea = ai - hb, (1 - ai) - ab
        if S['ml_value'] and max(eh, ea) > 0:
            side_home = eh >= ea
            out['ml'] = h if side_home else a
            out['mlwp'] = round(ai if side_home else 1 - ai, 4)
            out['mlp'] = W if side_home else V
            out['mledge'] = round(out['mlwp'] - break_even(out['mlp']), 4)
            out['mls'] = sround(clamp(5 * max(0, out['mlwp'] - 0.5) / (S['ml_conf_full'] - 0.5) + 5 * out['mledge'] / S['ml_edge_full'], 0, 10) * rel, 1)
        else:
            out.update(ml='', mlwp=None, mlp=None, mledge=None, mls=0)
    else:
        out.update(ml='', mlwp=None, mlp=None, mledge=None, mls=0, mkt_p_home=None)
    out['best'] = max(out['sps'], out['ous'], out['mls'])
    out['sp_lean'] = bool(out['sp']) and out['sps'] < S['top_cut_spread']
    # blended view
    out['win'] = h if X > 0 else (a if X < 0 else 'Toss-up')
    out['wp'] = round(max(ai, 1 - ai), 4)
    r2 = sround(abs(X) * 2)
    out['bline'] = 'PK' if r2 == 0 else f"{h if X > 0 else a} -{r2 / 2:.1f}"
    out['ba'], out['bh'] = int(sround((Y - X) / 2)), int(sround((Y + X) / 2))
    out['proj'] = f"{a} {int(sround(N))} - {h} {int(sround(O))}"
    # top pick: spread qualifies at 4+, total at 5+ (moneyline only if ml_value is turned back on)
    cands = []
    if out['ml'] and out['mls'] >= S['top_cut']:
        cands.append((out['mls'], 2, out['ml'] + ' ML'))
    if out['sp'] and out['sps'] >= S['top_cut_spread']:
        cands.append((out['sps'], 1, out['sp']))
    if out['ou'] and out['ous'] >= S['top_cut']:
        cands.append((out['ous'], 0, out['ou']))
    out['top'] = max(cands)[2] if cands else ''
    return out


def build(week_json, weather):
    """weather: {game_id: {'temp':..,'wind':..}}"""
    inj = injury_points(week_json['injuries'])
    return [game(g, week_json['coef'], inj, weather.get(g['game_id'])) for g in week_json['games']]
