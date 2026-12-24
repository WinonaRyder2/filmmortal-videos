from PIL import Image,ImageDraw,ImageFont,ImageEnhance
import subprocess
R='/home/claude/z/'
subprocess.run(['ffmpeg','-v','error','-y','-ss','130.6','-i',R+'tr/diehard.mkv','-frames:v','1',R+'b/w0.png'])
subprocess.run(['ffmpeg','-v','error','-y','-ss','130.6','-i',R+'tr/diehard-c.mp4','-frames:v','1','-vf','crop=1276:536:2:92',R+'b/w1.png'])
im=Image.open(R+'b/w1.png').convert('RGB');s=max(1280/im.width,720/im.height);im=im.resize((int(im.width*s)+1,int(im.height*s)+1),Image.LANCZOS);x=im.width-1280;im=im.crop((int(x*.75),0,int(x*.75)+1280,720))
im=ImageEnhance.Contrast(ImageEnhance.Brightness(im).enhance(1.25)).enhance(1.12)
g=Image.new('L',(1280,720),0);d=ImageDraw.Draw(g)
for y in range(720):d.line((0,y,1280,y),fill=int(max(0,(y-380)/340)*190))
im=Image.composite(Image.new('RGB',im.size,'#07201E'),im,g);d=ImageDraw.Draw(im);F='/usr/share/fonts/opentype/inter/InterDisplay-Black.otf'
f=ImageFont.truetype(F,170);t='THE REAL DEAL';w=d.textlength(t,font=f)
while w>1200:f=ImageFont.truetype(F,f.size-4);w=d.textlength(t,font=f)
d.text(((1280-w)/2,540),t,font=f,fill='#2BE3CB',stroke_width=8,stroke_fill='#07201E');im.save(R+'EP016 thumbnail.jpg',quality=94)
