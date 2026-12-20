import io, re, os, csv, json, unicodedata
import numpy as np, pandas as pd, streamlit as st, yfinance as yf

st.set_page_config('Portfolio Tracker', '📈', layout='wide')
TX, MP = 'transacoes.csv', 'mapeamento.json'
BR = ['IBKR', 'Trading 212', 'XTB', 'DeGiro', 'Freedom24']

# ---------- leitura de ficheiros ----------
norm = lambda h: re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFD', str(h).lower()).encode('ascii', 'ignore').decode())
AL = dict(date=['date', 'datetime', 'time', 'data', 'tradedate', 'datahora', 'opentime', 'executiondate'],
          sym=['ticker', 'symbol', 'simbolo', 'instrument', 'ativo'], isin=['isin'],
          name=['name', 'nome', 'produto', 'product', 'description', 'descricao'],
          qty=['noofshares', 'quantity', 'qty', 'shares', 'quantidade', 'volume'],
          px=['priceshare', 'pricepershare', 'tprice', 'tradeprice', 'price', 'preco', 'openprice'],
          ccy=['currencypriceshare', 'currencypricepershare', 'currencyprimary', 'currency', 'moeda'],
          fx=['exchangerate', 'fxratetobase', 'taxadecambio', 'fxrate'],
          side=['action', 'side', 'buysell', 'type', 'operacao', 'tipo', 'direction'],
          cls=['assetclass', 'assetcategory'], cdate=['closetime'], cpx=['closeprice'])
SUF = dict(US='', UK='.L', DE='.DE', FR='.PA', NL='.AS', ES='.MC', IT='.MI', PL='.WA', CH='.SW', SE='.ST', DK='.CO', NO='.OL', PT='.LS', HU='.BD', CZ='.PR')
CUR = dict(US='USD', UK='GBP', PL='PLN', CZ='CZK', CH='CHF', SE='SEK', DK='DKK', NO='NOK', HU='HUF')

def colmap(h):
    n = [norm(x) for x in h]; m = {}
    for k, al in AL.items():
        for a in al:
            if a in n: m[k] = n.index(a); break
    return m

def num(s):
    s = re.sub(r'[^\d,.\-]', '', str(s))
    if not s: return np.nan
    c, p = s.rfind(','), s.rfind('.')
    if c > -1 and p > -1: s = s.replace('.', '').replace(',', '.') if c > p else s.replace(',', '')
    elif c > -1: s = s.replace(',', '') if re.fullmatch(r'-?\d{1,3}(,\d{3})+', s) else s.replace(',', '.')
    try: return float(s)
    except ValueError: return np.nan

def dt(s):
    s = str(s).strip()
    m = re.match(r'(\d{4})[-/.]?(\d{2})[-/.]?(\d{2})', s)
    if m: return pd.Timestamp(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r'(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})', s)
    try: return pd.Timestamp(int(m[3]), int(m[2]), int(m[1])) if m else None
    except ValueError: return None

def parse(rows, fn, bs):
    hdr, body, ib = None, rows, False
    tr = [r for r in rows if r and r[0] == 'Trades']
    H = next((r for r in tr if r[1] == 'Header'), None)
    if H:
        ib, hdr = True, H[2:]; body = [r[2:] for r in tr if r[1] == 'Data' and r[2] == 'Order']
    else:
        for i, r in enumerate(rows[:30]):
            m = colmap(r)
            if 'date' in m and 'qty' in m and 'px' in m and ('sym' in m or 'isin' in m or 'name' in m): hdr, body = r, rows[i + 1:]; break
    if hdr is None: return None
    m, nh = colmap(hdr), [norm(x) for x in hdr]
    f = fn.lower()
    b = bs if bs != 'auto' else ('IBKR' if ib or re.search(r'ibkr|interactive|^u\d{6,}', f) else 'Trading 212' if re.search(r'trading|t212', f) or 'noofshares' in nh
        else 'XTB' if 'xtb' in f or 'cdate' in m else 'DeGiro' if 'degiro' in f or 'isin' in nh else 'Freedom24' if re.search(r'freedom|f24', f) else 'Outra')
    out = []
    for r in body:
        g = lambda k: str(r[m[k]]).strip() if k in m and m[k] < len(r) else ''
        d, q, p = dt(g('date')), num(g('qty')), num(g('px'))
        if d is None or np.isnan(q) or np.isnan(p) or q == 0: continue
        sd0 = g('side')
        if re.search(r'deposit|dividend|interest|withdraw|dep[oó]sito|dividendo|juro|fee|convers', sd0, re.I): continue
        cl = g('cls')
        if re.search(r'forex|option|future|cash|bond', cl, re.I): continue
        sd = -1 if re.search(r'sell|vend', sd0, re.I) else 1 if re.search(r'buy|compra', sd0, re.I) else int(np.sign(q))
        s = (g('sym') or g('isin') or g('name')).upper()
        if not s: continue
        c = g('ccy').upper()
        if not re.fullmatch(r'[A-Z]{3}', c) and 'px' in m and m['px'] + 1 < len(r) and re.fullmatch(r'[A-Z]{3}', str(r[m['px'] + 1]).strip()): c = str(r[m['px'] + 1]).strip()
        if not re.fullmatch(r'[A-Z]{3}', c): c = CUR.get(s.split('.')[-1], 'EUR')
        if c == 'GBX': p, c = p / 100, 'GBP'
        x = num(g('fx'))
        if x > 0 and nh[m['fx']] == 'fxratetobase': x = 1 / x
        x = 1.0 if c == 'EUR' else (x if x > 0 else np.nan)
        n = g('name') or s
        k = 'ETF' if re.search(r'etf|ucits|ishares|vanguard|xtrackers|amundi|spdr|invesco|lyxor|wisdomtree|vaneck', cl + ' ' + n, re.I) else 'Ação'
        row = dict(d=d, b=b, s=s, n=n, q=abs(q), sd=sd, p=p, c=c, fx=x, k=k)
        out.append(row)
        if 'cdate' in m:
            cd, cp = dt(g('cdate')), num(g('cpx'))
            if cd is not None and cp > 0: out.append({**row, 'd': cd, 'sd': -sd, 'p': cp})
    return out

def read(f, bs):
    new = []
    if f.name.lower().endswith(('xlsx', 'xls')):
        sets = [df.fillna('').astype(str).values.tolist() for df in pd.read_excel(f, sheet_name=None, header=None, dtype=str).values()]
    else:
        t = f.read().decode('utf-8-sig', 'ignore'); l = t.split('\n', 1)[0]
        d = max([';', '\t', ','], key=l.count); sets = [list(csv.reader(io.StringIO(t), delimiter=d))]
    for rows in sets:
        r = parse(rows, f.name, bs)
        if r: new += r
    return new

# ---------- dados de mercado (Yahoo Finance) ----------
@st.cache_data(ttl=3600, show_spinner='A obter preços do Yahoo Finance…')
def prices(tk, start):
    out, cur = {}, {}
    for t in tk:
        try:
            h = yf.Ticker(t); d = h.history(start=start, auto_adjust=False)['Close']
            m = h.history_metadata.get('currency', '')
            if m == 'GBp': d, m = d / 100, 'GBP'
            d.index = d.index.tz_localize(None).normalize(); out[t] = d[~d.index.duplicated()]; cur[t] = m
        except Exception: pass
    return pd.DataFrame(out).sort_index(), cur

@st.cache_data(ttl=86400)
def resolve(s):
    if re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}\d', s):
        try: return yf.Search(s, max_results=3).quotes[0]['symbol']
        except Exception: return s
    if '.' in s:
        b, x = s.rsplit('.', 1)
        if x in SUF: return b + SUF[x]
    return s

# ---------- cálculo ----------
def build(T, P, FX, wf):
    D = P.index[P.index >= T.d.min()]
    pr = P.reindex(D).ffill().fillna(0)
    fx = FX.reindex(D).ffill().bfill(); fx['EUR'] = 1.0
    fxl = fx.iloc[-1]
    V, F = pd.Series(0.0, D), pd.Series(0.0, D)
    for y, g in T.groupby('y'):
        if y not in P: continue
        c = g.c.iloc[0]; s = (g.sd * g.q).groupby(g.d).sum()
        q = s.reindex(D.union(s.index)).fillna(0).cumsum().reindex(D)
        V += q * pr[y] / (fx[c] if wf else fxl[c])
    for t in T.itertuples():
        if t.y not in P: continue
        i = min(D.searchsorted(t.d), len(D) - 1)
        r = (FX[t.c].asof(t.d) if t.c != 'EUR' else 1.0) if wf else fxl[t.c]
        F.iloc[i] += t.sd * t.q * t.p / (r if r == r else 1.0)
    prev = V.shift()
    return ((V - F) / prev).where(prev > 0, 1.0).cumprod()

def perf(I):
    I = I.dropna()
    if len(I) < 2: return {}
    L, ld = I.iloc[-1], I.index[-1]
    at = lambda d: I[:d].iloc[-1] if len(I[:d]) else np.nan
    r = {'1D': L / I.iloc[-2] - 1, '1M': L / at(ld - pd.DateOffset(months=1)) - 1, '1A': L / at(ld - pd.DateOffset(years=1)) - 1}
    y0 = at(pd.Timestamp(ld.year - 1, 12, 31)); r['YtD'] = L / (y0 if y0 == y0 else I.iloc[0]) - 1
    for y in sorted(set(I.index.year)):
        b = at(pd.Timestamp(y - 1, 12, 31)); r[str(y)] = at(pd.Timestamp(y, 12, 31)) / (b if b == b else I.iloc[0]) - 1
    return r

# ---------- interface ----------
tx = st.session_state.get('tx', pd.DataFrame(columns=['d', 'b', 's', 'n', 'q', 'sd', 'p', 'c', 'fx', 'k']))
with st.sidebar:
    st.header('Importar')
    bs = st.selectbox('Corretora', ['auto'] + BR, format_func=lambda x: 'Detetar automaticamente' if x == 'auto' else x)
    fs = st.file_uploader('Ficheiros (vários)', accept_multiple_files=True, type=['csv', 'tsv', 'txt', 'xlsx', 'xls'])
    if fs and st.button('Importar'):
        for f in fs:
            n = read(f, bs)
            st.write(f'{f.name}: {len(n)} transações' if n else f'{f.name}: formato não reconhecido')
            tx = pd.concat([tx, pd.DataFrame(n)], ignore_index=True)
        tx = tx.drop_duplicates(['d', 'b', 's', 'q', 'p', 'sd']).sort_values('d'); st.session_state.tx = tx
    if st.button('Apagar todas as transações'):
        tx = tx.iloc[0:0]; st.session_state.tx = tx
    st.header('Cópia de segurança')
    st.caption('Os dados ficam só nesta sessão do browser. Descarrega uma cópia para os recuperares depois.')
    st.download_button('Descarregar cópia (.json)', json.dumps(dict(tx=json.loads(tx.to_json(orient='records', date_format='iso')), mp=st.session_state.get('mp', {}))), 'portfolio_backup.json', 'application/json')
    bk = st.file_uploader('Restaurar cópia', type=['json'])
    if bk and st.button('Restaurar'):
        z = json.load(bk); tx = pd.DataFrame(z['tx']); tx['d'] = pd.to_datetime(tx['d']); st.session_state.tx = tx; st.session_state.mp = z['mp']
    st.header('Vista')
    fk = st.selectbox('Tipo', ['Ações + ETF', 'Ação', 'ETF'])
    fb = st.selectbox('Corretora', ['Todas'] + sorted(tx.b.unique()))
    wf = st.radio('Retornos', ['Com variação cambial', 'Sem variação cambial']) == 'Com variação cambial'
    cmpt = st.text_input('Comparar com (tickers Yahoo, separados por vírgula)', '^GSPC, URTH')
st.title('📈 Portfolio Tracker')
if tx.empty: st.info('Importa os ficheiros das corretoras na barra lateral.'); st.stop()
tx['d'] = pd.to_datetime(tx.d)

mp = dict(st.session_state.get('mp', {}))
for s in tx.s.unique():
    if s not in mp: mp[s] = dict(y=resolve(s), k=tx[tx.s == s].k.iloc[0])
with st.expander('Mapeamento símbolo → ticker Yahoo (corrige se algum preço faltar)'):
    ed = st.data_editor(pd.DataFrame([dict(simbolo=s, yahoo=v['y'], tipo=v['k']) for s, v in mp.items()]), hide_index=True,
                        column_config=dict(simbolo=st.column_config.TextColumn(disabled=True), tipo=st.column_config.SelectboxColumn(options=['Ação', 'ETF'])))
    mp = {r.simbolo: dict(y=r.yahoo, k=r.tipo) for r in ed.itertuples()}; st.session_state.mp = mp
tx['y'] = tx.s.map(lambda s: mp[s]['y']); tx['k'] = tx.s.map(lambda s: mp[s]['k'])
T = tx[((tx.k == fk) | (fk == 'Ações + ETF')) & ((tx.b == fb) | (fb == 'Todas'))].sort_values('d')
if T.empty: st.warning('Sem transações para este filtro.'); st.stop()

start = (T.d.min() - pd.Timedelta(days=10)).strftime('%Y-%m-%d')
bm = [x.strip() for x in cmpt.split(',') if x.strip()]
P, pc = prices(tuple(sorted(set(T.y) | set(bm))), start)
miss = [y for y in set(T.y) if y not in P]
if miss: st.warning('Sem preços para: ' + ', '.join(miss) + ' — corrige o ticker no mapeamento.')
ccys = (set(T.c) | {pc.get(b, 'EUR') for b in bm}) - {'EUR', ''}
FXr, _ = prices(tuple(f'EUR{c}=X' for c in sorted(ccys)), start)
FX = FXr.rename(columns=lambda c: c[3:6])
T = T[T.y.isin(P.columns)]
I = build(T, P, FX, wf)

rows = {'Carteira': perf(I)}
lines = {'Carteira': I}
for b in bm:
    if b not in P: continue
    s = P[b].dropna(); c = pc.get(b, 'EUR')
    if wf and c not in ('EUR', '') and c in FX: s = s / FX[c].reindex(s.index).ffill().bfill()
    rows[b] = perf(s); lines[b] = s
st.subheader('Desempenho')
st.dataframe(pd.DataFrame(rows).T.style.format('{:+.2%}', na_rep='—'), use_container_width=True)
st.caption('Retorno ponderado pelo tempo, só preço (sem dividendos). Benchmarks convertidos para EUR quando "com variação cambial".')

per = st.radio('Gráfico', ['Máximo', '1A', 'YtD', '1M'], horizontal=True)
ld = I.index[-1]; st0 = {'Máximo': I.index[0], '1A': ld - pd.DateOffset(years=1), 'YtD': pd.Timestamp(ld.year - 1, 12, 31), '1M': ld - pd.DateOffset(months=1)}[per]
ch = pd.DataFrame({k: v[v.index >= st0] / v[v.index >= st0].iloc[0] * 100 for k, v in lines.items() if len(v[v.index >= st0])})
st.line_chart(ch)

st.subheader('Posições')
pos, h = [], {}
for t in T.itertuples():
    o = h.setdefault(t.s, dict(y=t.y, c=t.c, k=t.k, q=0.0, cl=0.0, ce=0.0, br=set())); o['br'].add(t.b)
    f = (FX[t.c].asof(t.d) if t.c != 'EUR' else 1.0); f = t.fx if f != f else f
    if t.sd > 0: o['q'] += t.q; o['cl'] += t.q * t.p; o['ce'] += t.q * t.p / f
    else:
        r = min(1, t.q / o['q']) if o['q'] else 0; o['cl'] *= 1 - r; o['ce'] *= 1 - r; o['q'] -= t.q
for s, o in h.items():
    if o['q'] < 1e-6 or o['y'] not in P: continue
    p = P[o['y']].dropna().iloc[-1]; fn = 1.0 if o['c'] == 'EUR' else FX[o['c']].dropna().iloc[-1]
    v = o['q'] * p / fn; g = v - o['ce']; gx = (o['q'] * p - o['cl']) * o['ce'] / o['cl']
    pos.append({'Símbolo': s, 'Corretora': ', '.join(sorted(o['br'])), 'Tipo': o['k'], 'Qtd': o['q'], 'Preço': p, 'Moeda': o['c'], 'Valor €': v, 'Ganho total €': g, 'Ganho s/ câmbio €': gx, 'Efeito câmbio €': g - gx})
if pos:
    pd_ = pd.DataFrame(pos); st.dataframe(pd_.style.format({'Qtd': '{:.4f}', 'Preço': '{:.2f}', 'Valor €': '{:,.2f}', 'Ganho total €': '{:+,.2f}', 'Ganho s/ câmbio €': '{:+,.2f}', 'Efeito câmbio €': '{:+,.2f}'}), use_container_width=True, hide_index=True)
    a, b, c, d = st.columns(4)
    a.metric('Valor atual', f"{pd_['Valor €'].sum():,.2f} €"); b.metric('Ganho total', f"{pd_['Ganho total €'].sum():+,.2f} €")
    c.metric('Sem câmbio', f"{pd_['Ganho s/ câmbio €'].sum():+,.2f} €"); d.metric('Efeito câmbio', f"{pd_['Efeito câmbio €'].sum():+,.2f} €")

with st.expander('Transações e câmbio de fecho na compra/venda'):
    X = T.copy(); X['Câmbio fecho (moeda por 1 €)'] = [1.0 if c == 'EUR' else (FX[c].asof(d) if c in FX else np.nan) for c, d in zip(X.c, X.d)]
    X['Valor €'] = X.q * X.p / X['Câmbio fecho (moeda por 1 €)'].fillna(X.fx)
    st.dataframe(X.rename(columns=dict(d='Data', b='Corretora', s='Símbolo', q='Qtd', p='Preço', c='Moeda', fx='Câmbio ficheiro')).drop(columns=['n', 'k', 'y']).assign(Lado=X.sd.map({1: 'Compra', -1: 'Venda'})).drop(columns='sd').iloc[::-1], hide_index=True, use_container_width=True)
