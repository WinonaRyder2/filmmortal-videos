import json
P=json.load(open('/home/claude/z/b/plan.json'))
def t(x):x=max(0,x);return f'{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}'
H="""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Big,Inter Display Black,150,&H00CBE32B,&H0,&H001E2007,&H90000000,0,0,0,0,100,100,0,0,1,9,4,2,60,60,190,1
Style: Sub,Inter Display ExtraBold,56,&H00E6F3F6,&H0,&H001E2007,&H90000000,0,0,0,0,100,100,0,0,1,6,2,2,60,60,118,1
Style: Lab,Inter Display ExtraBold,36,&H00E6F3F6,&H0,&H001E2007,&H90000000,0,0,0,0,100,100,1,0,1,4,1,7,56,56,46,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
L=[];N=sorted(P['nums'])
for i,(a,d,b,s) in enumerate(N):
    e=a+d
    for q in P['shots']:
        if q[0]=='scene' and q[1]>a:e=min(e,q[1]);break
    if i+1<len(N):e=min(e,N[i+1][0]-.05)
    z=150 if len(b)<=16 else 112 if len(b)<=24 else 92
    L.append(f"Dialogue: 2,{t(a)},{t(e)},Big,,0,0,0,,{{\\fs{z}\\fad(90,160)\\fscx112\\fscy112\\t(0,170,\\fscx100\\fscy100)}}{b}")
    if s:L.append(f"Dialogue: 2,{t(a+.1)},{t(e)},Sub,,0,0,0,,{{\\fad(120,160)}}{s}")
lab=None;run=[]
exec(open('/home/claude/z/edit.py').read().split('tok=lambda')[0])
for q in P['shots']:
    l=q[5] if q[0] in('film','scene') else PL.get(q[3]) if q[0]=='photo' else None
    if l:l=l.replace('  ',' · ')
    if run and run[-1][0]==l:run[-1][2]=q[1]+q[2]
    else:run.append([l,q[1],q[1]+q[2]])
last=(None,-99)
for l,a,b in run:
    if not l:continue
    if l==last[0] and a-last[1]<9:continue
    L.append(f"Dialogue: 1,{t(a+.08)},{t(min(b,a+3.6))},Lab,,0,0,0,,{{\\fad(120,200)}}{l}");last=(l,a)
open('/home/claude/z/b/o.ass','w').write(H+'\n'.join(L));print(len(L),'text events')
