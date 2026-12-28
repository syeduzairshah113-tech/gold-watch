"""Compares the open-source model with the hand-written rules on 40 headlines labelled by hand. Run by the 'Test the AI' workflow."""
import time,ai,engine as e
S='''up|Fed's Waller says no further hikes needed as labor market cracks
down|Fed officials see more tightening ahead as inflation stays sticky
up|Traders slash bets on January Fed hike after soft jobs data
down|US core PCE rises 0.4% in November, hotter than expected
up|US CPI cools to 3.1%, below forecasts
down|US adds 310,000 jobs in December, crushing estimates
up|US unemployment rate climbs to 4.9%, highest since 2021
down|10-year Treasury yield hits highest level since 2007
up|Dollar tumbles to six-month low after Fed minutes
down|Dollar index extends rally to fourth week
up|Iran launches missiles at US base in Qatar
up|Israel strikes Iranian nuclear site for second time this week
down|Iran and US agree to 60-day ceasefire, Oman says
down|Hopes rise for Ukraine peace deal after Geneva talks make progress
up|Tehran rejects US truce proposal, vows retaliation
up|Ceasefire collapses as Israel resumes strikes on Lebanon
up|Tanker hit by drone in Strait of Hormuz, crew abandons ship
down|Strait of Hormuz reopens to shipping after deal
up|China's central bank adds gold for 21st straight month
up|Poland central bank to buy another 100 tonnes of gold
down|Russia sells gold reserves to cover budget gap
flat|Gold slips 1% as dollar firms
flat|Gold jumps to two-week high
flat|Goldman sees gold at $5,000 by end of 2027
flat|Gold price today in Dubai: 24K falls by AED 2
flat|Barrick Gold shares climb after production update
flat|Bank of Japan raises rates to 1.25%
flat|ECB keeps interest rates unchanged
flat|Why gold ETFs still belong in your portfolio
flat|Fed chair to speak at Economic Club on Thursday
down|Fed raises rates by quarter point, signals two more
up|Fed unexpectedly holds rates, drops tightening bias
up|Weekly jobless claims jump to 265,000
down|US retail sales blow past expectations in November
up|ISM manufacturing sinks deeper into contraction
down|Trump says war with Iran is over, sanctions to be lifted
up|Trump orders new strikes on Iran after talks fail
flat|Oil steady ahead of OPEC meeting
up|Trump fires Fed chair, markets reel
down|Fed's Warsh: we will not hesitate to raise rates again'''
R=[l.split('|') for l in S.split('\n')];T=[t for _,t in R];Y=[y for y,_ in R]
print('server up',ai.up());t=time.time();A,err=ai.read(T);print('seconds',round(time.time()-t),'error',err)
B=[e.judge(t)['dir'] for t in T];n=len(T);ok=lambda P:sum(p==y for p,y in zip(P,Y));opp=lambda P:sum({p,y}=={'up','down'} for p,y in zip(P,Y))
P=[a[0] if a else 'none' for a in A];print(f'AI right {ok(P)}/{n}, opposite {opp(P)}. Rules right {ok(B)}/{n}, opposite {opp(B)}.')
for t,y,p,b,a in zip(T,Y,P,B,A):
    if p!=y or b!=y: print('want',y,'| AI',p,'| rules',b,'|',t,'|',a and a[2])
f=open('facts.txt').read();t=time.time()
for k in range(2):
    try: print('SAY',round(time.time()-t),'s',ai.ask(ai.SAY,f,ai.SS,560) if k else ai.say(f,{k:'PLAIN' for k in('headline','view','drivers','up','down','watch')},{'Fed':-8,'Middle East':6}))
    except Exception as x: print('SAY failed',x)
