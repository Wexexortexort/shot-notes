"""Local review desk. Only catalogue media and the fixed project actions are served."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
from pathlib import Path
from html import escape, unescape
from threading import RLock
import json
import mimetypes
import os
import re
import argparse
import tempfile
import webbrowser
from markdown_it import MarkdownIt
import library as L

LOCK = RLock()
MARKDOWN = MarkdownIt('commonmark', {'html':False}).enable('table')
CHECK = re.compile(r'^(\s*[-*] \[)([ xX])(\] )', re.M)
FILES = {'/':'index.html','/index.html':'index.html','/style.css':'style.css','/app.js':'app.js','/mark.svg':'mark.svg'}
DOCS = ['项目','拍摄方案','剪辑方案','剪辑记录','复盘']


def render(text, directory, images, checklist=False):
    html = MARKDOWN.render(text)
    def link(m):
        kind, raw = m.groups()
        href=unquote(unescape(raw))
        if kind=='href' and href.startswith(('https://','http://')):
            return 'target="_blank" rel="noreferrer" '+m[0]
        dest=''
        if not re.search(r'[:\\]',href) and not href.startswith('/'):
            filename=href.split('#')[0]
            image = images.get(Path(os.path.abspath(directory/filename)))
            vid = re.search(r'(V\d+)_[^/]+/拆解\.md',filename)
            if image:
                dest=('#frame/' if kind=='href' else '/image/')+image
            elif filename.endswith('博主风格总结.md'):
                dest='#work/'+directory.name.split('_')[0]+'/author' if directory.name.startswith('V') else '#works'
            elif vid:
                dest='#work/'+vid[1]
            elif filename.endswith('技巧索引.csv'):
                dest='#tech'
            elif filename.endswith('README.md'):
                dest='#works'
            elif '拍摄计划' in filename:
                dest='#plans'
        return kind+'="'+escape(dest)+'"' if dest else 'data-offline="true"'
    html=re.sub(r'\b(href|src)="([^"]+)"',link,html)
    html=re.sub(r'<img src="/image/([\w-]+)" ([^>]+)>',r'<a href="#frame/\1"><img loading="lazy" src="/image/\1" \2></a>',html)
    if checklist:
        numbers = iter(range(len(CHECK.findall(text))))
        def task(m):
            i = next(numbers,None)
            if i is None:
                return m[0]
            checked = 'checked' if m[2].lower()=='x' else ''
            return m[1]+f'<label class="task"><input type="checkbox" data-check="{i}" {checked}>{m[3]}</label>'
        html=re.sub(r'(<li>(?:<p>)?)\[([ xX])\] (.*?)(?=</(?:p|li)>)',task,html)
    return html


def project_info(path,images):
    docs={}
    for title in DOCS:
        file=path/(title+'.md')
        if file.is_symlink():
            continue
        text=L.read(file)
        if not text:
            continue
        options=[]
        intro=text
        if title=='剪辑方案':
            parts=re.split(r'^## ([A-Z])\s*·\s*([^\n]+)\n?',text,flags=re.M)
            intro=parts[0]
            for i in range(1,len(parts),3):
                code,name,body=parts[i:i+3]
                options.append(dict(code=code,name=name,html=render(body,path,images),
                                    refs=list(dict.fromkeys(re.findall(r'V\d+-[TF]\d+',body)))))
        docs[title]=dict(html=render(intro,path,images,title=='拍摄方案'),version=L.revision(text),
                         refs=list(dict.fromkeys(re.findall(r'V\d+-[TF]\d+',intro))),
                         options=options,draft='〈' in text)
    choice=L.read_json(path/'选择记录.json',[])
    updated=max([p.stat().st_mtime for p in path.iterdir() if p.is_file()]+[path.stat().st_mtime])
    return dict(name=path.name,docs=docs,updated=updated,refs=L.read_json(path/'参考.json',[]),
                choice=choice[-1] if choice else None,status=L.status(path),coverage=L.coverage(path))


def load_data(server):
    items,issues=L.catalogue()
    media={}
    images={f['file']:f['id'] for w in items for f in w['frames']}
    for w in items:
        directory=(L.ROOT/w['path']).parent
        if w['source']:
            media['/video/'+w['id']]=w['source']
        w['source']=bool(w['source'])
        if w['cover']=='/image/'+w['id']:
            media[w['cover']]=L.ROOT/'封面'/(w['id']+'.jpg')
        for f in w['frames']:
            media[f['src']]=f.pop('file')
        doc=w['doc'].split('## 关键画面与技巧速查')[0].split('## 可复用技巧')[0]
        w['doc']=render(re.sub(r'^\|\s*本地素材\s*\|.*\n','',doc,flags=re.M),directory,images)
        w['summary']=render(w['summary'],directory.parent,images)
        for t in w['tech']:
            t['html']=render(t['text'],directory,images)
    server.media=media
    server.ids={item['id'] for w in items for item in [w,*w['tech'],*w['frames']]}
    plans=[]
    if L.PROJECTS.exists():
        for p in L.PROJECTS.iterdir():
            if p.is_dir() and not p.name.startswith('.'):
                try:
                    plans.append(project_info(L.project_path(p.name),images))
                except (OSError,ValueError,KeyError) as err:
                    issues.append(f'{p.name} 无法读取，请检查项目文件。{err}')
    return dict(works=items,plans=sorted(plans,key=lambda p:-p['updated']),
                saved=L.read_json((L.ROOT/'收藏.json'),[]),issues=issues)


def set_check(path,index,enabled,version):
    file=path/'拍摄方案.md'
    if file.is_symlink():
        raise ValueError('不支持链接文件')
    text=L.read(file)
    checks=list(CHECK.finditer(text))
    if L.revision(text)!=version or not (0<=index<len(checks)):
        raise ValueError('清单已经变化，请刷新后重试')
    pos=checks[index].start(2)
    text=text[:pos]+('x' if enabled else ' ')+text[pos+1:]
    with tempfile.NamedTemporaryFile('w',dir=path,delete=False,encoding='utf8') as temp:
        temp.write(text)
    os.replace(temp.name,file)
    return L.revision(text)


def write(server,route,data):
    key=data.get('name','')
    if route=='/api/create':
        values=[str(data.get(k,'')).strip() for k in ['name','topic','location']]
        if any(len(v)>300 or '\n' in v or '\r' in v for v in values):
            raise ValueError('请使用简短单行文字')
        try:
            return dict(name=L.create_project(*values,post=bool(data.get('post'))).name)
        except FileExistsError:
            raise ValueError('项目已存在，请打开原项目或换个名字') from None
    if route in ('/api/save','/api/ref'):
        file=(L.ROOT/'收藏.json') if route=='/api/save' else L.project_path(key)/'参考.json'
        uid=data['id']
        ids=L.read_json(file,[])
        if uid not in server.ids and uid not in ids:
            raise ValueError('参考编号不存在，请刷新')
        ids=[x for x in ids if x!=uid]
        if data['enabled']:
            ids.append(uid)
        L.save_json(file,ids)
        return dict(ids=ids)
    path=L.project_path(key)
    if route=='/api/choose':
        L.choose(path,data['code'],str(data.get('note','')).strip(),data['version'])
        return dict(status=L.status(path))
    if route=='/api/check':
        version=set_check(path,int(data['index']),data['enabled'],data['version'])
        return dict(version=version)
    raise ValueError('无法执行该操作')


def byte_range(header,length):
    if not header:
        return 0,length-1
    match=re.fullmatch(r'bytes=(\d*)-(\d*)',header.strip())
    if not match or not any(match.groups()):
        raise ValueError()
    a,b=match.groups()
    start=int(a) if a else max(0,length-int(b))
    end=min(length-1,int(b)) if a and b else length-1
    if start>end:
        raise ValueError()
    return start,end


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def allowed(self,post=False):
        host=self.headers.get('Host','')
        origin=self.headers.get('Origin','')
        if host!=f'127.0.0.1:{self.server.server_port}' or (post or origin) and origin!='http://'+host:
            self.send_error(403)
            return False
        return True

    def end_headers(self):
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','private, max-age=300' if self.path.startswith('/image/') else 'no-store')
        super().end_headers()

    def respond(self,obj,code=200):
        body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        if self.command!='HEAD':
            self.wfile.write(body)

    def do_POST(self):
        if not self.allowed(True):
            return
        try:
            n=int(self.headers.get('Content-Length',0))
            if self.headers.get_content_type()!='application/json' or not 0<n<=20000:
                raise ValueError('请求格式无效')
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):
                raise ValueError('参数无效')
            with LOCK:
                result=write(self.server,self.path,data)
            self.respond(result)
        except (ValueError,TypeError,KeyError,OSError,AttributeError) as exc:
            self.respond(dict(error=str(exc)),400)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.allowed():
            return
        route=urlsplit(self.path).path
        try:
            if route=='/api/data':
                with LOCK:
                    result=load_data(self.server)
                return self.respond(result)
            file=L.WEB/FILES[route] if route in FILES else self.server.media.get(route)
            if not file or not file.is_file():
                return self.send_error(404)
            with file.open('rb') as stream:
                size=os.fstat(stream.fileno()).st_size
                rng=self.headers.get('Range')
                try:
                    start,end=byte_range(rng,size)
                except ValueError:
                    self.send_response(416)
                    self.send_header('Content-Range',f'bytes */{size}')
                    self.end_headers()
                    return
                self.send_response(206 if rng else 200)
                mime={'.js':'text/javascript','.css':'text/css','.html':'text/html','.svg':'image/svg+xml','.jpg':'image/jpeg','.mp4':'video/mp4'}.get(file.suffix.lower())
                self.send_header('Content-Type',mime or mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
                self.send_header('Accept-Ranges','bytes')
                if rng:
                    self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                remaining=end-start+1
                self.send_header('Content-Length',str(remaining))
                self.end_headers()
                if self.command=='HEAD':
                    return
                stream.seek(start)
                while remaining:
                    chunk=stream.read(min(remaining,256*1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining-=len(chunk)
        except (ConnectionError,TimeoutError):
            return
        except (OSError,ValueError,KeyError) as exc:
            self.respond(dict(error=str(exc)),500)


def make_server(port=0):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    load_data(server)
    return server


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='镜头手记 · 本地工作台')
    L.data_argument(parser)
    parser.add_argument('--port',type=int,default=8877,help='0 表示自动选择空闲端口')
    parser.add_argument('--no-open',action='store_true')
    args=parser.parse_args()
    try:
        L.configure(args.data)
        if not (L.ROOT/'技巧索引.csv').is_file():
            parser.error('请先用 library.py 指定同一个 --data 路径运行 初始化 或 演示')
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    try:
        http=make_server(args.port)
    except OSError as err:
        if err.errno not in (10048,98):
            raise
        http=make_server()
    url=f'http://127.0.0.1:{http.server_port}/'
    print(f'镜头手记  {url}\n仅限本机。按 Ctrl+C 停止。',flush=True)
    if not args.no_open:
        webbrowser.open(url)
    with http:
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
