from PIL import Image,ImageDraw,ImageFont
import os
B='/usr/share/fonts/opentype/inter/InterDisplay-Black.otf';T=(43,227,203);C=(246,243,230);BG=(7,32,30)
def card(W,H,items,pills,o):
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    for y,s,t,c in items:d.text((W/2,y),t,font=ImageFont.truetype(B,s),fill=c,anchor='mm')
    f=ImageFont.truetype(B,60)
    for x,y,t in pills:
        w=d.textlength(t,font=f);d.rounded_rectangle((x-w/2-50,y-50,x+w/2+50,y+50),24,fill=(0,180,160));d.text((x,y),t,font=f,fill=BG,anchor='mm')
    os.makedirs(os.path.dirname(o),exist_ok=True);im.save(o)
card(1080,1920,[(480,88,'Want your brand',C),(580,88,'in a real movie?',C),(770,132,'filmmortal.com',T),(1000,64,'Merry Christmas,',C),(1075,64,'ya filthy animals.',C)],[(540,1240,'LIKE'),(540,1362,'SHARE'),(540,1484,'SUBSCRIBE')],'r17short/end.png')
card(1920,1080,[(250,96,'Want your brand in a real movie?',C),(450,190,'filmmortal.com',T),(650,70,'Merry Christmas, ya filthy animals.',C)],[(560,840,'LIKE'),(900,840,'SHARE'),(1340,840,'SUBSCRIBE')],'r17long/end.png')
