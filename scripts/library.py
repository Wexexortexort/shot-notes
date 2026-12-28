"""Shared, file-backed catalogue. Run python -B library.py --help."""
from pathlib import Path
from datetime import datetime
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

PACKAGE = Path(__file__).resolve().parent.parent
WEB = PACKAGE / 'assets' / 'web'
TEMPLATES = PACKAGE / 'assets' / 'templates'
ROOT = Path.home() / 'ShotNotes'
PROJECTS = ROOT / '拍摄计划'
VIDEO = set('mp4 mov mkv webm avi m4v mxf mts m2ts ts insv r3d braw crm mpg mpeg 3gp lrv m2t vob wmv flv'.split())
IMAGE = set('jpg jpeg png heif heic tif tiff webp avif bmp gif dng arw raf cr2 cr3 nef orf rw2 raw srw jxl exr'.split())
AUDIO = set('wav wave mp3 m4a flac aac opus ogg wma aif aiff alac ac3 mka'.split())
MATCH = ('必要素材','镜头组合','节奏参考','声音依赖','缺项替代','适合风格')
TERMS = {'下雨':'雨天','阴雨':'雨天','树林':'森林','自驾游':'自驾','独自':'单人','一个人':'单人','酒店':'民宿','色彩':'调色','相片':'照片','片尾':'收尾'}
CATEGORIES = ('叙事手法','摄影与运镜','调色风格','剪辑手法','转场设计','视觉特效','动画设计','声音设计','字幕与版式','其他创作技巧')
TECH_TERMS = {'动效':('动画设计','字幕与版式'), '动效设计':('动画设计','字幕与版式'),
              'vfx':('视觉特效',), '特效设计':('视觉特效',), '音效':('声音设计',), '运镜':('摄影与运镜',)}
ENC = 'utf-8-sig'
FIELDS = ('技巧编号,博主,视频标题,开始时间,结束时间,技巧分类,技巧名称,适用题材,适用类型,'
          '使用环节,复用要点,拆解路径,视频链接,能解决什么问题,创作阶段,适用场景,视觉风格,拍摄条件,关联手法').split(',')


def data_argument(parser):
    parser.add_argument('--data', default=os.environ.get('SHOT_NOTES_HOME') or str(ROOT),
                        help='仓库外的本地手记目录，默认使用 SHOT_NOTES_HOME 或用户目录下的 ShotNotes')


def configure(location):
    global ROOT, PROJECTS
    target = Path(location).expanduser().resolve()
    if target.is_relative_to(PACKAGE) or PACKAGE.is_relative_to(target):
        raise ValueError('数据目录必须和 Skill 分开，不能互相包含')
    if any((item/'.git').exists() for item in (target, *target.parents)):
        raise ValueError('请使用 Git 工作区之外的私人数据目录')
    for name in ('博主', '拍摄计划', '技巧索引.csv', '收藏.json', '封面'):
        if (target/name).resolve() != target/name:
            raise ValueError('手记顶层不接受链接路径')
    ROOT = target
    PROJECTS = ROOT/'拍摄计划'


def initialize():
    index = ROOT/'技巧索引.csv'
    if ROOT.is_dir() and any(ROOT.iterdir()) and not index.exists():
        raise ValueError('请选择空目录或已有手记库')
    if index.exists():
        with index.open(encoding=ENC,newline='') as f:
            if next(csv.reader(f),[]) != FIELDS:
                raise ValueError('现有索引格式不同，请另选目录')
    else:
        ROOT.mkdir(exist_ok=True, parents=True)
        with index.open('x',encoding=ENC,newline='') as f:
            csv.writer(f).writerow(FIELDS)
    for directory in (ROOT/'博主', PROJECTS):
        directory.mkdir(exist_ok=True)


def local_media(directory, raw, formats):
    if not raw or raw.startswith(('/', '\\')) or ':' in raw or '..' in Path(raw).parts:
        return None
    candidate = directory/raw
    if (candidate.suffix.lower()[1:] in formats and candidate.resolve() == candidate
            and candidate.is_relative_to(ROOT) and candidate.is_file()):
        return candidate
    return None


def documents():
    for doc in sorted((ROOT/'博主').glob('*/*/拆解.md')):
        if doc.resolve() != doc:
            raise ValueError('拆解目录不接受链接路径')
        yield doc


def sync_index():
    """Build the CSV from validated cards. Keep the previous index on any failure."""
    import tempfile
    rows = []
    for file in documents():
        doc = read(file)
        title = field(doc,'视频标题')
        author = file.parent.parent.name
        if not title or field(doc,'博主') != author or '〈' in doc:
            raise ValueError(f'{file.parent.name} 请补全作品信息、核对博主并移除占位符')
        parts = re.split(r'^### (V\d+-T\d+)\s*·\s*([^\n]+)\n', doc, flags=re.M)
        if len(parts) == 1:
            raise ValueError(f'{title} 未找到技巧卡，先完成拆解再同步')
        for i in range(1, len(parts), 3):
            tid, label, body = parts[i:i+3]
            body = re.split(r'^## ',body,flags=re.M)[0]
            start, _, end = field(body,'开始时间 / 结束时间').partition('/')
            row = {key:field(body,key) for key in FIELDS}
            row.update(技巧编号=tid,博主=author,视频标题=title,开始时间=start.strip(),
                       结束时间=end.strip(),技巧名称=label.strip(),拆解路径=file.relative_to(ROOT).as_posix(),
                       视频链接=field(doc,'视频链接'))
            for key,value in row.items():
                if not value and key not in ('视频链接','视觉风格','拍摄条件','关联手法'):
                    raise ValueError(f'{tid} 缺少{key}')
                if value.startswith(('=', '+', '-', '@', '\t', '\r')):
                    raise ValueError(f'{tid} 请用普通文字开头填写{key}，避免表格执行公式')
            rows.append(row)
    index = ROOT/'技巧索引.csv'
    with index.open(encoding=ENC,newline='') as f:
        missing = {r['技巧编号'] for r in csv.DictReader(f)} - {r['技巧编号'] for r in rows}
    if missing:
        raise ValueError('存在失联技巧，未更新索引。请核对 '+ '、'.join(sorted(missing)))
    works, issues = catalogue(rows)
    if issues:
        raise ValueError('\n'.join(issues))
    with tempfile.NamedTemporaryFile(mode='w',encoding=ENC,newline='',dir=ROOT,delete=False) as tmp:
        writer = csv.DictWriter(tmp, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp.name,index)
    print(f'同步完成，{len(works)} 部作品，{len(rows)} 条技巧')


def read(path):
    return path.read_text(ENC) if path.is_file() else ''


def seconds(s):
    if not re.fullmatch(r'(?:\d+:)?[0-5]?\d:[0-5]\d(?:\.\d+)?',str(s)):
        raise ValueError('时间码应为 时:分:秒 或 分:秒，可加小数')
    total = 0
    for part in str(s).split(':'):
        total = total * 60 + float(part)
    return total


def clock(n):
    n = round(n)
    return (f'{n//3600}:' if n >= 3600 else '') + f'{n//60%60:02}:{n%60:02}'


def field(text, name):
    found = re.search(r'^\|\s*'+re.escape(name)+r'\s*\|\s*(.*?)\s*\|', text, re.M)
    return found[1].strip() if found else ''


def catalogue(rows=None):
    from urllib.parse import unquote
    if rows is None:
        with (ROOT/'技巧索引.csv').open(encoding=ENC, newline='') as stream:
            rows = list(csv.DictReader(stream))
    issues, works, seen = [], [], set()
    byid = {r['技巧编号']:r for r in rows}
    if len(rows) != len(byid):
        issues.append('索引存在重复技巧编号')
    for file in documents():
        relative = file.relative_to(ROOT).as_posix()
        vid, _, slug = file.parent.name.partition('_')
        if not re.fullmatch(r'V\d+', vid) or any(w['id']==vid for w in works):
            issues.append(f'目录编号无效或重复 {relative}')
            continue
        author = file.parent.parent.name
        doc = read(file)
        title = field(doc,'视频标题') or slug
        date = field(doc,'发布日期 / 归档日期').split('/')[0].strip()
        dur = re.search(r'\d+:\d\d:\d\d(?:\.\d+)?',field(doc,'时长 / 画幅'))
        length = seconds(dur[0]) if dur else 0
        if not length:
            issues.append(f'{vid} 请填写正数时长（时:分:秒）')
        local = field(doc,'本地素材').split('`')
        source = local_media(file.parent, local[1] if len(local)>1 else local[0], VIDEO)
        playable = source is not None
        cover = local_media(ROOT/'封面',vid+'.jpg',{'jpg'})
        name = slug.replace('_',' · ') or title
        parts = re.split(r'^### (V\d+-T\d+)\s*·\s*([^\n]+)\n',doc,flags=re.M)
        tech, frames = [], []
        for i in range(1,len(parts),3):
            tid, label, body = parts[i:i+3]
            body = re.split(r'^## ',body,flags=re.M)[0].strip().removesuffix('---').strip()
            if tid in seen or not tid.startswith(vid+'-') or tid not in byid:
                issues.append(f'{tid} 编号重复、归档不符或未进索引')
                continue
            seen.add(tid)
            row = byid[tid]
            try:
                start, end = [seconds(row[key]) for key in ('开始时间','结束时间')]
                if not (0 <= start < end <= length):
                    raise ValueError()
            except ValueError:
                issues.append(f'{tid} 时间码越界或无效')
                continue
            if (row['技巧名称'] != label.strip() or row['拆解路径'].replace('\\','/') != relative
                    or row['博主'] != author or row['视频标题'] != title):
                issues.append(f'{tid} 核对标题、作者、编号和路径')
            tc = field(body,'开始时间 / 结束时间').replace(' ','')
            if tc and tc != row['开始时间']+'/'+row['结束时间']:
                issues.append(f'{tid} 起止时间不同步')
            for key in ('能解决什么问题','适用场景','适用类型','技巧分类','适用题材','使用环节','创作阶段','复用要点','视觉风格','拍摄条件'):
                if field(body,key) != row[key]:
                    issues.append(f'{tid} {key} 未同步')
            related = row.get('关联手法', '') or ''
            if field(body,'关联手法') != related:
                issues.append(f'{tid} 关联手法未同步')
            groups = [row['技巧分类'], *(related.split('｜') if related else [])]
            if any(name not in CATEGORIES for name in groups) or len(groups) != len(set(groups)):
                issues.append(f'{tid} 分类无效或重复，请核对标签表')
            fit = dict(re.findall(r'^- ('+'|'.join(MATCH)+r')\s+([^\n]+)', body, re.M))
            if len(fit)!=len(MATCH):
                issues.append(f'{tid} 素材匹配信息不全')
            clean = re.sub(r'^(\*\*.*?\*\*.*\n)?\s*(\|.*\n)+','',body).strip()
            tech.append(dict(row,id=tid,vid=vid,short=name.split(' · ')[0],text=clean,
                             start=start,end=end,fit=fit))
        # Images can be inside a technique or in a separate keyframe section.
        for match in re.finditer(r'!\[([^\]]*)\]\(([^)\n]+)\)',doc):
            alt, ref = match.groups()
            img = local_media(file.parent, unquote(ref), {'jpg','jpeg','png','webp'})
            if img is None:
                issues.append(f'{vid} 图片不可用 {ref}')
                continue
            if any(f['file']==img for f in frames):
                continue
            line = doc[match.end():].lstrip().split('\n',1)[0]
            prev = doc[:match.start()].rstrip().split('\n')[-1]
            ids = re.findall(vid+r'-T\d+',doc[:match.start()])
            tid = ids[-1] if ids and ids[-1] in seen else ''
            t = re.search(r'(?:\d+:)?\d{1,2}:\d\d(?:\.\d+)?', line+' '+prev)
            sec = seconds(t[0]) if t else next((x['start'] for x in tech if x['id']==tid),0)
            fid = vid+'-F'+img.stem.split('_')[0]
            if not re.fullmatch(r'V\d+-F\d+',fid) or any(f['id']==fid for f in frames):
                fid = vid+'-F'+hashlib.sha256(ref.encode()).hexdigest()[:10]
            frames.append(dict(id=fid,tech=tid,vid=vid,short=name.split(' · ')[0],
                               name=alt,src='/image/'+fid,file=img,time=clock(sec),at=sec))
        for x in tech:
            x['frames'] = [f['id'] for f in frames if f['tech']==x['id']]
        works.append(dict(id=vid,title=title,name=name,short=name.split(' · ')[0],author=author,
                          duration=clock(length) if length else '—',length=length,date=date,
                          n=len(tech),path=relative,source=source if playable else None,
                          cover='/image/'+vid if cover else (frames[0]['src'] if frames else ''),
                          doc=doc,summary=read(file.parent.parent/'博主风格总结.md'),tech=tech,frames=frames))
    for missing in sorted(byid.keys()-seen):
        issues.append(missing+' 缺少对应技巧卡')
    return works,issues


def cards(works):
    return [t for w in works for t in w['tech']]


def search(works, words, stage='', category=''):
    """Rank literal terms. Suitability is evaluated by the reviewing agent."""
    scored = []
    for t in cards(works):
        if stage and stage not in t['创作阶段']:
            continue
        related = t.get('关联手法') or ''
        if category and category != t['技巧分类'] and category not in related.split('｜'):
            continue
        main = related+' '+' '.join(str(t[k]) for k in ('id','能解决什么问题','技巧名称','适用题材','适用场景','技巧分类','拍摄条件','视觉风格','适用类型','使用环节'))
        full = main+' '+t['text']+' '+t['视频标题']+' '+t['博主']
        score = 0
        for word in words:
            options = [word.lower(),TERMS.get(word,word).lower(),*TECH_TERMS.get(word.lower(),())]
            score += max(5 if x in main.lower() else 2 if x in full.lower() else 0 for x in options)
        if score or not words:
            scored.append((score,t))
    return [t for _,t in sorted(scored,key=lambda row:-row[0])]


def project_path(key, create=False):
    key = key.strip()
    if (not re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]{1,100}',key)
            or key.startswith('.') or key.endswith('.') or re.match(r'^(?:CON|PRN|AUX|NUL|COM\d|LPT\d)(?:\.|$)', key, re.I)):
        raise ValueError('无效的项目名')
    dest = PROJECTS/key
    if dest.resolve() != dest:
        raise ValueError('项目路径越界')
    if not create and not dest.is_dir():
        raise ValueError('项目不存在')
    return dest


def read_json(file, default):
    return json.loads(read(file)) if file.is_file() else default


def save_json(file, data):
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=file.parent,delete=False) as tmp:
        json.dump(data,tmp,ensure_ascii=False,indent=2)
        tmp.write('\n')
    os.replace(tmp.name,file)


def create_project(name, topic='', location='', post=False):
    path = project_path(name,True)
    path.mkdir(parents=True,exist_ok=False)
    stage = '待盘点' if post else '前期策划'
    todo = '确认素材目录，逐文件盘点并查看画面与声音。' if post else '选少量场景，写一份镜头、口播或互动、收音和转场速查。'
    text = (f'# {name}\n\n- 当前阶段　{stage}\n- 题材与目标　{topic or "待补充"}\n'
            f'- 场景与时间　{location or "待补充"}\n- 人员、设备和限制　待补充\n'
            f'- 明确偏好与禁用项　未指定\n- 最新进展　已建档\n- 下一步　{todo}\n\n'
            '## 工作记录\n\n按日期追加已做决定、核验范围、剩余问题和产物位置。方向选择以本项目的「选择记录.json」为准。\n')
    (path/'项目.md').write_text(text,encoding='utf8')
    if not post:
        draft = read(TEMPLATES/'拍摄计划.md').split('\n---\n')[0].strip()
        draft = draft.replace('〈项目名称〉',name).replace('〈按行程顺序列场景、关键时段〉',location or '待补充')
        draft = draft.replace('〈希望保留和避免的感觉〉',topic or '待补充')
        (path/'拍摄方案.md').write_text(draft+'\n',encoding='utf8')
    return path


def options(text):
    return {m[1]:m[2].strip() for m in re.finditer(r'^## ([A-Z])\s*·\s*([^\n]+)',text,re.M) if '〈' not in m[2]}


def revision(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def choose(path, code, note, expected=None):
    text = read(path/'剪辑方案.md')
    if expected is not None and expected != revision(text):
        raise ValueError('方案有更新，请刷新重新核对')
    names = options(text)
    sections = re.split(r'^## [A-Z]\s*·[^\n]*', text, flags=re.M)[1:]
    if (code not in names or len(names)<2 or '〈' in text or len(names)!=len(sections)
            or any(not part.strip() for part in sections)):
        raise ValueError('请先准备至少两个完整方向，移除模板占位符')
    file = path/'选择记录.json'
    history = read_json(file,[])
    history.append(dict(时间=datetime.now().isoformat(timespec='seconds'),主方向=code,
                        方案=names[code],调整=note,版本=revision(text)))
    save_json(file,history)


def status(path):
    proposal = read(path/'剪辑方案.md')
    decision = read_json(path/'选择记录.json',[])
    if decision and decision[-1]['版本']==revision(proposal):
        last = decision[-1]
        return f"已选 {last['主方向']} · {last['方案']}　{last['调整']}"
    if decision:
        return '方案已变更，需核对原选择'
    if proposal:
        return '待选择方向' if len(options(proposal))>=2 and '〈' not in proposal else '方案拟定中'
    return '尚未选择剪辑方向'

COLUMNS = ['素材编号','相对路径','类别','字节','修改时间','探测','时长秒','分辨率','帧率','编码','像素格式','色彩标记','音轨','设备','拍摄时间','画面审看','声音审听','内容与质量','可用区间','限制与缺口']


def scan_file(args):
    root, file, previous = args
    rel = file.relative_to(root).as_posix()
    suffix = file.suffix[1:].lower()
    kind = '视频' if suffix in VIDEO else '图片' if suffix in IMAGE else '音频' if suffix in AUDIO else '其他'
    item = dict.fromkeys(COLUMNS,'')
    item.update(相对路径=rel,类别=kind,画面审看='待看',声音审听='待听')
    try:
        stat = file.stat()
        item.update(字节=str(stat.st_size),修改时间=str(stat.st_mtime_ns))
    except OSError:
        item['探测']='文件不可读'
    key = media_id(root,rel,item['字节'],item['修改时间'])
    item['素材编号']=key
    if item['探测']:
        return item
    if key in previous and previous[key]['探测'] in ('已读参数','待判别'):
        return {**previous[key],'相对路径':rel}
    if kind=='其他':
        item.update(探测='待判别',画面审看='待判别',声音审听='待判别')
        return item
    try:
        args = ['ffprobe','-v','error','-protocol_whitelist','file','-show_entries',
            'stream=codec_type,width,height,r_frame_rate,codec_name,pix_fmt,color_space,color_transfer,color_primaries:format=duration:format_tags=model,creation_time,com.apple.quicktime.model',
            '-of','json',str(file)]
        result = subprocess.run(args,capture_output=True,check=True,timeout=45)
        data = json.loads(result.stdout)
        streams = data.get('streams',[])
        vid = next((s for s in streams if s.get('codec_type')=='video'),{})
        audio = [s.get('codec_name','?') for s in streams if s.get('codec_type')=='audio']
        fmt = data.get('format',{})
        tags = fmt.get('tags',{})
        if (kind=='音频' and not audio) or (kind!='音频' and not vid):
            raise ValueError('无期望的轨道')
        item.update(探测='已读参数',时长秒=fmt.get('duration',''),音轨=' / '.join(audio) or '无',
                    设备=tags.get('model',tags.get('com.apple.quicktime.model','')),拍摄时间=tags.get('creation_time',''))
        if not audio:
            item['声音审听']='无音轨'
        if kind=='音频':
            item['画面审看']='不适用'
        else:
            item.update(分辨率=f"{vid.get('width')}×{vid.get('height')}",帧率=vid.get('r_frame_rate','') if kind=='视频' else '',
                        编码=vid.get('codec_name',''),像素格式=vid.get('pix_fmt',''),
                        色彩标记='/'.join(vid.get(k,'?') for k in ('color_primaries','color_transfer','color_space')))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        item['探测']='需复核 '+type(exc).__name__
    return item


def media_id(root, rel, size, mtime):
    return 'M'+hashlib.sha256(f'{root}|{rel}|{size}|{mtime}'.encode()).hexdigest()[:12]


def latest_inventory(path):
    return max(path.glob('盘点-*.csv'),default=None)


def inventory(path, source):
    sources = source if isinstance(source, (list,tuple)) else [source]
    roots = list(dict.fromkeys(Path(s).resolve(strict=True) for s in sources))
    for root in roots:
        if not root.is_dir() or path.resolve().is_relative_to(root) or root.is_relative_to(ROOT/'博主'):
            raise ValueError('指定实拍文件夹，避免包含项目记录目录')
        if any(p != root and root.is_relative_to(p) for p in roots):
            raise ValueError('实拍目录有重叠，只需传入上层目录')
    last = latest_inventory(path)
    previous = {}
    if last:
        with last.open(encoding=ENC,newline='') as s:
            previous = {r['素材编号']:r for r in csv.DictReader(s)}
    files, warnings = [], []
    for root in roots:
        for directory, folders, names in os.walk(root,onerror=lambda e:warnings.append(str(e))):
            for name in folders[:]:
                p = Path(directory)/name
                if name=='.git' or p.is_symlink() or getattr(p, 'is_junction', lambda: False)():
                    folders.remove(name)
                    warnings.append('跳过链接或版本目录 '+str(p))
            for name in names:
                p=Path(directory)/name
                if p.is_symlink() or name.lower()=='.env' or name.lower().startswith('.env.'):
                    warnings.append('跳过链接或环境配置 '+str(p.parent))
                    continue
                files.append((root,p))
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out = path/f'盘点-{stamp}.csv'
    with ThreadPoolExecutor(max_workers=3) as pool:
        items=list(pool.map(scan_file,[(root,p,previous) for root,p in sorted(files)]))
    if len(roots)>1:
        for (root,_),item in zip(sorted(files),items):
            item['相对路径']=f"卡{roots.index(root)+1}/"+item['相对路径']
    if not items and not warnings:
        raise ValueError('目录中未找到文件，请核对位置')
    with out.open('x',encoding=ENC,newline='') as s:
        writer=csv.DictWriter(s,fieldnames=COLUMNS)
        writer.writeheader()
        for item in items:
            writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v)
                             for k,v in item.items()})
    current={r['素材编号'] for r in items}
    report = ['\n'.join(f'素材根目录 卡{i}　{r}' for i,r in enumerate(roots,1)),f'总计 {len(items)} 项，新增或变化 {len(current-previous.keys())} 项，未再出现或被替代 {len(previous.keys()-current)} 项。',
              '上次有、本次未出现的编号　'+('、'.join(sorted(previous.keys()-current)) or '无'),
              '参数读取无法代替内容审看。其他文件请逐项判别。',*warnings]
    with out.with_suffix('.txt').open('x',encoding='utf8') as s:
        s.write('\n'.join(report)+'\n')
    print(out.name,report[1])
    print(coverage(path))
    if warnings:
        print('存在目录或文件读取限制，详见同名 txt。')


def coverage(path):
    file=latest_inventory(path)
    if not file:
        return '未盘点实拍素材'
    with file.open(encoding=ENC,newline='') as s:
        rows=list(csv.DictReader(s))
    ok = sum(r['探测']=='已读参数' for r in rows)
    seen = sum(r['画面审看'] in ('已看','不适用') and r['声音审听'] in ('已听','无音轨') and
               bool(r['内容与质量'].strip()) and r['探测']=='已读参数' for r in rows)
    other = sum(r['探测']=='待判别' for r in rows)
    return f'{len(rows)} 项 · 已读参数 {ok} · 已记录审看 {seen} · 其他 {other} · 需复核 {len(rows)-ok-other}'


def run():
    cmd = argparse.ArgumentParser(description='镜头手记 · 无需网页即可工作')
    data_argument(cmd)
    subs=cmd.add_subparsers(dest='cmd',required=True)
    for key in ['初始化','演示','同步','检查','接手']:
        subs.add_parser(key)
    s=subs.add_parser('查找')
    s.add_argument('terms',nargs='*')
    s.add_argument('--分类',choices=CATEGORIES,default='',help='按主类或关联手法筛选')
    s.add_argument('--阶段',default='')
    s.add_argument('--条数',type=int,default=6)
    for key in ['新建','盘点','选择','粗剪']:
        p=subs.add_parser(key)
        p.add_argument('name')
        if key=='新建':
            p.add_argument('--场景',default='')
            p.add_argument('--题材',default='')
            p.add_argument('--拍后',action='store_true')
        if key=='盘点':
            p.add_argument('folder',nargs='+')
        if key=='粗剪':
            p.add_argument('plan', help='项目目录中的剪辑单 JSON 文件名')
        if key=='选择':
            p.add_argument('code')
            p.add_argument('--调整',default='')
    args=cmd.parse_args()
    configure(args.data)
    if args.cmd=='演示':
        from demo import populate
        populate(sys.modules[__name__])
    elif args.cmd=='初始化':
        initialize()
        print('手记目录', ROOT)
    elif not (ROOT/'技巧索引.csv').is_file():
        cmd.error('请先用同一个 --data 路径运行 初始化')
    elif args.cmd=='同步':
        sync_index()
    elif args.cmd=='粗剪':
        from cut import render
        render(sys.modules[__name__], project_path(args.name), args.plan)
    elif args.cmd=='新建':
        print(create_project(args.name,args.题材,args.场景,args.拍后))
    elif args.cmd=='盘点':
        inventory(project_path(args.name),args.folder)
    elif args.cmd=='选择':
        dest=project_path(args.name)
        choose(dest,args.code,args.调整)
        print(status(dest))
    elif args.cmd=='接手':
        print('先读 SKILL.md。库内收藏',read_json(ROOT/'收藏.json',[]))
        projects=sorted([p for p in PROJECTS.glob('*') if p.is_dir() and not p.name.startswith('.')],
                        key=lambda p:max([p.stat().st_mtime]+[f.stat().st_mtime for f in p.iterdir() if f.is_file()]),reverse=True)
        if not projects:
            print('目前没有创作项目。可直接讨论拍摄场景或指定实拍目录。')
        for p in projects:
            print('\n',p.name,coverage(p),status(p),sep='\n')
            proposal = read(p/'剪辑方案.md')
            if proposal:
                print('当前方案版本',revision(proposal))
            latest=latest_inventory(p)
            if latest:
                print('本次盘点',latest.name,latest.with_suffix('.txt').name)
            checklist=read(p/'拍摄方案.md')
            if checklist:
                checks=re.findall(r'^[-*] \[([xX ])\] ',checklist,re.M)
                print('拍摄清单', '草稿待填' if '〈' in checklist else f'完成 {len(checks)-checks.count(" ")} / {len(checks)}')
            print('已有文档','、'.join(f.name for f in sorted(p.glob('*.md'))))
            print(read(p/'项目.md')[:1000] or '旧项目，先看拍摄方案.md')
            print('已选参考',read_json(p/'参考.json',[]))
    else:
        works,issues=catalogue()
        if args.cmd=='检查':
            print(f"{len(works)} 部作品，{len(cards(works))} 条技巧，{sum(len(w['frames']) for w in works)} 张关键帧")
            for w in works:
                print(w['id'],w['name'], '原片可用' if w['source'] else '原片离线')
            for msg in issues:
                print(msg)
            return int(bool(issues))
        if issues:
            cmd.error('存在未同步或无效记录，请先运行 检查 和 同步')
        if not args.terms and not args.分类:
            cmd.error('查找时请给出关键词或 --分类')
        found=search(works,args.terms,args.阶段,args.分类)
        for row in found[:max(args.条数,1)]:
            groups='｜'.join(filter(None,[row['技巧分类'],row.get('关联手法')]))
            print(row['id'],groups,row['技巧名称'],row['开始时间']+'–'+row['结束时间'],row['拆解路径'])
            print('  ',row['复用要点'])
            tip = re.search(r'^\*\*复现建议\*\*\s*([^\n]+)',row['text'],re.M)
            if tip:
                print('  复现建议',tip[1])
            print('  ',' · '.join(k+' '+v for k,v in row['fit'].items()))
        if not found:
            print('未命中，请拆成场景词、问题或手法分别检索。')


if __name__=='__main__':
    try:
        sys.exit(run())
    except (ValueError,OSError,csv.Error) as exc:
        sys.exit(str(exc))
