import json,subprocess,os,sys
P='/home/claude/OpenMontage/projects/dirty-harry/';C='/tmp/c15/'
s=open(P+'tl.ts').read();d=json.loads(s[s.index('=')+1:s.index(';export')]);W=d['words'];w=lambda i:W[i][0]-.06
cuts=json.load(open('/tmp/c15/cuts.json'))
N=dict(l='lucky',m='magnum-open',t='target',k='makemyday',a='automag',j='jungle',r='trailer',b='badge',n='mmd2',e='enforcer')
CR=dict(l='1920:804:0:138',r='1920:804:0:138',m='1280:548:0:86',t='1424:800:7:140',k='1920:796:0:142',a='1272:704:4:8',j='854:480:0:0',b='1920:800:0:0',n='1610:806:4:134',e='1920:798:0:140')
EQ=dict(k='eq=gamma=1.15:saturation=1.05',t='eq=gamma=1.35',j='eq=gamma=1.3',a='eq=gamma=1.12',m='eq=saturation=1.05')
NEW=json.load(open('new.json')) if os.path.exists('new.json') else None   # {file,crop,off:[SW,MMD],cx:{}}
S=[(w(0)-.15,'n',197.0,.56,'gun',1),(w(7)-.1,'a',81.36,.45,'gun',.62),(w(10)-.1,'l',59.0,.35,'',.8),(w(17)-.1,'m',125.0,.5,'fit',1),
(w(23)-.1,'b',18.75,.48,'',.9),(w(31)-.1,'l',39.3,.52,'',1),
(w(39)-.1,'m',101,.5,'fit',1),(w(46)-.1,'m',70,.5,'fit',1),(w(49)-.1,'l',12.72,.5,'',1),(w(54)-.1,'l',96.05,.46,'',1),
(w(61)-.1,'l',.03,.45,'',.5),(w(65)-.1,'m',118,.5,'fit',1),(w(76)-.1,'m',108,.5,'fit',1),(w(84)-.1,'n',190.35,.36,'gun',1),
(w(232)-.1,'l',8.85,.55,'',.8),(w(235)-.1,'l',83.05,.40,'',1),(w(247)-.1,'e',233.6,.66,'gun',.85),
(w(87)-.1,'m',21.6,.5,'fit',1),(w(97)-.1,'k',230.6,.72,'',1),(w(103)-.1,'k',241.15,.45,'',1),(w(109)-.1,'n',226.3,.36,'gun',1),(w(115)-.1,'n',210.75,.56,'gun',.64),
(w(127)-.1,'e',19.7,.40,'',1),(w(132)-.1,'r',81.87,.50,'frz',1),(w(133)-.1,'e',25.05,.44,'',.8),(w(144)-.1,'e',160.6,.66,'',.9),(w(147)-.1,'e',170.2,.46,'',.9),
(w(160)-.1,'l',50.0,.5,'mq',.9),(w(171)-.1,'b',53.7,.5,'',1),(w(179)-.1,'l',53.5,.5,'mq',.9),
(w(189)-.1,'a',5.1,.5,'',.9),(w(192)-.1,'a',17.5,.55,'',.7),(w(198)-.1,'a',126.05,.58,'gun',.9),(w(204)-.1,'a',6.6,.5,'',.8),
(w(212)-.1,'l',88.0,.5,'',1),(w(215)-.1,'l',28.2,.6,'',.6),(w(221)-.1,'b',22.2,.48,'',1),
(w(228)-.35,'b',62.0,.4,'fit',1),(w(231)-.25,None,0,0,'',1)]
# end-of-shot safety for clips
S+=[(c['a'],c['k'],c['ss'],c['cx'],'clip:'+c['n'],1) for c in d['clips']]
S.sort(key=lambda x:x[0]);S[0]=(0,)+S[0][1:];out='/tmp/v7/bg';subprocess.run(['rm','-rf',out]);os.makedirs(out);L=[];only=set(sys.argv[1:])
for i,x in enumerate(S[:-1]):
    a,k,ss,cx,o,sp=x;n=round(S[i+1][0]*30)-round(a*30);dur=n/30*sp;fl='';f=f'{out}/{i:02d}.mp4';src=C+N[k]+'.mp4';cr=CR[k]
    if not o.startswith('clip') and o!='frz':
        nc=[q for q in cuts[N[k]] if ss+.04<q<ss+dur+.05]
        if nc:
            sp=(nc[0]-.06-ss)/(n/30);fl=f' CUT {nc[0]}'
            if sp<.4:fl+=' <<<<'
    print(i,round(a,2),round(n/30,2),k,ss,o,'speed',round(sp,2),fl)
    bl="scale=108:192:force_original_aspect_ratio=increase,crop=108:192,gblur=sigma=7,scale=1080:1920,eq=brightness=-.10[g]"
    pre=f"[0:v]crop={cr},setsar=1,{EQ.get(k,'null')},setpts=(PTS-STARTPTS)/{sp},fps=30"
    if o=='fit':vf=pre+f",split[a][b];[a]{bl};[b]crop=iw*.98:ih*.98,scale=-2:760:flags=lanczos,crop=1080:760:'(iw-1080)*{cx}':0[p];[g][p]overlay=0:300[v]" if k!='m' and not(k=='b') else pre+f",split[a][b];[a]{bl};[b]scale=1080:-2:flags=lanczos[p];[g][p]overlay=0:420[v]"
    elif o=='frz':vf=f"[0:v]crop={cr},setsar=1,trim=end_frame=1,setpts=PTS-STARTPTS,fps=30,tpad=stop_duration=8:stop_mode=clone,crop=602:780:640:12,scale=1080:1400:flags=lanczos,unsharp=5:5:.5,split[a][p];[a]{bl};[g][p]overlay=0:0[v]"
    elif o=='mq':vf=f"[0:v]crop=424:550:640:180,setsar=1,setpts=(PTS-STARTPTS)/{sp},fps=30,scale=1080:1400:flags=lanczos,unsharp=5:5:.8,split[a][p];[a]{bl};[g][p]overlay=0:0[v]"
    elif o in('gun','clip:MMD','clip:AUTO','clip:COLD'):vf=pre+f",split[a][b];[a]{bl};[b]scale=-2:820:flags=lanczos,crop=1080:820:'max(0,min(iw-1080,iw*{cx if o=='gun' else cx[0][1]}-540))':0,unsharp=5:5:.4[p];[g][p]overlay=0:300,tpad=stop_duration=2:stop_mode=clone[v]"
    else:
        e=str(cx)
        if o.startswith('clip'):
            nm=o[5:]
            if k=='k' and NEW:
                j=NEW['off'][nm];src=NEW['file'];cc=NEW['cx'][nm];pre=pre.replace(cr,NEW['crop']);ss=ss+j;cx=cc
            elif k=='k':ss=120 if nm=='SW' else 150
            e=str(cx[-1][1])
            for (t0,_),(t1,c0) in zip(cx[:0:-1],cx[-2::-1]):e=f"if(lt(t,{t0-ss-.02:.3f}),{c0},{e})"
        vf=pre+f",scale=-2:1400:flags=lanczos,crop=1080:1400:'max(0,min(iw-1080,iw*({e})-540))':0,unsharp=5:5:.5,split[a][p];[a]{bl};[g][p]overlay=0:0[v]"
        if o.startswith('clip'):vf=vf.replace('fps=30','fps=30,tpad=stop_duration=2:stop_mode=clone') # last frame holds through the tail
        if o.startswith('clip'):
            q=[c for c in d['clips'] if c['n']==o[5:]][0];ln=q['b']-q['a'];vf=vf.replace('setsar=1',f'setsar=1,trim=end={ln:.3f}',1)
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(ss),'-i',src,'-filter_complex',vf,'-map','[v]','-frames:v',str(n),'-an','-c:v','libx264','-preset','veryfast','-crf','15','-g','15','-pix_fmt','yuv420p',f],check=True)
    g=int(subprocess.run(['ffprobe','-v','error','-count_packets','-show_entries','stream=nb_read_packets','-of','csv=p=0',f],capture_output=True,text=True).stdout.strip().strip(','))
    if g!=n:print('   FRAMES',g,n)
    L.append(f"file '{f}'")
open(out+'/l.txt','w').write('\n'.join(L));subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',out+'/l.txt','-c','copy',P+'public/bg.mp4'],check=True)
d['cuts']=[round(x[0],3) for x in S];open(P+'tl.ts','w').write('const tl:any='+json.dumps(d)+';export default tl;')
