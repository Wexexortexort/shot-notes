"""Run end-to-end in a NEW, user-specified directory. Preserve results for inspection."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import library as lib
import server


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*args, fails='', data=None):
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(lib.PACKAGE/'scripts'/'library.py'),
                             '--data', str(data or lib.ROOT), *map(str,args)],
                            capture_output=True,encoding='utf8',timeout=120)
    if fails:
        require(result.returncode != 0 and fails in result.stderr, f'{args[0]} expected error {fails}')
    else:
        require(result.returncode == 0, result.stderr)
    return result.stdout


def exercise_web():
    with server.make_server(0) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            base = f'http://127.0.0.1:{http.server_port}'
            opener = build_opener(ProxyHandler({}))
            def call(route, data=None, origin=base):
                req = Request(base+route, data=json.dumps(data).encode() if data else None,
                              headers={'Content-Type':'application/json','Origin':origin})
                with opener.open(req,timeout=8) as response:
                    return json.load(response)
            state = call('/api/data')
            require(not state['issues'] and len(state['works'])==1, 'catalogue')
            require(str(lib.ROOT) not in json.dumps(state,ensure_ascii=False).replace('\\\\','\\'), 'path in UI')
            plan = state['plans'][0]
            doc = plan['docs']['拍摄方案']
            require(doc['html'].count('data-check=')==4, 'checklist')
            data = dict(name=plan['name'],index=0,enabled=True,version=doc['version'])
            require(call('/api/check',data)['version']!=doc['version'], 'checklist version')
            for body,origin,status in [(data,base,400),(data,'null',403)]:
                try:
                    call('/api/check',body,origin)
                except HTTPError as error:
                    require(error.code==status,'stale edit or origin')
                else:
                    raise AssertionError('unsafe write')
            saved = dict(name=plan['name'],id='V0001-T01',enabled=True)
            require(call('/api/save',saved)['ids']==['V0001-T01'],'save')
            require(call('/api/ref',dict(saved,id='V0001-F001'))['ids'][-1]=='V0001-F001','reference')
            req = Request(base+'/video/V0001',headers={'Range':'bytes=0-31'})
            with opener.open(req,timeout=8) as response:
                require(response.status==206 and len(response.read())==32,'seek')
            require(len(plan['docs']['剪辑方案']['options'])==3,'options')
        finally:
            http.shutdown()
            thread.join(5)


def main():
    if len(sys.argv)!=2:
        sys.exit('Pass a new output directory outside any Git working tree')
    lib.configure(sys.argv[1])
    if lib.ROOT.exists():
        sys.exit('Use a new directory for each run')
    run('初始化',data=lib.PACKAGE/'private',fails='不能互相包含')
    run('演示')
    run('演示',fails='新的空目录')
    run('初始化')
    run('同步')
    require('3 条技巧' in run('检查'), 'index')
    require(run('查找','--分类','视觉特效').count('V0001-T')==2,'related category')
    require('V0001-T03' in run('查找','动效','--阶段','现场拍摄'),'alias')
    require(lib.local_media(lib.ROOT,'../oops.mp4',lib.VIDEO) is None, 'path traversal')
    project = lib.project_path('等一阵风')
    exercise_web()
    print('OK · catalogue, search, replay, checklist and local-only writes')
    run('粗剪',project.name,'A.json',fails='尚未选定')
    for code, seconds in [('A',9),('B',8),('C',6)]:
        run('选择',project.name,code)
        if code=='A':
            run('粗剪',project.name,'B.json',fails='版本不符')
        run('粗剪',project.name,code+'.json')
        output, = project.glob(f'粗剪-{code}-*.mp4')
        probe = subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration',
                                         '-of','json',str(output)])
        duration = float(json.loads(probe)['format']['duration'])
        require(abs(duration-seconds)<.1, 'duration')
        subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(output),'-f','null','-'],check=True)
        print(f'OK · {code} · {duration:.2f}s · full decode')
    source = lib.ROOT/'模拟实拍'/'日间.mp4'
    source.touch()
    run('粗剪',project.name,'C.json',fails='源文件已变化')
    with (project/'剪辑方案.md').open('a',encoding='utf8') as stream:
        stream.write('\n测试修订\n')
    run('粗剪',project.name,'C.json',fails='尚未选定')
    run('新建','声音练习','--拍后')
    work=lib.project_path('声音练习')
    audio=lib.ROOT/'含音轨样本'
    audio.mkdir()
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',str(source),'-f','lavfi','-i',
                    'anoisesrc=color=pink:amplitude=0.01:duration=6:seed=5','-c:v','copy','-c:a','aac',
                    str(audio/'test.mp4')],check=True)
    run('盘点',work.name,audio,source.parent)
    with lib.latest_inventory(work).open(encoding=lib.ENC,newline='') as stream:
        rows=list(csv.DictReader(stream))
    require(len(rows)==3 and '已记录审看 0' in lib.coverage(work),'coverage')
    keys=[next(row['素材编号'] for row in rows if row['音轨']==tag) for tag in ('aac','无')]
    (work/'剪辑方案.md').write_text('## A · 先有声\n先听后静\n## B · 先静音\n先静后听\n',encoding='utf8')
    run('选择',work.name,'A')
    version=lib.revision(lib.read(work/'剪辑方案.md'))
    lib.save_json(work/'test.json',dict(方向='A',版本=version,画幅='9:16',镜头=[[k,1,2] for k in keys]))
    run('粗剪',work.name,'test.json')
    output,=work.glob('粗剪-*.mp4')
    wave=subprocess.check_output(['ffmpeg','-v','error','-i',str(output),'-vn','-ac','1','-ar','8000',
                                  '-f','s16le','-'])
    require(any(wave[:15000]) and not any(wave[20000:]),'sound and silence')
    run('新建','拍前测试','--题材','静物','--场景','窗边')
    require('拍摄速查' in lib.read(lib.project_path('拍前测试')/'拍摄方案.md'),'project template')
    require('方案已变更' in run('接手'),'stale choice')
    index=lib.ROOT/'技巧索引.csv'
    before=index.read_bytes()
    doc=next(lib.documents())
    with doc.open('a',encoding='utf8') as stream:
        stream.write('\n### V0001-T04 · 不完整卡片\n\n正文\n')
    run('同步',fails='缺少')
    require(index.read_bytes()==before,'index preserved')
    print('OK · choice gates, source changes, multi-root, sound, silence, new project and invalid index')


if __name__=='__main__':
    main()
