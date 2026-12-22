import json,subprocess,re,os
P='/home/claude/OpenMontage/projects/waynes-world/';C='/tmp/c14/'
s=open(P+'tl.ts').read();d=json.loads(s[s.index('=')+1:s.index(';export')]);W=d['words'];Z=d['Z'];w=lambda i:W[i][0]-.06
# start, clip, source second, horizontal centre, options
S=[(0,'s',13.6,.48),(.72,'s',26.2,.55),(1.35,'s',36.6,.42),(1.95,'s',49.2,.5),(2.55,'s',65.0,.3),(w(9),'s',10.2,.5),
(w(13)-.1,'t',24.95,.45),(w(17),'t',29.1,.62),(w(21),'t',22.1,.78),(w(23)-.1,'t',116.75,.5,'fit',.79,1),
(w(50)-.1,'s',46.1,.6),(w(58)-.1,'s',54.0,.55),(w(61),'s',49.6,.5),(w(65)-.1,'s',67.0,.45),(w(69),'s',69.0,.35,'slow'),(w(71),'s',65.4,.3),
(w(74)-.1,'t',38.0,.68),(w(79)-.1,'t',42.1,.65),(w(85),'t',40.1,.52),(w(92),'t',38.6,.68),(w(95),'t',44.6,.72),
(w(96)-.1,'b',23.72,.5,'fit',.84),
(w(107)-.1,'s',33.9,.55),(w(113),'s',35.3,.5),(w(118),'s',42.2,.5),(w(122),'s',37.2,.4),
(w(126)-.1,'s',40.0,.47),(w(129),'s',43.0,.5),(w(133),'s',37.6,.4),(w(138),'s',.4,.5),(w(143),'s',28.2,.6),
(w(148)-.1,'t',46.9,.45),(w(152),'t',106.0,.58,'',.75),
(w(157)-.1,'b',6.05,.68),(w(160),'b',138.6,.72),(w(164),'t',14.0,.65,'',.95,1),(w(170),'b',195.0,.55,'',1),(w(173)-.1,'t',93.0,.33,'',1),(w(176),'b',53.5,.86,'',.98),(w(179)-.1,'t',59.0,.62),(w(181),'b',191.9,.74,'',1),(w(185)-.1,'b',7.2,.68),
(w(190)-.1,'t',108.95,.5,'',1),(w(194),'b',27.05,.62,'',1),(w(196),'b',36.6,.45),(w(200),'b',49.0,.5),(w(202)-.1,'b',101.02,.65,'',1),(w(205),'b',102.8,.5,'',1),(w(208),'b',111.0,.5),
(w(212)-.1,'t',98.8,.6,'',.7,1),(w(218),'b',182.4,.5),
(w(221)-.1,'t',97.62,.5,'fit',.61,1),(w(224)-.1,'t',26.0,.55),(w(228),'t',29.1,.62),(w(232)-.1,'t',46.9,.45),(w(234)-.1,'t',84.8,.42),(w(235)+.1,'t',67.0,.5),
(w(236)-.1,'t',30.0,.68),(w(244),'t',87.3,.55),(w(247)+.1,'t',87.83,.5,'',.52,1),
(w(249)-.1,'s',26.9,.58),(w(254),'s',24.0,.5),
(w(258)-.1,'t',34.9,.62,'slow'),(w(270)-.1,None,0,0)]
S=[x for x in S if x[0]>-1]+[(c['a'],c['k'],c['ss'],c['cx'],c['o'],1,'clip') for c in d['clips']]
S.sort(key=lambda x:x[0])
N={'s':'sponsor','t':'trailer','b':'bohemian'};cuts={}
for k,n in N.items():
    o=subprocess.run(['ffmpeg','-hide_banner','-i',C+n+'.mp4','-vf',"scale=320:-2,select='gt(scene,0.22)',showinfo",'-an','-f','null','-'],capture_output=True,text=True).stderr
    cuts[k]=[float(x) for x in re.findall(r'pts_time:([\d.]+)',o)]
subprocess.run('rm -rf /tmp/v6/bg',shell=True);os.makedirs('/tmp/v6/bg');L=[]
eq={'s':'eq=saturation=1.1:contrast=1.04','t':'crop=834:480:4:0,eq=gamma=1.15:saturation=1.05','b':'eq=gamma=1.55:saturation=1.1:contrast=1.05'}
for i,x in enumerate(S[:-1]):
    a,k,ss,cx=x[:4];o=x[4] if len(x)>4 else '';b=S[i+1][0];sp=.5 if o=='slow' else 1
    n=round(b*30)-round(a*30);dur=n/30*sp
    # keep inside one source shot: nudge the start past an early cut, slow down if the shot is too short
    if len(x)>5:
        sp=x[5];dur=n/30*sp;nc=[q for q in cuts[k] if ss+.3<q<ss+dur+.04]
        if nc and len(x)<7: sp=(nc[0]-.05-ss)/(n/30);dur=n/30*sp
    c=[] if len(x)>5 else [q for q in cuts[k] if ss-.02<q<ss+dur]
    if c and c[0]-ss<.35: ss=c[0]+.05;c=[q for q in cuts[k] if ss<q<ss+dur]
    if c:
        prev=max([q for q in cuts[k] if q<=ss]+[0])+.05;ns=max(prev,c[0]-.05-dur)
        if ns+dur>c[0]-.04: sp=sp*(c[0]-.05-ns)/dur
        ss=ns
    print(i,round(a,2),round(n/30,2),k,round(ss,2),'speed',round(sp,2),' <<<' if sp<.5 else '')
    f=f"/tmp/v6/bg/{i:02d}.mp4";pre=f"[0:v]{eq[k]},setpts=(PTS-STARTPTS)/{sp},fps=30"
    bl="scale=108:192:force_original_aspect_ratio=increase,crop=108:192,gblur=sigma=7,scale=1080:1920,eq=brightness=-.10[g]"
    if o=='fit': vf=pre+f",split[a][b];[a]{bl};[b]scale=1080:-2:flags=lanczos[p];[g][p]overlay=0:330[v]"
    elif o=='wide': vf=pre+f",split[a][b];[a]{bl};[b]scale=-2:760:flags=lanczos,crop=1080:760[p];[g][p]overlay=0:300[v]"
    else: vf=pre+f",scale=-2:1400:flags=lanczos,crop=1080:1400:'max(0,min(iw-1080,iw*{cx}-540))':0,unsharp=5:5:.5,split[a][p];[a]{bl};[g][p]overlay=0:0[v]"
    H={94.12:(94.62,97.57),101.2:(101.46,105.88),41.8:(41.9,99)}.get(ss) if len(x)>6 else None
    if H:
        lead=round(max(0,H[0]-ss),3);vf=vf.replace('setpts=(PTS-STARTPTS)/1,fps=30',f'trim=end={H[1]-H[0]:.3f},setpts=PTS-STARTPTS,fps=30,tpad=start_duration={lead}:start_mode=clone:stop_duration=2:stop_mode=clone');ss=H[0]
        assert 'tpad' in vf
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(ss),'-i',C+N[k]+'.mp4','-filter_complex',vf,'-map','[v]','-frames:v',str(n),'-an','-c:v','libx264','-preset','veryfast','-crf','16','-g','15','-pix_fmt','yuv420p',f],check=True)
    g=int(subprocess.run(['ffprobe','-v','error','-count_packets','-show_entries','stream=nb_read_packets','-of','csv=p=0',f],capture_output=True,text=True).stdout.strip().strip(','))
    if g!=n: print('   FRAMES',g,n)
    L.append(f"file '{f}'")
open('/tmp/v6/bg/l.txt','w').write('\n'.join(L))
subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i','/tmp/v6/bg/l.txt','-c','copy',P+'public/bg.mp4'],check=True)
d['cuts']=[round(x[0],3) for x in S];open(P+'tl.ts','w').write('const tl:any='+json.dumps(d)+';export default tl;')
