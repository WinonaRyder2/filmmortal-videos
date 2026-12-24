import json,subprocess,numpy as np
from faster_whisper import WhisperModel
P=json.load(open('b/plan.json'));m=WhisperModel('small.en',device='cpu',compute_type='int8',cpu_threads=2);O=[]
for a in P['aud']:
    if a[0]=='scene':
        _,f,s,d,t=a
        x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-ss',str(s),'-t',str(d),'-i',f,'-vn','-ar','16000','-ac','1','-f','f32le','-'],capture_output=True).stdout,np.float32)
        for g in m.transcribe(x,word_timestamps=True)[0]:O.append([round(t-.35+g.start,2),round(t-.35+g.end,2),g.text.strip(),f.split('/')[-1],round(g.no_speech_prob,2)])
json.dump(O,open('b/scsub.json','w'))
for i,o in enumerate(O):print(i,o)
