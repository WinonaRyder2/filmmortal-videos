import json,subprocess,time
from PIL import Image,ImageDraw,ImageFont
R='/home/claude/z/b/';P=json.load(open(R+'plan.json'));S=json.load(open(R+'subs.json'));SEG=[(0,28.4),(188.1,317.5),(1536.7,1543.2),(1547.2,1557.4)]
FN='/usr/share/fonts/opentype/inter/InterDisplay-Black.otf'
im=Image.new('RGB',(1080,1920),'#07201E');d=ImageDraw.Draw(im)
def T(y,s,z,c):
    f=ImageFont.truetype(FN,z);d.text(((1080-d.textlength(s,font=f))/2,y),s,font=f,fill=c)
T(430,'Want your brand',84,'#F6F3E6');T(530,'in a real movie?',84,'#F6F3E6');T(690,'filmmortal.com',132,'#2BE3CB');T(960,'Full 26-minute video',64,'#F6F3E6');T(1040,'on our YouTube: FilmMortal',64,'#F6F3E6')
y=1190
for s in('LIKE','SHARE','SUBSCRIBE'):
    f=ImageFont.truetype(FN,60);w=d.textlength(s,font=f);d.rounded_rectangle((540-w/2-50,y,540+w/2+50,y+100),24,fill='#00B4A0');d.text((540-w/2,y+14),s,font=f,fill='#07201E');y+=122
im.save(R+'vend.png')
def mp(x):
    o=0
    for a,b in SEG:
        if a<=x<b:return o+x-a
        o+=b-a
t=lambda x:f'{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}'
H="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Head,Inter Display Black,72,&H00E6F3F6,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,5,2,8,60,60,170,1
Style: Big,Inter Display Black,120,&H00CBE32B,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,9,4,2,40,40,560,1
Style: Sub,Inter Display ExtraBold,44,&H00E6F3F6,&H0,&H001E2007,&H0,0,0,0,0,100,100,0,0,1,6,2,2,60,60,500,1
Style: Cap,Inter Display ExtraBold,56,&H00FFFFFF,&H0,&H00000000,&H0,0,0,0,0,100,100,0,0,1,5,2,8,70,70,1470,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
tot=sum(b-a for a,b in SEG);E0=SEG[0][1]+SEG[1][1]-SEG[1][0]
L=[f"Dialogue: 1,{t(0)},{t(E0)},Head,,0,0,0,,How Zippo got into\\N{{\\c&HCBE32B&}}2,000+ movies"]
for a,du,b,s in P['nums']:
    m=mp(a)
    if m is None or m>E0:continue
    e=min(m+du,E0);z=120 if len(b)<=13 else 90 if len(b)<=18 else 62
    L.append(f"Dialogue: 2,{t(m)},{t(e)},Big,,0,0,0,,{{\\fs{z}\\fad(90,160)}}{b}")
    if s:L.append(f"Dialogue: 2,{t(m)},{t(e)},Sub,,0,0,0,,{s}")
for a,b,x in S:
    m=mp(a)
    if m is not None and m<E0:L.append(f"Dialogue: 3,{t(m)},{t(min(m+b-a,E0))},Cap,,0,0,0,,{x}")
open(R+'v.ass','w').write(H+'\n'.join(L))
subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',R+'list.txt','-c','copy',R+'clean.mp4'],check=True)
c=['ffmpeg','-v','error','-y']
for a,b in SEG[:2]:c+=['-ss',str(a),'-t',str(b-a),'-i',R+'clean.mp4']
for a,b in SEG:c+=['-ss',str(a),'-t',str(b-a),'-i',R+'mix.wav']
c+=['-loop','1','-framerate','30','-t',str(tot-E0),'-i',R+'vend.png']
fc="[0:v][1:v]concat=n=2:v=1,setpts=N/30/TB,split[a][b];[a]scale=270:152,crop=86:152,gblur=5,eq=brightness=-.22,scale=1080:1920,setsar=1[bg];[b]scale=-2:1080,crop=1080:1080,setsar=1[fg];[bg][fg]overlay=0:380,ass="+R+"v.ass,format=yuv420p[m];[6:v]setsar=1,format=yuv420p[e];[m][e]concat=n=2:v=1[v];[2:a][3:a][4:a][5:a]concat=n=4:v=0:a=1,loudnorm=I=-14:TP=-1.5:LRA=11[au]"
O='/home/claude/z/EP016 Zippo - vertical 3 min.mp4'
subprocess.run(c+['-filter_complex',fc,'-map','[v]','-map','[au]','-r','30','-c:v','libx264','-preset','fast','-crf','20','-maxrate','9M','-bufsize','18M','-ar','48000','-c:a','aac','-b:a','128k','-movflags','+faststart',O],check=True);print('SHORT ok',tot)
