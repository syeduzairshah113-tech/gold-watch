"""Gold engine core: candles, indicators, levels, features. No external AI."""
import math, datetime as dt
from zoneinfo import ZoneInfo
SYD=ZoneInfo('Australia/Sydney'); UTC=dt.timezone.utc
def closed(u):
    w,h=u.weekday(),u.hour
    return w==5 or (w==4 and h>=22) or (w==6 and h<22) or (u.month,u.day) in ((12,25),(1,1))
def clean(rows,day):
    out={}
    for a in rows:
        s=a[0]
        if day:
            t=dt.datetime.strptime(s[:10],'%Y-%m-%d').replace(tzinfo=UTC)
            if t.weekday()>4 or (t.month,t.day) in ((12,25),(1,1)): continue
        else:
            t=dt.datetime.strptime(s,'%Y-%m-%d %H:%M:%S').replace(tzinfo=SYD).astimezone(UTC)
            e=t+dt.timedelta(hours=1)
            if closed(t) and closed(e): continue
        o,h,l,c=map(float,a[1:5])
        if c>0 and h>=l: out[int(t.timestamp())]=[int(t.timestamp()),o,h,l,c]
    return [out[k] for k in sorted(out)]
def atr(B,n=14):
    a=0;r=[]
    for i,b in enumerate(B):
        t=b[2]-b[3] if not i else max(b[2]-b[3],abs(b[2]-B[i-1][4]),abs(b[3]-B[i-1][4]))
        a=(a*i+t)/(i+1) if i<n else (a*(n-1)+t)/n; r.append(a)
    return r
def ema(B,n):
    e=B[0][4];r=[]
    for b in B: e+=(b[4]-e)*2/(n+1); r.append(e)
    return r
def rsi(B,n=14):
    u=d=0;r=[50]
    for i in range(1,len(B)):
        c=B[i][4]-B[i-1][4];k=min(i,n);u=(u*(k-1)+max(c,0))/k;d=(d*(k-1)+max(-c,0))/k
        r.append(100*u/(u+d) if u+d else 50)
    return r
class Ctx:
    def __init__(s,B):
        s.B=B;s.A=atr(B);s.e50=ema(B,50);s.e200=ema(B,200);s.r=rsi(B)
        s.vol=[];m=0
        for a in s.A: m=a if not s.vol else m+(a-m)/200; s.vol.append(a/m if m else 1)
def find(B,A):
    """levels as dict: d side, near/far edges, born index, z zone flag, imp impulse"""
    n=len(B);L=[]
    for i in range(20,n-1):
        for d in (1,-1):
            mv=d*(B[i][4]-B[i][1])
            if mv<1.3*A[i-1]: continue
            q=i-1
            while q>i-5 and d*(B[q][4]-B[q][1])>=0: q-=1
            if q<=i-5: continue
            b=B[q];hi=max(b[1],b[4]) if d>0 else b[2];lo=b[3] if d>0 else min(b[1],b[4])
            if hi-lo<=0 or hi-lo>2*A[i]: continue
            L.append(dict(d=d,near=hi if d>0 else lo,far=lo if d>0 else hi,born=i,z=1,imp=mv/A[i-1],t=b[0]))
    for i in range(5,n-5):
        w=B[i-5:i+6]
        if min(x[3] for x in w)==B[i][3]: L.append(dict(d=1,near=B[i][3],far=B[i][3],born=i+5,z=0,imp=(max(x[2] for x in B[i:i+6])-B[i][3])/A[i],t=B[i][0]))
        if max(x[2] for x in w)==B[i][2]: L.append(dict(d=-1,near=B[i][2],far=B[i][2],born=i+5,z=0,imp=(B[i][2]-min(x[3] for x in B[i:i+6]))/A[i],t=B[i][0]))
    return L
F=['z','side','touch','log_age','impulse','width','speed','trend50','trend200','slope','rsi','vol','stretch','day','near_same']
def feats(c,l,j,touch,near_same,day):
    B,A=c.B,c.A;a=A[j];d=l['d'];k=max(0,j-6);p=B[j][4]
    return [l['z'],d,min(touch,5),math.log(max(1,j-l['born'])),min(l['imp'],6),abs(l['near']-l['far'])/a,-d*(p-B[k][4])/a,d*(p-c.e50[j])/a,d*(p-c.e200[j])/a,d*(c.e50[j]-c.e50[max(0,j-10)])/a,(c.r[j]-50)*d/50,c.vol[j],abs(l['near']-c.e50[j])/a,day,min(near_same,4)]
def dirfeats(c,j):
    B,A=c.B,c.A;a=A[j];p=B[j][4];g=lambda n:(p-B[max(0,j-n)][4])/a
    hi=max(b[2] for b in B[max(0,j-20):j+1]);lo=min(b[3] for b in B[max(0,j-20):j+1])
    return [g(1),g(3),g(6),g(20),(p-c.e50[j])/a,(p-c.e200[j])/a,(c.e50[j]-c.e200[j])/a,(c.r[j]-50)/50,c.vol[j],(p-lo)/(hi-lo+1e-9),dt.datetime.fromtimestamp(B[j][0],UTC).weekday()]
