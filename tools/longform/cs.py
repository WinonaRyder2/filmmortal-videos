import json,subprocess,sys,hashlib
L=[l.split("'")[1] for l in open('b/list.txt')]
from PIL import Image,ImageDraw
import numpy as np
P=json.load(open('b/plan.json'));from concurrent.futures import ThreadPoolExecutor
T=[]
for i,s in enumerate(P['shots']):
    if s[0] in('hold','endhold','click'):continue
    for k in ([.5] if s[0]!='scene' else [.1,.3,.5,.7,.9]):T.append((i,s,s[2]*k))
def g(a):
    i,s,t=a;r=subprocess.run(['ffmpeg','-v','error','-ss',f'{t:.2f}','-i','b/'+L[i],'-frames:v','1','-vf','scale=200:112','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout
    return np.frombuffer(r,np.uint8).reshape(112,200,3) if len(r)==67200 else np.zeros((112,200,3),np.uint8)
with ThreadPoolExecutor(2) as ex:I=list(ex.map(g,T))
n=11;per=n*15
for p in range(0,len(I),per):
    W=Image.new('RGB',(n*200,15*112));d=ImageDraw.Draw(W)
    for j,(im,a) in enumerate(zip(I[p:p+per],T[p:p+per])):
        W.paste(Image.fromarray(im),(j%n*200,j//n*112));d.text((j%n*200+3,j//n*112+2),f"{a[0]} {int(a[1][1]//60)}:{int(a[1][1]%60):02d} {'S' if a[1][0]=='scene' else ''}",fill='yellow',stroke_width=2,stroke_fill='black')
    W.save(f'sh/cs{p//per}.jpg',quality=85);print(p//per)
