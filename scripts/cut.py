"""Render an explicitly selected local edit decision list as a new SDR review copy."""
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess


def inventory_map(lib, project):
    latest = lib.latest_inventory(project)
    if not latest:
        raise ValueError('先盘点全部实拍目录')
    roots = [Path(p) for p in re.findall(r'^素材根目录 卡\d+　(.+)$',
                                        lib.read(latest.with_suffix('.txt')), re.M)]
    if not roots:
        raise ValueError('缺少盘点根目录，请重新盘点')
    with latest.open(encoding=lib.ENC, newline='') as stream:
        return roots, {r['素材编号']:r for r in csv.DictReader(stream)}


def verify_source(lib, roots, row):
    if row['类别'] != '视频' or row['探测'] != '已读参数':
        raise ValueError('粗剪只接受已探测的视频')
    if any(tag in row['色彩标记'].lower() for tag in ('smpte2084', 'arib-std-b67','bt2020')):
        raise ValueError('请先为 HDR 或广色域素材准备经核对的 SDR 代理')
    rel = row['相对路径']
    if len(roots) > 1:
        prefix, _, rel = rel.partition('/')
        if not re.fullmatch(r'卡[1-9]\d*',prefix) or int(prefix[1:]) > len(roots):
            raise ValueError('存储卡编号无效')
        root = roots[int(prefix[1:])-1]
    else:
        root = roots[0]
        if rel.startswith(("'=", "'+", "'-", "'@", "'\t", "'\r")):
            rel = rel[1:]
    source = root/rel
    if (not root.is_absolute() or source.resolve() != source or not source.is_relative_to(root)
            or source.is_relative_to(lib.ROOT/'博主') or source.suffix.lower()[1:] not in lib.VIDEO):
        raise ValueError('路径异常，或引用了参考片')
    stat = source.stat()
    if lib.media_id(root,rel,stat.st_size,stat.st_mtime_ns) != row['素材编号']:
        raise ValueError('源文件已变化，请重新盘点并核实切点')
    return source


def render(lib, project, name):
    if not re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]+\.json',name) or (project/name).is_symlink():
        raise ValueError('请指定项目内的剪辑单文件名')
    choices = lib.read_json(project/'选择记录.json', [])
    proposal = lib.read(project/'剪辑方案.md')
    version = lib.revision(proposal)
    if not choices or choices[-1]['版本'] != version:
        raise ValueError('当前方案尚未选定，不能开始剪辑')
    plan = lib.read_json(project/name, {})
    code = choices[-1]['主方向']
    if (not isinstance(plan,dict) or plan.get('方向') != code or plan.get('版本') != version
            or code not in lib.options(proposal)):
        raise ValueError('剪辑单与已选方向或版本不符')
    shots = plan.get('镜头')
    if not isinstance(shots,list) or not 1 <= len(shots) <= 60:
        raise ValueError('每版需要 1 至 60 段，长片请分段或用时间线工具')
    roots, rows = inventory_map(lib,project)
    args = ['ffmpeg','-hide_banner','-nostdin','-loglevel','error','-n']
    width, height = (720,1280) if plan.get('画幅') == '9:16' else (1280,720)
    if plan.get('画幅','16:9') not in ('16:9','9:16'):
        raise ValueError('画幅请使用 16:9 或 9:16')
    filters, tracks, log = [], [], []
    cursor = 0.0
    for i, shot in enumerate(shots):
        if not isinstance(shot,list) or len(shot)!=3 or not isinstance(shot[0],str) or shot[0] not in rows:
            raise ValueError(f'第 {i+1} 段须写入最新盘点编号、入点秒、出点秒')
        key, start, end = shot
        row = rows[key]
        source = verify_source(lib,roots,row)
        if (type(start) not in (int,float) or type(end) not in (int,float)
                or not 0 <= start < end <= float(row['时长秒']) or end-start < 1/24):
            raise ValueError(f'第 {i+1} 段源时间越界或短于一帧')
        length = end-start
        args += ['-protocol_whitelist','file','-ss',str(start),'-t',str(length),'-i',str(source)]
        filters.append(f'[{i}:v:0]setpts=PTS-STARTPTS,fps=24,scale={width}:{height}:'
                       f'force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,'
                       f'setsar=1,format=yuv420p[v{i}]')
        audio = ('anullsrc=r=48000:cl=stereo' if row['音轨']=='无'
                 else f'[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad')
        filters.append(f'{audio},atrim=duration={length},asetpts=PTS-STARTPTS[a{i}]')
        tracks.append(f'[v{i}][a{i}]')
        log.append(f'| {cursor:.3f}–{cursor+length:.3f} | {key} | {start}–{end} |')
        cursor += length
    filters.append(''.join(tracks)+f'concat=n={len(tracks)}:v=1:a=1[v][a]')
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    output = project/f'粗剪-{code}-{stamp}.mp4'
    args += ['-filter_complex',';'.join(filters),'-map','[v]','-map','[a]','-map_metadata','-1',
             '-map_chapters','-1','-c:v','libx264','-crf','19','-preset','fast','-c:a','aac',
             '-movflags','+faststart',str(output)]
    if subprocess.run(args).returncode:
        raise ValueError('粗剪失败，请检查 FFmpeg 和源文件。不要交付未完成的视频')
    info = subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type:format=duration',
                           '-of','json',str(output)],capture_output=True)
    data = json.loads(info.stdout)
    if (info.returncode or {s['codec_type'] for s in data.get('streams',[])} != {'audio','video'}
            or abs(float(data['format']['duration'])-cursor) > 0.12+len(shots)/24):
        raise ValueError('输出轨道或时长异常，需人工复核')
    record = project/'剪辑记录.md'
    if record.is_symlink():
        raise ValueError('记录不能是链接文件')
    with record.open('a',encoding='utf8') as stream:
        stream.write(f'\n## {stamp} · {code} · {version}\n\n{output.name} · {width}×{height} · 24 fps\n\n'
                     '硬切预览，保留首条音轨，缺音补静音。未调色、未加字幕特效，待回放。\n\n'
                     '| 时间线约秒 | 素材 | 源秒 |\n| --- | --- | --- |\n'+'\n'.join(log)+'\n')
    print('粗剪已生成，待回放',output.name)
