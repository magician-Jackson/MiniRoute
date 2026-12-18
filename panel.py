import json
import subprocess
import sys
import threading
import time
import webbrowser
from statistics import median
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote
import route as r

HOST = '127.0.0.1:19092'
URL = 'http://' + HOST
lock = threading.Lock()
measurements = {}


def measure(name=None):
    options = r.latency()
    names = [p['name'] for p in r.call('/providers/proxies/Supply')['proxies']]
    if name is not None and name not in names:
        raise r.ImportProblem('节点已变更，请刷新列表。')
    path = ('/providers/proxies/Supply/'+quote(name,safe='')+'/healthcheck'
            if name is not None else '/group/Auto/delay')
    path += '?url='+quote(options['url'],safe='')+'&timeout='+str(options['timeout'])
    values = {key:[] for key in ([name] if name is not None else names)}
    for _ in range(options['samples']):
        try:
            result = r.call(path, timeout=options['timeout']/1000+5)
        except r.HTTPError as e:
            if e.code not in (503,504):
                raise
            result = {}
        for key, series in values.items():
            series.append((result or {}).get('delay' if name is not None else key,0))
    for p in r.call('/providers/proxies/Supply')['proxies']:
        if p['name'] not in values:
            continue
        series = values[p['name']]
        valid = [v for v in series if v>0]
        stamp = p['history'][-1]['time'] if p['history'] else None
        measurements[p['name']] = (stamp,dict(
            delay=round(median(valid)) if valid else 0,
            attempts=len(series), successes=len(valid)))


def snapshot():
    info=dict(port=r.proxy_port(), subscribed=r.subscription.exists(), ready=r.nodes.exists(),
              latency=r.latency())
    try:
        info['system'] = r.system_proxy.describe(info['port'], r.proxy_marker)
    except OSError:
        info['system'] = None
    if not r.running():
        return dict(on=False,mode=r.saved_mode(),**info)
    group = r.call('/proxies/Route')
    items = []
    for p in r.call('/providers/proxies/Supply')['proxies']:
        if p['name'] in group['all']:
            last = p['history'][-1] if p['history'] else {}
            stamp, stats = measurements.get(p['name'], (None,None))
            if not stats or stamp!=last.get('time'):
                stats = dict(delay=last.get('delay'))
            items.append(dict(name=p['name'], kind=p['type'], **stats))
    live = r.call('/configs')
    info['latency']['unified'] = live['unified-delay']
    return dict(on=True, mode=live['mode'], selected=group['now'], auto=r.call('/proxies/Auto')['now'],
                version=r.call('/version')['version'], nodes=items,**info)


def launch():
    if r.running():
        return
    p = subprocess.Popen([sys.executable,'-X','utf8',str(r.base/'route.py'),'start'],
                         creationflags=subprocess.CREATE_NO_WINDOW,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(240):
        if r.running():
            return
        if p.poll() is not None:
            break
        time.sleep(.25)
    raise RuntimeError()


def stop():
    if not r.running():
        return
    system = r.Path(r.os.environ['SystemRoot'])/'System32'
    lines = subprocess.check_output([str(system/'netstat.exe'),'-ano','-p','tcp']).splitlines()
    for line in lines:
        parts = line.split()
        if len(parts)==5 and parts[1]==b'127.0.0.1:19091' and parts[3]==b'LISTENING':
            pid = int(parts[4])
            script = ("$p=Get-Process -Id "+str(pid)+" -ErrorAction Stop; "
                      "if ($p.Path -ne (Resolve-Path '.\\core\\mihomo-windows-amd64-v1.exe').Path) {exit 1}; "
                      "$p.Kill(); $p.WaitForExit()")
            r.system_proxy.pause(r.proxy_port(), r.proxy_marker)
            try:
                subprocess.run([str(system/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-Command',script],cwd=r.base,
                               check=True,timeout=8)
            except Exception:
                if r.running():
                    r.system_proxy.resume(r.proxy_port(), r.proxy_marker)
                raise
            return
    raise RuntimeError()


def action(op, data):
    if op in ('stop','start','update','import','latency'):
        measurements.clear()
    if op=='system':
        r.system_proxy.save(r.proxy_port(),r.proxy_marker,r.running(),data)
    elif op=='latency':
        r.save_latency(data)
    elif op=='mode':
        r.change_mode(data['mode'])
    elif op in ('import','preview'):
        link=data['link'].strip()
        if not link:
            raise ValueError()
        return r.refresh(link,preview=op=='preview')
    elif op=='port':
        r.change_port(data['port'])
    elif op=='start':
        launch()
    elif op=='stop':
        stop()
    elif op=='edge':
        launch()
        subprocess.run([sys.executable,str(r.base/'edge_proxy.py')],check=True)
    elif op=='update':
        r.main('update')
    elif op=='select':
        name=data['name']
        if name not in r.call('/proxies/Route')['all']:
            raise ValueError()
        r.call('/proxies/Route','PUT',{'name':name})
    elif op=='test':
        measure(data.get('name'))
    else:
        raise ValueError()


class Page(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,body,code=200):
        html=isinstance(body,bytes)
        if not html:
            body=json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host')!=HOST or self.path!='/':
            return self.reply({},404)
        self.reply((r.base/'panel.html').read_bytes())

    def do_POST(self):
        if (self.headers.get('Host')!=HOST or self.headers.get('Origin')!=URL
                or self.headers.get('Content-Type')!='application/json'):
            return self.reply({},403)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=65536:
                return self.reply({},400)
            data=json.loads(self.rfile.read(size))
            with lock:
                count=action(self.path[1:],data) if self.path!='/status' else None
                result=snapshot()
                if count:
                    result['imported']=count
        except (r.ImportProblem,r.system_proxy.ProxyError) as e:
            return self.reply({'message':str(e)},400)
        except FileNotFoundError as e:
            missing=r.Path(e.filename).name if e.filename else '程序组件'
            return self.reply({'message':f'找不到 {missing}。请检查是否完整解压，并关闭旧面板后重新启动。'},500)
        except PermissionError:
            return self.reply({'message':'访问被拒绝，请检查程序运行权限和用户数据目录写入权限。'},500)
        except (r.yaml.YAMLError,UnicodeError):
            return self.reply({'message':'订阅文本编码或 YAML 格式错误，请检查下载内容。'},400)
        except Exception as e:
            return self.reply({'error':type(e).__name__},500)
        self.reply(result)


if __name__=='__main__':
    try:
        server=ThreadingHTTPServer(('127.0.0.1',19092),Page)
    except OSError:
        try:
            with r.web.open(URL,timeout=2) as res:
                if b'MiniRoute Panel' not in res.read(65536):
                    raise ValueError()
        except (OSError,ValueError):
            sys.exit('无法启动面板。请检查本机 19092 端口是否被其他程序占用。')
    if 'server' in globals():
        print('面板服务已启动，请保持此窗口打开。',URL,flush=True)
    else:
        print('面板已在运行。',URL,flush=True)
    if '--quiet' not in sys.argv:
        webbrowser.open(URL)
    if 'server' in globals():
        server.serve_forever()
