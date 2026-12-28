"""Gold Watch engine. Runs on its own every 15 minutes, uses no Claude and no paid AI.
Reads prices, free news feeds and the economic calendar, runs a small model trained on gold, writes site/data.json."""
import os,sys,json,math,re,html,time,hashlib,datetime as dt,urllib.request,urllib.parse,xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from core import *
import ai
HERE=os.path.dirname(os.path.abspath(__file__));KEY=os.environ.get('TWELVE_DATA_KEY','');SITE=os.environ.get('SITE_URL','').rstrip('/')
NOW=dt.datetime.now(UTC);iso=lambda t:t.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ');M=json.load(open(HERE+'/model.json'));LOG=[]
def get(u,t=25):
    return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (GoldWatch personal monitor)'}),timeout=t).read()
def td(path,**q):
    j=json.loads(get('https://api.twelvedata.com/'+path+'?'+urllib.parse.urlencode({**q,'apikey':KEY})))
    if j.get('status')=='error': raise RuntimeError('Twelve Data: '+str(j.get('message'))[:120].replace(KEY,'***') if KEY else 'no key')
    return j
def series(k,n):
    v=td('time_series',symbol='XAU/USD',interval=k,outputsize=n,timezone='Australia/Sydney')['values']
    return clean([[x['datetime'],x['open'],x['high'],x['low'],x['close']] for x in v],k=='1day')
def merge(a,b,n=500):
    m={x[0]:x for x in a};m.update({x[0]:x for x in b});return [m[k] for k in sorted(m)][-n:]
def prob(m,x):
    z=[(a-u)/s*w for a,u,s,w in zip(x,m['mu'],m['sd'],m['w'])];return 1/(1+math.exp(-(sum(z)+m['b']))),z
# ---------- news ----------
FEEDS=[('gold price OR XAUUSD OR bullion',None),('Federal Reserve rate OR FOMC OR Warsh',None),('US dollar index OR Treasury yields',None),('US inflation OR CPI OR PCE OR payrolls OR jobless claims',None),('Iran OR Hormuz OR Israel OR Ukraine strike OR ceasefire',None),('central bank gold reserves',None)]
JUNK=re.compile(r'\b(carat|karat|jewell?er|(18|20|22|24)\s?-?k|gold rate|silver rate|rate today|medal|stocking|coin|necklace|sovereign|per gram|tola|penny stock|ETF review|drill|assay|mining corp|exploration|bitcoin|crypto|loans?|nbfcs?|undervalued|nyse|nasdaq:|gold fields|syp|iqd|egp|baghdad|erbil|syria|egypt|vietnam|nepal|dhaka|visit|losses of the armed forces|football|olympic|medallist)\b',re.I)
KEEP=re.compile(r'\b(gold|xau|bullion|fed|fomc|warsh|powell|treasur|yield|dollar|dxy|inflation|cpi|pce|payroll|jobless|jobs report|rate (hike|cut)|iran|hormuz|israel|ukraine|russia|china|ceasefire|central bank|oil|tariff)',re.I)
UP=r'(rise|rises|rising|rose|jump|jumps|jumped|surge|surges|surged|climb|climbs|climbed|gain|gains|higher|strengthen|strengthens|strong|stronger|hot|hotter|accelerat\w*|rall\w+|soar\w*|above)'
DN=r'(fall|falls|falling|fell|drop|drops|dropped|slip|slips|slipped|slide|slides|ease|eases|eased|lower|weaken|weakens|weak|weaker|cool|cools|cooler|cooled|slow|slows|slowed|declin\w*|below|retreat\w*|tumble\w*)'
TR=r'(cease-?fire|truce|peace (deal|talks|plan))'
RULES=[(TR+r'.{0,60}\b(end|ends|ended|ending|expir\w*|collaps\w*|broke\w*|violat\w*|fail\w*|over|without extension|no excuse|reject\w*)\b','War','up',3,'The truce is failing, so war risk is back, which supports safe-haven demand.'),
(r'\b(no|not|without|reject\w*|violat\w*|accuse\w*|end|ends|ended|after|refus\w*|rule\w* out|doubt\w*|before)\b.{0,70}'+TR,'War','up',3,'There is no working truce, so war risk keeps supporting gold.'),
(r'(no more|fewer|rule out|unlikely|pause|end of|delay)\W+(\w+\W+){0,4}(hike|tighten)','Fed','up',4,'Fewer hikes would lower yields, which helps gold.'),
(r'(no|fewer|rule out|unlikely|delay\w*|push\w* back)\W+(\w+\W+){0,4}(rate )?cuts?\b','Fed','down',4,'Fewer cuts keep yields high, which weighs on gold.'),
(r'(rate hikes?|hike (rates|bets|odds|risk)|raises? (interest )?rates|hawkish|tighten\w*|higher for longer)','Fed','down',4,'Higher rates lift yields and the dollar, which weighs on gold.'),
(r'(rate cuts?|cuts? (interest )?rates|dovish|easing cycle)','Fed','up',4,'Lower rates make gold more attractive.'),
(r'(ceasefire|cease-fire|truce|peace (deal|talks|plan)|de-escalat\w*)','War','down',3,'Less fear can reduce safe-haven demand.'),
(r'\b(airstrikes?|air strikes?|missiles?|attacks?|attacked|invasion|drones?|escalat\w*|bomb\w*|war widens|strikes? on)\b','War','up',3,'War risk supports safe-haven demand, often for hours to a few days.'),
(r'central banks?.{0,40}(buy|bought|purchas|add|reserves)|gold reserves','Gold','up',3,'Central bank buying is slow but steady support.'),
(r'(cpi|pce|inflation)\b.{0,50}'+UP,'Data','down',4,'Hot inflation supports more Fed hikes.'),(r'(cpi|pce|inflation)\b.{0,50}'+DN,'Data','up',4,'Cooler inflation reduces the need for hikes.'),
(r'(payrolls?|jobs report|hiring|employment)\b.{0,50}'+UP,'Data','down',4,'A strong job market lets the Fed stay tough.'),(r'(payrolls?|jobs report|hiring|employment)\b.{0,50}'+DN,'Data','up',4,'A weak job market makes hikes less likely.'),
(r'jobless claims\b.{0,40}'+UP,'Data','up',3,'More claims point to a weaker economy.'),(r'jobless claims\b.{0,40}'+DN,'Data','down',3,'Fewer claims point to a strong economy.'),
(r'(dollar|dxy|greenback)\b.{0,40}'+UP,'Dollar','down',3,'A stronger dollar usually weighs on gold.'),(r'(dollar|dxy|greenback)\b.{0,40}'+DN,'Dollar','up',3,'A softer dollar usually helps gold.'),
(r'yields?\b.{0,40}'+UP,'Dollar','down',3,'Higher yields weigh on gold, which pays nothing.'),(r'yields?\b.{0,40}'+DN,'Dollar','up',3,'Lower yields help gold.'),
(r'\b(crude|oil|brent)\b.{0,40}'+UP,'Oil','flat',2,'Mixed: more war fear, but also more inflation.'),(r'\b(crude|oil|brent)\b.{0,40}'+DN,'Oil','flat',2,'Mixed: less inflation, but also less fear.')]
def judge(t,src=''):
    if src=='fed': return dict(cat='Speech',dir='flat',impact=3,why='Fed speech. The tone on inflation and rates decides the effect.')
    s=re.sub(r'\bUS\b|\bU\.S\.','US',t)
    if re.search(r'\b(gold|xau|bullion)\b.{0,60}('+UP+'|'+DN+')',s,re.I) and not re.search(r'central bank|reserves',s,re.I): return dict(cat='Gold',dir='flat',impact=2,why='Describes a move that already happened, so it is not a signal.')
    if re.search(r'gold reserves|central banks?',s,re.I) and re.search(r'\b(fall|falls|fell|declin\w*|drop\w*|sell|sells|selling|sold)\b',s,re.I) and not re.search(r'\b(buy|buys|buying|bought|purchas\w*)\b',s,re.I): return dict(cat='Gold',dir='flat',impact=2,why='Reserves moved, but this does not show steady buying.')
    if re.search(r'\b(boj|bank of japan|ecb|boe|bank of england|rba|rbi|rbnz|snb)\b',s,re.I) and not re.search(r'\b(fed|fomc|federal reserve|gold)\b',s,re.I): return dict(cat='Other',dir='flat',impact=1,why='Another central bank, with little direct effect on gold.')
    if re.search(r'voting (roster|rights|members?)|dovish (rate )?hike|hawkish (rate )?cut',s,re.I): return dict(cat='Fed',dir='flat',impact=3,why='Mixed message on rates, so no clear direction.')
    for r,c,d,i,w in RULES:
        if re.search(r,s,re.I):
            if c=='War' and re.search(r'ukrain|russia|kyiv|moscow',s,re.I) and not re.search(r'iran|hormuz|israel|gulf|nato|nuclear',s,re.I): i=2
            return dict(cat=c,dir=d,impact=i,why=w)
    return dict(cat='Other',dir='flat',impact=1,why='No clear effect on gold.')
def toks(t): return {w for w in re.findall(r'[a-z0-9]{3,}',t.lower()) if w not in('the','and','for','with','after','from','that','this')}
def rss(raw):
    for it in ET.fromstring(raw).iter('item'):
        g=lambda k:(it.findtext(k) or '').strip()
        try: t=parsedate_to_datetime(g('pubDate'))
        except Exception: continue
        if t.tzinfo is None: t=t.replace(tzinfo=UTC)
        yield html.unescape(g('title')),g('link'),t
MAYBE=[];DONE=set()
ME=r'iran|tehran|hormuz|israel|gaza|lebanon|hezbollah|houthi|yemen|red sea|gulf|qatar|saudi|iraq|middle east|west asia'
UK=r'ukrain|russia|kyiv|kiev|moscow|putin|zelensk'
def calm(n):
    """Which war matters. The Middle East moves gold through oil and fear. Ukraine is old news for gold, so it is shown as neutral
    and left out of the balance, unless NATO or nuclear weapons are involved."""
    if n['cat'] in('War','Middle East','Ukraine'):
        t=n['title']
        if re.search(ME,t,re.I): n['cat']='Middle East'
        elif re.search(UK,t,re.I):
            n['cat']='Ukraine'
            if re.search(r'\bnato\b|nuclear',t,re.I): n['impact']=min(n['impact'],3)
            else: n.update(dir='flat',impact=2,why='Gold is used to this war, so it is not moving price much now.')
    # the language model likes big scores, so every topic has a ceiling
    t=n['title'];big=re.search(r'strike|missile|hormuz|nuclear|tanker|oil|ceasefire|cease-fire|truce|\bwar\b|talks|deal|invasion|attack',t,re.I) and not re.search('hostage',t,re.I)
    now=re.search(r'\b(raises|raised|cuts|cut|hikes|hiked|holds|held|emergency)\b.{0,30}\brates?\b',t,re.I)
    cap={'Middle East':4 if big else 2,'War':2,'Dollar':3,'Gold':3,'Oil':2,'Other':2,'Fed':5 if now else 4,'Data':4}.get(n['cat'],3 if n['cat']=='Ukraine' else 4)
    n['impact']=min(n['impact'],cap)
    if n['cat'] in('Gold','Dollar') and judge(t)['why'].startswith('Describes a move'): n.update(judge(t))
    elif n['cat']=='Gold' and re.search(r'\b(gold|bullion)\b.{0,40}\b(plunge|crash|slump|sink|surge|soar|tumbl|record|down|up)\w*',t,re.I) and not re.search('central bank|reserves|demand',t,re.I): n.update(dir='flat',impact=2,why='Describes a move that already happened, so it is not a signal.')
    return n
WT={'Fed':8,'Data':8,'Middle East':6,'Dollar':5,'Gold':2,'War':1}
def news(old):
    got=[]
    slot=NOW.minute//15%2
    for i,(q,_) in enumerate(FEEDS):
        if old and i%2!=slot: continue
        if got: time.sleep(3)
        try:
            for t,u,ts in rss(get('https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':q+' when:1d','hl':'en-US','gl':'US','ceid':'US:en'}))): got.append((t,u,ts,''))
        except Exception as e: LOG.append('news feed: '+str(e)[:80])
    try:
        for t,u,ts in rss(get('https://www.federalreserve.gov/feeds/speeches.xml')): got.append(('Fed speech: '+t,u,ts,'fed'))
    except Exception as e: LOG.append('fed feed: '+str(e)[:80])
    items=[n for n in old if (NOW-dt.datetime.fromisoformat(n['ts'].replace('Z','+00:00'))).total_seconds()<4*86400 and (n['cat']=='Speech' or (not JUNK.search(n['title']) and KEEP.search(n['title'])))]
    for n in items:
        if n['cat']!='Speech' and not n.get('ai'): n.update(judge(n['title']))
    seen=[toks(n['title']) for n in items]
    for t,u,ts,s in sorted(got,key=lambda x:x[2],reverse=True):
        src=''
        if not s and ' - ' in t: t,src=t.rsplit(' - ',1)
        if ts>NOW+dt.timedelta(minutes=10) or (NOW-ts).days>=(7 if s else 2) or not u.startswith('https://') or JUNK.search(t) or (not s and not KEEP.search(t)): continue
        k=toks(t)
        if any(len(k&o)/max(1,len(k|o))>.4 for o in seen): continue
        j=judge(t,s)
        if hashlib.md5(u.encode()).hexdigest()[:10] in DONE: continue
        seen.append(k);items.append(dict(id=hashlib.md5(u.encode()).hexdigest()[:10],ts=iso(ts),title=t[:180],src=src or 'Federal Reserve',url=u,seen=iso(NOW),**j))
    out=[];cnt={}
    for n in sorted(items,key=lambda n:n['ts'],reverse=True):
        calm(n);k=n['cat'];cnt[k]=cnt.get(k,0)+1
        if n['cat']=='Other' and not n.get('ai'): MAYBE.append(n)
        if n['impact']>=2 and cnt[k]<={'Ukraine':1,'Middle East':8,'War':3,'Gold':8,'Speech':5}.get(k,12): out.append(n)
    return out[:60]
def topics(N):
    """net push per topic over the last 36 hours; newer and bigger headlines count more, and each topic has a ceiling"""
    c={}
    for n in N:
        h=(NOW-dt.datetime.fromisoformat(n['ts'].replace('Z','+00:00'))).total_seconds()/3600
        if h<36 and n['dir']!='flat': c[n['cat']]=c.get(n['cat'],0)+(1 if n['dir']=='up' else -1)*n['impact']*math.exp(-h/12)
    return {t:round(max(-WT.get(t,3),min(WT.get(t,3),v)),1) for t,v in c.items()}
def lean(N): return round(sum(topics(N).values()),1)
# ---------- calendar ----------
WHY=[('FOMC|Federal Funds|Fed Chair|Minutes','Tough talk on inflation would hurt gold, a softer tone would help it.'),('CPI|PCE|PPI','A hot number hurts gold, a cool one helps.'),('Non-Farm|Employment|ADP|JOLTS','Strong jobs hurt gold, weak jobs help.'),('Unemployment Claims','More claims than expected can help gold.'),('ISM|PMI|Retail|GDP|Confidence|Sentiment','Strong data lifts the dollar and can hurt gold.')]
def calendar(old):
    try:
        E=[]
        J=json.loads(get('https://nfs.faireconomy.media/ff_calendar_thisweek.json'))
        for e in J:
            if e.get('country')!='USD' or e.get('impact') not in('High','Medium'): continue
            t=dt.datetime.fromisoformat(e['date']);w=next((w for r,w in WHY if re.search(r,e['title'],re.I)),'Can move the dollar, and gold with it.')
            E.append(dict(at=iso(t),name=e['title'],impact=5 if e['impact']=='High' else 3,why=w,forecast=e.get('forecast') or '',previous=e.get('previous') or ''))
        E+= [o for o in old if o['at'] not in {x['at'] for x in E}]
    except Exception as e: LOG.append('calendar: '+str(e)[:80]);E=old
    return sorted([e for e in E if e['at']>iso(NOW-dt.timedelta(hours=2))],key=lambda e:e['at'])[:25]
# ---------- levels ----------
PH={'touch':('tested several times and still standing','not tested yet'),'log_age':('an older level','a very fresh level'),'impulse':('price left it with force','price left it slowly'),'width':('a wide zone','a thin line, easy to pierce'),'speed':('price is coming in fast','price is coming in slowly'),'trend50':('it sits with the short trend','it sits against the short trend'),'trend200':('it sits with the big trend','it sits against the big trend'),'slope':('the average slopes in its favour','the average slopes against it'),'rsi':('momentum is on its side','momentum is against it'),'vol':('volatility is high','volatility is low'),'stretch':('price would be stretched there','price would not be stretched there'),'z':('a real supply or demand zone','only a swing point'),'side':('support held a bit more than resistance','resistance held a bit less than support'),'day':('a daily level','a 4-hour level')}
def reasons(z,x,m):
    o=sorted(range(len(z)),key=lambda i:-abs(z[i]))[:3];R=[]
    for i in o:
        n=F[i]
        if n in PH and abs(z[i])>.04: R.append(('+' if z[i]>0 else '-')+' '+PH[n][0 if (x[i]-m['mu'][i])>0 else 1])
    return R[:2]
def levels(B,day,p,lim,tf='H4 '):
    c=Ctx(B);n=len(B);out=[]
    for l in find(B,c.A):
        d=l['d'];away=touch=0;dead=False
        for j in range(l['born']+1,n):
            b=B[j]
            if d*(b[4]-l['far'])<0: dead=True;break
            if not away: away=d*(b[4]-l['near'])>c.A[l['born']]
            elif (b[3]<=l['near'] if d>0 else b[2]>=l['near']): touch+=1;away=0
        if dead or d*(p-l['near'])<0 or abs(p-l['near'])>lim: continue
        x=feats(c,l,n-1,touch+1,0,day);q,z=prob(M['hold'],x);lo,hi=sorted((l['near'],l['far']))
        out.append(dict(away=int(bool(away)),side='support' if d>0 else 'resistance',near=round(l['near'],1),lo=round(lo,1),hi=round(hi,1),t=l['t'],z=l['z'],tf='D' if day else tf.strip(),kind=('Daily ' if day else tf)+(('demand' if d>0 else 'supply') if l['z'] else ('swing low' if d>0 else 'swing high')),hold=round(min(.45,max(.18,q))*100),touch=touch,why=[w for w in reasons(z,x,M['hold']) if tf=='H4 ' or '4-hour' not in w]))
    return out
def pick(L,p,gap,k=4):
    R=[]
    for s in('resistance','support'):
        o=[]
        for l in sorted((l for l in L if l['side']==s),key=lambda l:(abs(p-l['near']),-(l['hi']-l['lo']))):
            if len(o)<k and all(abs(l['near']-q['near'])>gap for q in o): o.append(l)
        R+=o[::-1] if s=='resistance' else o
    return R
SEEN={1:(227,53),-1:(272,44),0:(264,41)}
def ideas(B,L,p,v,aD,old):
    """Areas where selling or buying could show up: 1-hour supply and demand. Each one is followed until it wins, loses or expires.
    Same rules as the test on 2023-2026: touch, then a 1-hour candle closing back out within three candles, stop behind the zone, target 1R."""
    done=[b for b in B if b[0]+3600<=NOW.timestamp()];A=dict(zip([b[0] for b in B],atr(B)));keep=[]
    for q in old:
        if q['state'] in('waiting','touched','confirmed'):
            s=dict(q,state='waiting');d=1 if q['side']=='buy' else -1;far=q['lo'] if d>0 else q['hi'];near=q['hi'] if d>0 else q['lo'];tch=None;ext=near
            for b in done:
                if b[0]<q['made']: continue
                a=A[b[0]]
                if s['state'] in('waiting','touched'):
                    if tch is None and not(b[3]<=near if d>0 else b[2]>=near): continue
                    if tch is None: tch=0;s.update(state='touched',touchAt=b[0])
                    tch+=1;ext=min(ext,b[3]) if d>0 else max(ext,b[2])
                    if d*(b[4]-far)<0: s.update(state='broken',endAt=b[0]);break
                    if d*(b[4]-near)>0 and d*(b[4]-b[1])>0:
                        st=(min(ext,far) if d>0 else max(ext,far))-d*.1*a;s.update(state='confirmed',okAt=b[0],entry=round(b[4],1),stop=round(st,1),target=round(2*b[4]-st,1));s.pop('fill',None);s.pop('small',None)
                        if s.get('trend',0)<=0:
                            # against the trend: small target only, entry on a pullback to half of the bounce, stop at most 15 dollars (207 cases 2025-26: 41% hit, +0.14R)
                            e=(b[4]+ext)/2;w=min(15,max(5,abs(e-ext)+1));s.update(small=1,wait=0,entry=round(e,1),stop=round(e-d*w,1),target=round(e+d*15,1))
                    elif tch>=3: s.update(state='expired',endAt=b[0]);break
                elif s.get('small') and not s.get('fill') and not(b[3]<=s['entry'] if d>0 else b[2]>=s['entry']):
                    s['wait']+=1
                    if s['wait']>=8: s.update(state='expired',endAt=b[0]);break
                elif (b[3]<=s['stop'] if d>0 else b[2]>=s['stop']): s.update(state='lost',endAt=b[0]);break
                elif s.get('small') and not s.get('fill'): s['fill']=b[0]
                elif (b[2]>=s['target'] if d>0 else b[3]<=s['target']): s.update(state='won',endAt=b[0]);break
            q=s
        keep.append(q)
    live=[q for q in keep if q['state'] in('touched','confirmed')];past=[q for q in keep if q['state'] in('won','lost','broken','expired')];new=[]
    for side,d in(('sell',-1),('buy',1)):
        o=[q for q in live if q['side']==side]
        for l in sorted((l for l in L if l['z'] and l['away'] and l['side']==('support' if d>0 else 'resistance') and abs(p-l['near'])<1.5*aD),key=lambda l:abs(p-l['near'])/aD*10-l['hold']):
            if len(o)>=2: break
            if any(l['lo']<=q['hi'] and l['hi']>=q['lo'] for q in o) or any(q['id']==f"{side}{l['t']}" for q in past): continue
            w=next((q for q in keep if q['id']==f"{side}{l['t']}"),None)
            o.append(dict(id=f"{side}{l['t']}",side=side,lo=l['lo'],hi=l['hi'],t=l['t'],hold=l['hold'],trend=d*v,state='waiting',made=w['made'] if w else int(NOW.timestamp())//3600*3600))
        new+=[dict(q,trend=d*v) if q['state']=='waiting' else q for q in o]
    for q in new: q['seen']=SEEN[q['trend']]
    return new+sorted(past,key=lambda q:-q.get('endAt',0))[:20]
def trend(B):
    a,b,x=ema(B,50)[-1],ema(B,200)[-1],B[-1][4];return 'Up' if x>a>b else 'Down' if x<a<b else 'Mixed'
ODDS={'Up':{'hot':[31,44,25,734],'calm':[31,45,24,1911],'cold':[38,38,24,136]},'Down':{'hot':[34,37,29,65],'calm':[24,51,25,741],'cold':[32,44,24,207]},'Mixed':{'hot':[25,50,25,210],'calm':[27,49,24,1321],'cold':[25,52,23,369]}}
fm=lambda v:f'{math.floor(v+.5):,}'
# ---------- trade call ----------
def states(B,secs):
    """trend of every closed candle: 1 up, -1 down, 0 mixed, with the time from which it was known"""
    a,b=ema(B,50),ema(B,200)
    return [(x[0]+secs,(1 if x[4]>p>q else -1 if x[4]<p<q else 0) if i>=200 else None) for i,(x,p,q) in enumerate(zip(B,a,b))]
def known(S,t):
    r=None
    for u,v in S:
        if u>t: break
        r=v
    return r
def tradecall(C,p,W=5):
    """Buy or sell only when the daily and 4-hour trend agree and a 1-hour candle closes beyond the last 1-hour swing.
    Stop behind the move, targets 1R and 2R. Tested on 2023-2026: 254 calls, 57% reached 1R, 44% reached 2R. After three stopped calls in a row the next ones averaged +0.13R against +0.40R
    otherwise, so calls go on hold until one works again. No calls while the 4-hour structure is a range or points the other way: calls that pass both checks (78) reached 1R 68%, 2R 55%. Similar rules lost money in sideways years."""
    now=NOW.timestamp();X=[b for b in C.get('1h') or [] if b[0]+3600<=now+30];n=len(X)
    if n<100: return None
    A=atr(X);SD,SH4=states(C['1day'],86400),states(C['4h'],14400);T=lambda t:(known(SD,t),known(SH4,t))
    hi=[i for i in range(W,n-W) if X[i][2]==max(x[2] for x in X[i-W:i+W+1])];lo=[i for i in range(W,n-W) if X[i][3]==min(x[3] for x in X[i-W:i+W+1])]
    def setup(i,d):
        """last swing that was confirmed before candle i, and whether its level is still unbroken"""
        Q=[q for q in (hi if d>0 else lo) if q<=i-W-1]
        if not Q: return None
        s=Q[-1];lv=X[s][2 if d>0 else 3];fresh=all(d*(x[4]-lv)<=0 for x in X[s:i]);seg=X[s:i+1]
        return lv,fresh,min(x[3] for x in seg) if d>0 else max(x[2] for x in seg)
    HC=[b for b in C['4h'] if b[0]+14400<=now+30]
    def clear(t,d):
        Q=[b for b in HC if b[0]+14400<=t][-120:];return len(Q)>20 and structure(Q)[0].startswith('higher highs' if d>0 else 'lower highs')
    G=[]
    for i in range(60,n):
        t=X[i][0]+3600;a,b=T(t)
        if a is None or b is None or not a or a!=b: continue
        d=a;q=setup(i,d)
        if not q or not q[1] or not d*(X[i][4]-q[0])>0: continue
        st=q[2]-d*.1*A[i];w=abs(X[i][4]-st)
        if not .5*A[i]<=w<=4*A[i]: continue
        e=X[i][4];g=dict(t=t,side='buy' if d>0 else 'sell',level=round(q[0],1),entry=round(e,1),stop=round(st,1),t1=round(e+d*w,1),t2=round(e+2*d*w,1),risk=round(w,1),hit1=0,state='open')
        for x in X[i+1:]:
            if (x[3]<=st if d>0 else x[2]>=st): g.update(state='stopped',end=x[0]+3600);break
            if (x[2]>=e+d*w if d>0 else x[3]<=e-w): g['hit1']=1
            if (x[2]>=e+2*w if d>0 else x[3]<=e-2*w): g.update(state='target',end=x[0]+3600);break
        prev=[x for x in G if x['state']!='open' and x['end']<=t][-3:];g['held']=int(len(prev)==3 and all(x['state']=='stopped' for x in prev) or not clear(t,d));G.append(g)
    a,b=T(now);d=a if a and a==b else 0;nx=None
    if d:
        q=setup(n,d)
        if q and q[1]:
            st=q[2]-d*.1*A[-1];w=abs(q[0]-st);nx=dict(side='buy' if d>0 else 'sell',level=round(q[0],1),stop=round(st,1),risk=round(w,1),ok=int(.5*A[-1]<=w<=4*A[-1]))
    done=sorted((g for g in G if g['state']!='open'),key=lambda g:g['end']);op=[g for g in G if g['state']=='open' and not g['held']];hold=len(done)>=3 and all(g['state']=='stopped' for g in done[-3:])
    ok=bool(d) and clear(now,d);give=[g for g in done if not g['held']];streak=0
    for g in done[::-1]:
        if g['state']!='stopped': break
        streak+=1
    return dict(mode='trend' if ok else 'range',hold=int(hold),streak=streak,trend=[a or 0,b or 0],open=op[-1] if op else None,next=nx,past=give[-8:][::-1],rec=dict(since=G[0]['t'] if G else None,win=sum(g['state']=='target' for g in give),lose=sum(g['state']=='stopped' for g in give)))
def keylevels(C,D,H,h1,p,aD,aH):
    """at most three clean levels on each side, near price, with one word for strength"""
    L=levels(D,1,p,2.5*aD)+levels(H,0,p,2.5*aD)+(levels(h1,0,p,2.5*aD,'H1 ') if C.get('1h') else []);now=NOW.timestamp();R=[]
    for s in('resistance','support'):
        o=[]
        for l in sorted((l for l in L if l['side']==s and now-l['t']<180*86400),key=lambda l:(-l['hold'],abs(p-l['near']))):
            if all(abs(l['near']-q['near'])>.6*aH and not(l['lo']<=q['hi'] and l['hi']>=q['lo']) for q in o): o.append(l)
        near=sorted(o,key=lambda l:abs(p-l['near']))[:3]
        R+=[dict(side=s,lo=l['lo'],hi=l['hi'],near=l['near'],tf={'D':'Daily'}.get(l['tf'],l['tf']),zone=l['z'],days=int((now-l['t'])/86400),strength='Strong' if l['hold']>=40 else 'Medium' if l['hold']>=30 else 'Weak') for l in near]
    return R
def structure(B,W=3):
    n=len(B);hi=[B[i][2] for i in range(W,n-W) if B[i][2]==max(x[2] for x in B[i-W:i+W+1])][-2:];lo=[B[i][3] for i in range(W,n-W) if B[i][3]==min(x[3] for x in B[i-W:i+W+1])][-2:]
    if len(hi)<2 or len(lo)<2: return 'unclear',hi,lo
    a,b=hi[1]>hi[0],lo[1]>lo[0]
    return 'higher highs and higher lows' if a and b else 'lower highs and lower lows' if not a and not b else 'a tightening range' if b else 'a widening range',hi,lo
def today(C):
    t=NOW-dt.timedelta(hours=22);s=dt.datetime(t.year,t.month,t.day,22,tzinfo=UTC).timestamp();X=[b for b in C.get('15min') or C.get('1h') or [] if b[0]>=s]
    return (max(b[2] for b in X),min(b[3] for b in X)) if X else None
def analyse(C,N,E,bk,old=()):
    D,H,h1=C['1day'][-400:],C['4h'][-400:],(C.get('1h') or C['4h'])[-500:];p=max((C[k][-1] for k in('4h','1h','15min') if C.get(k)),key=lambda b:b[0])[4]
    aD,aH=atr(D)[-1],atr(H)[-1];T={k:trend({'1day':D,'4h':H}.get(k,C[k])) for k in('1day','4h','1h') if len(C.get(k) or [])>60};v={'Up':1,'Down':-1,'Mixed':0}
    d,h,o=v[T['1day']],v[T['4h']],v.get(T.get('1h'),0);sp=(H[-1][4]-H[-7][4])/aH;fast=abs(sp)>2.5;nl=lean(N)
    sc=2*d+h+.5*o+(.5 if nl>6 else -.5 if nl<-6 else 0);bias='bullish' if sc>=1.5 else 'bearish' if sc<=-1.5 else 'range'
    L=pick(levels(D,1,p,6*aD)+levels(H,0,p,6*aD),p,.5*aH);l1=levels(h1,0,p,2*aD,'H1 ') if C.get('1h') else [];L1=[l for l in pick(l1,p,.35*aH,3) if all(abs(l['near']-q['near'])>.2*aH for q in L)];I=ideas(h1,l1,p,h,aD,old) if C.get('1h') else [];S=[l for l in L if l['side']=='support'];R=[l for l in L if l['side']=='resistance'][::-1]
    big,_=prob(M['big'],dirfeats(Ctx(D),len(D)-1));m5=(D[-1][4]-D[-6][4])/aD;st='hot' if m5>1.5 else 'cold' if m5<-1.5 else 'calm';od=ODDS[T['1day']][st]
    head={(-1,-1):'Sellers control the daily and 4-hour trend',(1,1):'Buyers control the daily and 4-hour trend',(-1,0):'The big trend is down, price is pausing',(-1,1):'The big trend is down, this is only a bounce so far',(1,0):'The big trend is up, price is pausing',(1,-1):'The big trend is up, this is a pullback so far',(0,1):'No clear daily trend, short-term buyers lead',(0,-1):'No clear daily trend, short-term sellers lead',(0,0):'No clear trend, price is moving between levels'}[(d,h)]
    s=[]
    if S: s.append(f"Nearest support is {fm(S[0]['near'])}, with a {S[0]['hold']}% chance to hold.")
    if R: s.append(f"Nearest resistance is {fm(R[0]['near'])}, with {R[0]['hold']}%.")
    for nm,g in(('resistance',[l for l in l1 if l['side']=='resistance']),('support',[l for l in l1 if l['side']=='support'])):
        if g: q=min(g,key=lambda l:abs(p-l['near']));s.append(f"On the 1-hour chart the nearest {nm} is {fm(q['near'])} ({q['hold']}%).")
    if fast: s.append('Price is '+('falling' if sp<0 else 'rising')+' fast, so the next level in its path is more likely to break.')
    s.append('A bigger day than usual looks '+('likely' if big>.58 else 'unlikely' if big<.42 else 'about even')+f' ({round(big*100)}%).')
    s.append('News over the last day leans '+('in favour of gold.' if nl>3 else 'against gold.' if nl<-3 else 'neither way.'))
    nx=next((e for e in E if e['impact']>=5 and e['at']>iso(NOW)),None);X=[]
    if R: X.append((f"A 4-hour candle closes above {fm(R[0]['hi'])}",f"Next resistance is {fm(R[1]['near'])}, {R[1]['hold']}% to hold." if len(R)>1 else 'No nearby resistance is left on the chart.'))
    if S: X.append((f"A 4-hour candle closes below {fm(S[0]['lo'])}",f"Next support is {fm(S[1]['near'])}, {S[1]['hold']}% to hold." if len(S)>1 else 'No nearby support is left on the chart.'))
    if S and R: X.append((f"Price stays between {fm(S[0]['near'])} and {fm(R[0]['near'])}",f"It is a ${fm(R[0]['near']-S[0]['near'])} range, about {(R[0]['near']-S[0]['near'])/aD:.1f} normal days wide."))
    if nx: X.append((nx['name']+' comes out',nx['why']))
    P=[('Daily trend',T['1day'],d),('4-hour trend',T['4h'],h),('1-hour trend',T.get('1h','Mixed'),o),('Speed',f'{abs(sp):.1f} times the normal 4-hour range over the last day',(1 if sp>1 else -1 if sp<-1 else 0)),('News balance',f'{nl:+.0f} (above +3 helps gold, below -3 hurts it)',(1 if nl>3 else -1 if nl<-3 else 0))]
    for t,q in sorted(topics(N).items(),key=lambda x:-abs(x[1]))[:4]:
        if abs(q)>=1.5: P.append(('News: '+t,('Pushing gold '+('up' if q>0 else 'down'))+f', strength {abs(q):.0f} of {WT.get(t,3)}.',1 if q>0 else -1))
    for k,nm,sg,g in(('UUP','US dollar fund',-1,'A rising dollar usually hurts gold.'),('TLT','US bond fund',1,'Falling bonds mean higher yields, which hurt gold.')):
        if k in bk: q=bk[k];P.append((nm,f'{q:+.2f}% last session. {g}',(sg if q>.15 else -sg if q<-.15 else 0)))
    st4=structure(H[-120:]);dy=today(C)
    return dict(call=tradecall(C,p),keys=keylevels(C,D,H,h1,p,aD,aH),struct=st4[0],swings=[round(x,1) for x in st4[1]+st4[2]],rsi=round(rsi(H)[-1]),week=round(p-D[-6][4],1),avg200=round(ema(D,200)[-1],1),day=[round(x,1) for x in dy] if dy else None,topics=topics(N),price=round(p,2),prev=D[-2][4],atrD=round(aD,1),trend=T,bias=bias,agree=d==h and d!=0,fast=fast,speed=round(sp,2),headline=head,summary=' '.join(s),big=round(big*100),odds=od,rangeUsd=round(aD*.35),levels=L,levels1=L1,ideas=I,scenarios=X,points=P,lean=nl)
def side3(A,s): return sorted((k for k in A['keys'] if k['side']==s),key=lambda k:abs(k['near']-A['price']))
def callline(A):
    c=A['call']
    if not c: return 'There is no trade call yet.'
    if c['open']:
        g=c['open'];return f"A {g['side']} call is open from {fm(g['entry'])}, stop {fm(g['stop'])}, targets {fm(g['t1'])} and {fm(g['t2'])}."
    if c.get('mode')=='range': return 'No trade signal, because the market is in a range. Read the edges of the range instead of picking a direction.'
    if c['hold']: return f"Trade calls are on hold, because the last {c['streak']} were stopped out. The market is not following through."
    if c['next']: g=c['next'];return f"No trade is open. The next {g['side']} call needs a 1-hour close {'above' if g['side']=='buy' else 'below'} {fm(g['level'])}."
    return 'No trade call, because the daily and 4-hour trends do not agree.' if not(c['trend'][0] and c['trend'][0]==c['trend'][1]) else 'No trade call, the market first has to build a new 1-hour swing.'
TOPIC={'Fed':'the Fed','Data':'US data','Middle East':'the Middle East','Dollar':'the dollar and yields','Gold':'gold demand','War':'other conflicts','Oil':'oil'}
def plain(A,E=()):
    R,S=side3(A,'resistance'),side3(A,'support');tp=sorted(((t,v) for t,v in A['topics'].items() if abs(v)>=1.5),key=lambda x:-abs(x[1]));dn=[TOPIC.get(t,t) for t,v in tp if v<0][:2];up=[TOPIC.get(t,t) for t,v in tp if v>0][:2]
    nx=next((e for e in E if e['impact']>=4 and e['at']>iso(NOW)),None) or next((e for e in E if e['at']>iso(NOW)),None)
    o=dict(headline=A['headline'],view=f"The daily trend is {A['trend']['1day'].lower()} and the 4-hour trend is {A['trend']['4h'].lower()}. The 4-hour chart shows {A['struct']}."+(f" Price is between support at {fm(S[0]['near'])} and resistance at {fm(R[0]['near'])}." if R and S else ''))
    o['drivers']=(f"News on {' and '.join(dn)} is weighing on gold." if dn else 'No news topic is clearly weighing on gold.')+(f" News on {' and '.join(up)} is giving it support." if up else '')
    o['up']=(f"A 4-hour close above {fm(R[0]['hi'])} would strengthen buyers"+(f", with {fm(R[1]['near'])} as the next resistance." if len(R)>1 else '.')) if R else 'There is no clear resistance above price nearby.'
    o['down']=(f"A 4-hour close below {fm(S[0]['lo'])} would strengthen sellers"+(f", with {fm(S[1]['near'])} as the next support." if len(S)>1 else '.')) if S else 'There is no clear support below price nearby.'
    o['watch']=f"{nx['name']}. {nx['why']}" if nx else 'No big US event is scheduled right now.'
    return o
def facts(A,N,E):
    R,S=side3(A,'resistance'),side3(A,'support');ch=A['price']-A['prev']
    F=[f"Gold price now: {fm(A['price'])}. Today {'up' if ch>=0 else 'down'} {fm(abs(ch))} dollars. Over the last week {'up' if A['week']>=0 else 'down'} {fm(abs(A['week']))} dollars. Market is "+('closed.' if closed(NOW) else 'open.'),
     f"Overall bias: {A['bias']}. {A['headline']}. Trends: daily {A['trend']['1day']}, 4-hour {A['trend']['4h']}, 1-hour {A['trend'].get('1h','Mixed')}.",
     f"4-hour structure: {A['struct']}. Momentum (4-hour RSI): {A['rsi']}, "+('oversold' if A['rsi']<30 else 'weak' if A['rsi']<45 else 'overbought' if A['rsi']>70 else 'strong' if A['rsi']>55 else 'neutral')+f". Price is {'above' if A['price']>A['avg200'] else 'below'} the 200-day average at {fm(A['avg200'])}.",
     f"A normal day moves about {fm(A['atrD'])} dollars."+(f" Today it moved between {fm(A['day'][1])} and {fm(A['day'][0])}." if A['day'] else '')]
    for nm,g in(('Resistance',R),('Support',S)): F+=[f"{nm} {i+1}: {fm(k['near'])}, {k['strength'].lower()}, {k['tf']} chart." for i,k in enumerate(g)]
    if R: F.append(f"Up case: a 4-hour close above {fm(R[0]['hi'])}"+(f", then next resistance {fm(R[1]['near'])}." if len(R)>1 else '.'))
    if S: F.append(f"Down case: a 4-hour close below {fm(S[0]['lo'])}"+(f", then next support {fm(S[1]['near'])}." if len(S)>1 else '.'))
    F.append(callline(A))
    for t,v in sorted(A['topics'].items(),key=lambda x:-abs(x[1]))[:4]:
        if abs(v)<1.5: continue
        h=[n['title'][:120] for n in N if n['cat']==t and n['dir']==('up' if v>0 else 'down')][:2];F.append(f"News on {TOPIC.get(t,t)} {'SUPPORTS' if v>0 else 'WEIGHS ON'} gold. Headlines: "+' | '.join(h))
    for e in [e for e in E if e['impact']>=3 and e['at']>iso(NOW)][:3]: F.append(f"Coming up: {e['name']} on "+(dt.datetime.fromisoformat(e['at'].replace('Z','+00:00'))+dt.timedelta(hours=5)).strftime('%A %d %B %H:%M')+f" Pakistan time. {e['why']}")
    return '\n'.join(F)
def tell(t):
    k,c=os.environ.get('TELEGRAM_TOKEN'),os.environ.get('TELEGRAM_CHAT')
    if not(k and c): return
    try: urllib.request.urlopen('https://api.telegram.org/bot'+k+'/sendMessage',urllib.parse.urlencode({'chat_id':c,'text':t}).encode(),timeout=20)
    except Exception: LOG.append('telegram message failed')
def main():
    try: old=json.loads(get(SITE+'/data.json?'+str(int(time.time())))) if SITE else {}
    except Exception: old={}
    C=old.get('candles') or {};bk=old.get('basket') or {};shut=closed(NOW);hourly=NOW.timestamp()-(old.get('dayAt') or 0)>3300 or not C.get('1day')
    if not C: 
        try: C={k:v for k,v in json.load(open(HERE+'/seed.json')).items() if k!='events'}
        except Exception: pass
    manual=os.environ.get('GITHUB_EVENT_NAME','') in('push','workflow_dispatch');fresh=(not shut and time.time()-dt.datetime.fromisoformat((old.get('at') or '2020-01-01T00:00:00Z').replace('Z','+00:00')).timestamp()>780) or not old or manual;hourly=hourly or manual;got=False
    if fresh:
        for k,n in(('15min',3000),('1h',2000),('4h',900),('1day',500)):
            if k=='1day' and not hourly: continue
            try: C[k]=merge(C.get(k) or [],series(k,n),{'15min':2000,'1h':1200,'4h':900}.get(k,500));got=got or k=='1day'
            except Exception as e:
                LOG.append('Twelve Data key is missing or wrong, so prices are not live' if '401' in str(e) or not KEY else k+': '+str(e)[:140])
                if '401' in str(e) or not KEY: break
        if hourly and not LOG:
            try:
                for k,q in td('quote',symbol='UUP,TLT').items(): bk[k]=float(q['percent_change'])
            except Exception as e: LOG.append('dollar and bonds: '+str(e)[:100])
    DONE.update(old.get('aiSeen') or []);N=news(old.get('news') or []);AI=ai.up();done=old.get('aiSeen') or [];mark=[n for n in N if not n.get('ai') and n['cat']!='Speech'][:18]+[n for n in MAYBE if n['id'] not in done][:10]
    if AI and mark:
        res,er=ai.read([n['title'] for n in mark])
        for n,x in zip(mark,res):
            if x: n.update(dir=x[0],impact=x[1],why=x[2],cat=x[3],ai=1);n.update(judge(n['title']) if re.search('jobless claims',n['title'],re.I) and judge(n['title'])['cat']=='Data' else {});calm(n);done=[n['id']]+done
        ids={n['id'] for n in N};N=sorted(N+[n for n in MAYBE if n.get('ai') and n['impact']>=2 and n['dir']!='flat' and n['id'] not in ids],key=lambda n:n['ts'],reverse=True)[:60]
        N=[n for n in N if n['impact']>=2]
        if er: LOG.append('AI news: '+er)
    E=calendar((old.get('events') or [])+[k for k in json.load(open(HERE+'/seed.json')).get('events',[]) if k['at'] not in {x['at'] for x in old.get('events') or []}])
    if not(C.get('4h') and C.get('1day')): sys.exit('No candles. Check TWELVE_DATA_KEY. '+'; '.join(LOG))
    A=analyse(C,N,E,bk,(old.get('view') or {}).get('ideas') or []);chg=old.get('changes') or [];o=old.get('view') or {};msg=[]
    if o.get('bias') and o['bias']!=A['bias']: msg.append(f"Bias changed from {o['bias']} to {A['bias']}. {A['headline']}.")
    for l in o.get('levels') or []:
        if l['side']=='support' and A['price']<l['lo'] or l['side']=='resistance' and A['price']>l['hi']: msg.append(f"{l['side'].capitalize()} {fm(l['near'])} broke. Gold is at {fm(A['price'])}.")
    if o and A['fast'] and not o.get('fast'): msg.append('Gold is moving fast, now at '+fm(A['price'])+'.')
    was={q['id']:q['state'] for q in o.get('ideas') or []}
    for q in A['ideas']:
        z=f"{q['side'].capitalize()} zone {fm(q['lo'])} to {fm(q['hi'])}"
        if was.get(q['id'],'waiting')!=q['state']:
            t={'touched':'was reached. Wait for a 1-hour candle to close back out.','confirmed':(f"bounced against the trend. Small idea only: {q['side']} near {q.get('entry')}, stop {q.get('stop')}, target {q.get('target')}." if q.get('small') else 'held on the 1-hour close, with the trend.'),'won':'worked, target reached.','lost':'failed, stop reached.','broken':'broke before it was confirmed.','expired':'was touched but never confirmed.'}.get(q['state'])
            if t: msg.append(z+' '+t)
    say=old.get('ai') or {}
    if AI:
        try: say=dict(ai.say(facts(A,N,E),plain(A,E),A['topics']),at=iso(NOW),name=ai.NAME)
        except Exception as x: LOG.append('AI text: '+str(x)[:90])
    if not say.get('view'): say=dict(plain(A,E),at=iso(NOW),name='')
    c0=(o.get('call') or {});c1=A['call'] or {};g0,g1=c0.get('open') or {},c1.get('open') or {}
    if g1 and g1['t']!=g0.get('t') and NOW.timestamp()-g1['t']<4*3600: msg.insert(0,f"{g1['side'].upper()} call: a 1-hour candle closed {'above' if g1['side']=='buy' else 'below'} {fm(g1['level'])} with the trend. Entry {fm(g1['entry'])}, stop {fm(g1['stop'])}, targets {fm(g1['t1'])} and {fm(g1['t2'])}.")
    if g0 and g1.get('t')!=g0['t']:
        z=next((x for x in c1.get('past') or [] if x['t']==g0['t']),None)
        if z: msg.insert(0,f"The {z['side']} call from {fm(z['entry'])} "+('reached target 2.' if z['state']=='target' else 'was stopped out.'))
    prev={n['id'] for n in old.get('news') or []}
    if old: msg+= [f"News ({n['cat']}, impact {n['impact']}/5): {n['title']}" for n in N if n['id'] not in prev and n['impact']>=4][:3]
    soon=[e for e in E if e['impact']>=5 and 0<(dt.datetime.fromisoformat(e['at'].replace('Z','+00:00'))-NOW).total_seconds()<=1800 and e['at'] not in(old.get('warned') or [])]
    msg+=[f"{e['name']} comes out within 30 minutes. {e['why']}" for e in soon]
    if msg: tell('Gold Watch\n'+'\n'.join(msg[:6]))
    chg=[dict(at=iso(NOW),text=t,price=A['price']) for t in msg]+chg
    out=dict(ai=say,aiSeen=done[:300],aiAt=NOW.timestamp() if AI else old.get('aiAt') or 0,dayAt=NOW.timestamp() if got else old.get('dayAt') or 0,at=iso(NOW),closed=shut,view=A,candles=C,basket=bk,news=N,events=E,changes=chg[:40],warned=[e['at'] for e in soon]+(old.get('warned') or [])[:20],tested=M['tested'],problems=LOG)
    json.dump(out,open(HERE+'/site/data.json','w'),separators=(',',':'));print(A['price'],A['bias'],A['headline'],len(N),'news',len(E),'events',LOG)
if __name__=='__main__': main()
