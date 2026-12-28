"""Original moving illustration. No external footage, fonts, audio or network assets."""
import csv
from functools import lru_cache
import math
from pathlib import Path
import random
import shutil
import subprocess

SAMPLES = Path(__file__).resolve().parent.parent/'assets'/'example'
FPS = 24
W, H = 960, 540


@lru_cache(maxsize=4)
def landscape(dusk, practice):
    from PIL import Image, ImageDraw
    rng = random.Random(74 if practice else 26)
    image = Image.new('RGB',(W,H))
    d = ImageDraw.Draw(image)
    def ramp(start, end, a, b):
        for y in range(start,end):
            c = tuple(round(u+(v-u)*(y-start)/(end-start)) for u,v in zip(a,b))
            d.line((0,y,W,y),fill=c)
    ramp(0,330,(65,80,119) if dusk else (74,151,174),
         (255,164,111) if dusk else (255,226,181))
    sx,sy = (340,160) if practice else (662,141 if dusk else 106)
    glow = ImageDraw.Draw(image,'RGBA')
    for r in range(115,44,-2):
        glow.ellipse((sx-r,sy-r,sx+r,sy+r),fill=(255,209,122,4))
    d.ellipse((sx-45,sy-45,sx+45,sy+45),fill='#ffdf9d' if dusk else '#fff8da')
    for x,y,l in [(35,133,150),(202,85,100),(670,158,115),(702,151,37),(465,118,90)]:
        d.polygon([(x,y),(x+.8*l,y-3),(x+l,y)],'#efbb98' if dusk else '#f6e5cb')
    for layer,color in enumerate(('#a8767c','#725e73','#38495d') if dusk else ('#91b3b0','#508696','#22596a')):
        points=[]
        for x in range(-16,1000,16):
            peak=(abs(x-512)/512)**1.4
            y=round(243+layer*36-peak*(152-layer*24)+21*math.sin(x*.014+layer*3)
                    +10*math.sin(x*.033+layer)+rng.uniform(-6,6))
            points.append((x,y))
        d.polygon(points+[(W,335),(0,335)],color)
    ramp(330,H,(181,116,110) if dusk else (111,168,171),
         (19,40,62) if dusk else (17,72,92))
    for i in range(520):
        x,y = rng.randrange(W),rng.randrange(331,H)
        col = rng.choice(['#663f56','#d38e76','#424964'] if dusk else ['#b1c6b6','#487b88','#306576'])
        if abs(x-sx)<(y-301)*.42 and i%3:
            col = '#fbc088' if dusk else '#faedc0'
        d.line((x,y,x+rng.randint(2,50),y),fill=col)
    dark = '#182d42' if dusk else '#113f4e'
    d.polygon([(612,344),(665,329),(703,317),(758,303),(810,318),(888,308),(960,275),(960,347)],dark)
    for x in range(819,W,4):
        y = 324-int((x-818)*.31)
        height=rng.randrange(12,75)
        d.polygon([(x-10,y+6),(x,y-height),(x+10,y+6)],dark)
    d.polygon([(730,311),(738,221),(758,221),(766,311)],'#fff0cc')
    d.polygon([(748,311),(748,221),(758,221),(766,311)],'#c67e64')
    d.polygon([(734,275),(735,261),(761,261),(762,275)],'#c64e39')
    d.rectangle((731,219,765,226),fill=dark)
    d.rectangle((737,200,759,218),fill=dark)
    d.rectangle((741,204,755,215),fill='#ffca76' if dusk else '#6c9694')
    d.polygon([(730,200),(748,187),(766,200)],dark)
    d.line((748,180,748,192),fill=dark,width=2)
    d.rectangle((742,287,748,307),fill=dark)
    return image


def frame(t, practice=False, evening=False):
    from PIL import ImageDraw
    dusk = evening if practice else t >= 4.5
    im = landscape(dusk,practice).copy()
    d = ImageDraw.Draw(im,'RGBA')
    for j in range(4):
        bx,by=118+j*53+t*9,92+math.sin(j*2)*22
        tip=6*math.sin(t*4+j*2)
        d.line([(bx-12,by-tip),(bx-5,by-3),(bx,by+1),(bx+6,by-3),(bx+13,by-tip)],
               fill='#193e4e',width=2)
    x = round((148+76*t if not dusk else 426+56*t) if practice else (108+55*t))
    y = round((406 if dusk else 391)+3*math.sin(t*2))
    scale = (1.12 if dusk else .86) * (.76 if practice else 1)
    def shape(vertices,color):
        d.polygon([(x+u*scale,y+v*scale) for u,v in vertices],fill=color)
    red = '#f6cf5e' if practice else '#f05a32'
    for j in range(14):
        shift=math.sin(j*6+t*4)*9
        w = 67-j*2
        d.line((x+shift-w,y+6+j*5,x+shift+w,y+6+j*5),(255,147,78,94-j*6),width=3)
    d.line((x-168,y+3,x-32,y-4),fill='#ffebc5',width=2)
    d.line((x-112,y+8,x+57,y+1),fill='#f4d5a6',width=2)
    d.line((x,y-175*scale,x,y),fill='#183547',width=3)
    shape([(0,-174),(-36,-163),(0,-158)],red)
    shape([(-5,-159),(-78,-24),(-5,-24)],red)
    shape([(-5,-159),(-43,-24),(-5,-24)],'#fa9941' if practice else '#ff8348')
    shape([(5,-139),(65,-23),(5,-23)],'#fff4d5')
    shape([(6,-124),(39,-23),(6,-23)],'#ffd8a2')
    shape([(-28,-26),(19,-26),(29,-12),(-38,-12)],'#fff5db')
    shape([(-83,-14),(90,-14),(65,0),(-69,0)],'#122f42')
    shape([(-83,-15),(90,-15),(86,-12),(-79,-12)],'#ffeecc')
    if not practice and 4<=t<=5:
        center = round(480+1700*(4.5-t))
        d.rectangle((center-535,0,center+535,H),fill='#102f3b')
        d.rectangle((center-540,0,center-530,H),fill='#224653')
    if not practice and 7.5<=t<10.5:
        q = (t-7.5)/3
        for r in range(60,5,-5):
            d.ellipse((748-r,210-r,748+r,210+r),fill=(255,202,91,round(17*math.sin(math.pi*q))))
        radius=10+73*(1-(1-q)**3)
        d.ellipse((748-radius,210-radius,748+radius,210+radius),
                  outline=(255,245,183,round(252*math.sin(math.pi*q)**.5)),width=3)
        d.ellipse((741,203,755,217),fill='#fffacd')
    return im


def video(file, practice=False, evening=False):
    args=['ffmpeg','-nostdin','-n','-hide_banner','-loglevel','error','-f','rawvideo',
          '-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-an','-c:v','libx264',
          '-preset','veryfast','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(file)]
    with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
        with proc.stdin as pipe:
            for n in range((6 if practice else 12)*FPS):
                pipe.write(frame(n/FPS, practice, evening).tobytes())
    if proc.returncode:
        raise ValueError('示例视频编码失败，需要支持 libx264 的 FFmpeg')


def populate(lib):
    if lib.ROOT.exists() and any(lib.ROOT.iterdir()):
        raise ValueError('演示只使用新的空目录。已有演示可直接打开工作台')
    if not all(shutil.which(x) for x in ('ffprobe','ffmpeg')):
        raise ValueError('请先准备 FFmpeg 和 FFprobe')
    try:
        import PIL.Image
    except ImportError:
        raise ValueError('运行示例需要 Pillow，请安装 requirements.txt 中的依赖') from None
    lib.initialize()
    work=lib.ROOT/'博主'/'绘景社'/'V0001_风过灯塔'
    media=work/'素材'
    media.mkdir(parents=True)
    video(media/'灯塔.mp4')
    for n,t in enumerate((2,5,9),1):
        frame(t).save(media/f'{n:03}_画面.jpg',quality=94)
    (work/'拆解.md').write_text(lib.read(SAMPLES/'拆解.md'),encoding='utf8')
    lib.sync_index()
    project=lib.PROJECTS/'等一阵风'
    project.mkdir()
    source=lib.ROOT/'模拟实拍'
    source.mkdir()
    video(source/'日间.mp4',True)
    video(source/'傍晚.mp4',True,True)
    lib.inventory(project,[source])
    with lib.latest_inventory(project).open(encoding=lib.ENC,newline='') as stream:
        rows = {r['相对路径']: r for r in csv.DictReader(stream)}
    a,b = [rows[n+'.mp4']['素材编号'] for n in ('日间','傍晚')]
    for name in ('项目','拍摄方案','剪辑方案'):
        doc=lib.read(SAMPLES/(name+'.md')).replace('{日间}',a).replace('{傍晚}',b)
        (project/(name+'.md')).write_text(doc,encoding='utf8')
    lib.save_json(project/'参考.json',['V0001-T01','V0001-T02','V0001-T03'])
    version=lib.revision(lib.read(project/'剪辑方案.md'))
    for code,clips in {'A':[[a,0,4],[b,.5,5.5]],'B':[[b,3,5],[a,1,5],[b,1,3]],
                       'C':[[a,1,2],[b,0,1],[a,3,4],[b,2,5]]}.items():
        lib.save_json(project/f'{code}.json',dict(方向=code,版本=version,画幅='16:9',镜头=clips))
    print('演示就绪。打开同目录的工作台，或先运行 查找 灯塔')
