import os, json, subprocess, secrets, sys, time, urllib.request as net
import windows_proxy as system_proxy
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

local = Path(os.environ['LOCALAPPDATA'])
home = local / 'MiniRoute'
legacy = local / 'MiniRouteA'
if not home.exists() and legacy.is_dir():
    home = legacy
home.mkdir(exist_ok=True)
base = Path(__file__).resolve().parent
core = base / 'core/mihomo-windows-amd64-v1.exe'
nodes = home / 'nodes.yaml'
cfg = home / 'config.yaml'
api = 'http://127.0.0.1:19091'
cmd = [str(core), '-d', str(home)]
class NoRedirect(net.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None
web = net.build_opener(net.ProxyHandler({}), NoRedirect())

def dpapi(data, decrypt=False):
    import ctypes as c

    class Blob(c.Structure):
        _fields_ = [('size', c.c_uint32), ('data', c.c_void_p)]

    crypt = c.WinDLL('crypt32.dll', use_last_error=True)
    free = c.WinDLL('kernel32.dll').LocalFree
    free.argtypes = [c.c_void_p]
    free.restype = c.c_void_p
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes = [c.POINTER(Blob), c.c_void_p, c.c_void_p, c.c_void_p,
                   c.c_void_p, c.c_uint32, c.POINTER(Blob)]
    buf = c.create_string_buffer(data)
    src, dst = Blob(len(data), c.addressof(buf)), Blob()
    try:
        if not fn(c.byref(src), None, None, None, None, 1, c.byref(dst)):
            raise c.WinError(c.get_last_error())
        return c.string_at(dst.data, dst.size)
    finally:
        c.memset(buf, 0, len(buf))
        if dst.data:
            c.memset(dst.data, 0, dst.size)
            free(dst.data)


def saved_url():
    try:
        raw = subscription.read_bytes()
        text = raw.decode('utf-16' if raw.startswith(b'\xff\xfe') else 'utf-8-sig')
        return dpapi(bytes.fromhex(text), decrypt=True).decode('utf-16-le').strip()
    except (OSError, ValueError) as e:
        raise ImportProblem('无法读取此账户的订阅，请在当前电脑重新导入链接。') from e

import base64
import binascii
import gzip
import io
import re
import ssl
import urllib.parse


class ImportProblem(ValueError):
    pass


schemes = {'ss','ssr','vmess','vless','trojan','hy2','hysteria2','hysteria',
           'tuic','anytls','socks','socks5','http','wireguard','wg','mieru'}
protocols = schemes | {'snell','ssh','shadowtls','sudoku','masque','trusttunnel','naive'}
limit = 8388608


def clean_link(link):
    link=link.strip()
    md=re.fullmatch(r'\[[^\]]*\]\((https://[^\s]+)\)',link)
    if md:
        link=md[1]
    if link.startswith('<https://') and link.endswith('>'):
        link=link[1:-1]
    if not link or any(c.isspace() for c in link):
        raise ImportProblem('请粘贴完整的订阅或单节点链接，不要包含空格。')
    return link


def fetch(url=None):
    url=clean_link(url or saved_url())
    origin=urlsplit(url)
    if origin.scheme!='https' or not origin.hostname or origin.username is not None:
        raise ImportProblem('订阅地址应为 HTTPS 链接。')
    for _ in range(4):
        req=net.Request(url,headers={'User-Agent':'clash.meta/1.19.35','Accept-Encoding':'gzip'})
        try:
            with web.open(req, timeout=15) as response:
                data=response.read(limit+1)
        except HTTPError as e:
            with e:
                if e.code not in (301,302,303,307,308) or not e.headers.get('Location'):
                    raise ImportProblem(f'订阅服务器返回 HTTP {e.code}，请检查链接和订阅有效期。') from None
                url=urllib.parse.urljoin(url,e.headers['Location'])
                target=urlsplit(url)
                if target.scheme!='https' or target.netloc.lower()!=origin.netloc.lower():
                    raise ImportProblem('订阅跳转到其他来源，请直接填写最终的可信 HTTPS 链接。')
                continue
        except (URLError,TimeoutError,OSError) as e:
            cause=getattr(e,'reason',e)
            if isinstance(cause,ssl.SSLCertVerificationError):
                raise ImportProblem('订阅站点证书验证失败。') from None
            if isinstance(cause,socket.gaierror):
                raise ImportProblem('无法解析订阅域名，请检查 DNS。') from None
            if isinstance(cause,TimeoutError):
                raise ImportProblem('直连订阅服务器超时，请检查网络后重试。') from None
            raise ImportProblem('无法直连订阅服务器，请检查网络或站点状态。') from None
        if len(data)<=limit and data.startswith(b'\x1f\x8b'):
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                data=stream.read(limit+1)
        if not data or len(data)>limit:
            raise ImportProblem('订阅为空或超过 8 MiB。')
        return data
    raise ImportProblem('订阅重定向次数过多。')


def parse_subscription(data, decode=True):
    text=data.decode('utf-8-sig').strip()
    if text.startswith('<'):
        raise ImportProblem('服务器返回了网页，请使用订阅下载地址。')
    if decode and re.fullmatch(r'[a-zA-Z0-9+/=_\s-]+',text):
        compact=''.join(text.split())
        try:
            raw=base64.b64decode(compact+'='*(-len(compact)%4),altchars=b'-_',validate=True)
            raw.decode('utf8')
        except (binascii.Error,UnicodeError):
            pass
        else:
            return parse_subscription(raw,False)
    lines=[s.strip() for s in text.splitlines() if s.strip() and not s.lstrip().startswith('#')]
    if lines and all(re.match(r'^[a-zA-Z0-9+.-]+://',s) for s in lines):
        links=[s for s in lines if s.partition('://')[0] in schemes]
        if not links:
            raise ImportProblem('没有识别到支持的节点协议。')
        return '\n'.join(links)+'\n'
    obj=yaml.safe_load(text)
    if isinstance(obj,dict):
        obj=obj.get('proxies',obj.get('Proxy'))
    if not isinstance(obj,list):
        raise ImportProblem('未找到节点列表。支持 Clash YAML/JSON、Base64 和逐行节点链接订阅。')
    entries=[p for p in obj if isinstance(p,dict) and p.get('type') in protocols and
             isinstance(p.get('name'),str) and not p['name'].startswith(('剩余流量','套餐到期'))]
    if not entries:
        raise ImportProblem('订阅中没有支持的节点，请检查协议和节点名称。')
    return json.dumps({'proxies':entries},ensure_ascii=False)

import yaml

latency_file = home/'latency.json'
default_latency = dict(unified=True, url='https://www.gstatic.com/generate_204',
                       timeout=5000, samples=1)


def validate_latency(options):
    if not isinstance(options, dict) or options.keys() != default_latency.keys():
        raise ImportProblem('测速设置不完整，请刷新面板。')
    if (type(options['unified']) is not bool or type(options['samples']) is not int
            or options['samples'] not in (1, 3, 5)):
        raise ImportProblem('请选择测速模式和次数。')
    if type(options['timeout']) is not int or not 1000 <= options['timeout'] <= 30000:
        raise ImportProblem('超时应为 1000 到 30000 毫秒的整数。')
    url = options['url']
    try:
        u = urlsplit(url)
        if (not isinstance(url, str) or not url.isascii() or len(url)>1024
                or u.scheme not in ('http','https') or not u.hostname or u.port == 0
                or u.username is not None or u.fragment or '\\' in url
                or any(ord(c)<=32 or ord(c)==127 for c in url)):
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise ImportProblem('请输入公开的 HTTP(S) 测速地址，不能带账号或密码。') from None
    return options


def latency():
    if not latency_file.exists():
        return default_latency.copy()
    return validate_latency(json.loads(latency_file.read_text(encoding='utf8')))


def configuration(path, secret, options=None):
    options = options or latency()
    rules = json.loads((base/'rules.json').read_text(encoding='utf-8-sig'))
    health = {'enable':True,'lazy':False,'interval':300,
              'url':options['url'],'timeout':options['timeout']}
    return {
        'unified-delay':options['unified'],
        'mixed-port':proxy_port(), 'allow-lan':False, 'bind-address':'127.0.0.1',
        'external-controller':'127.0.0.1:19091', 'secret':secret,
        'mode':'rule', 'log-level':'silent', 'profile':{'store-selected':True},
        'proxy-providers':{'Supply':{'type':'file','path':'./'+path.name,'health-check':health}},
        'proxy-groups':[
            {'name':'Route','type':'select','proxies':['Auto'],'use':['Supply']},
            {'name':'Auto','type':'url-test','use':['Supply'],'interval':300,
             'lazy':False,'tolerance':50,'url':options['url'],'timeout':options['timeout']}],
        'rules':rules
    }

def check(conf):
    test = home/'check.yaml'
    test.write_text(json.dumps(conf,ensure_ascii=False),encoding='utf8')
    try:
        subprocess.run(cmd+['-t','-f',str(test)],stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,check=True,timeout=20)
    finally:
        test.unlink(missing_ok=True)

import socket
import tempfile


subscription = home/'sub.dat'
port_file = home/'port.txt'
mode_file = home/'mode.txt'
proxy_marker = home/'system-proxy.paused'


def saved_mode():
    return 'global' if mode_file.exists() and mode_file.read_text().strip()=='global' else 'rule'


def apply_mode(mode):
    # GLOBAL initially points at DIRECT. Bind it before enabling global routing.
    if mode=='global':
        call('/proxies/GLOBAL','PUT',{'name':'Route'})
        if call('/proxies/GLOBAL')['now']!='Route':
            raise RuntimeError('Global selection failed')
    call('/configs','PATCH',{'mode':mode})
    if call('/configs')['mode']!=mode:
        raise RuntimeError('Mode change failed')


def change_mode(mode):
    if mode not in ('rule','global'):
        raise ValueError('Invalid mode')
    active=running()
    old=call('/configs')['mode'] if active else saved_mode()
    temp=home/'mode.tmp'
    temp.write_text(mode)
    try:
        if active:
            apply_mode(mode)
        temp.replace(mode_file)
    except Exception:
        if active:
            apply_mode(old)
        raise
    finally:
        temp.unlink(missing_ok=True)


def proxy_port():
    return int(port_file.read_text()) if port_file.exists() else 17890


def available(port):
    if type(port) is not int or not 1 <= port <= 65535 or port in (19091,19092):
        raise ValueError('Invalid port')
    for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
        with socket.socket(socket.AF_INET,kind) as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            sock.bind(('127.0.0.1',port))


def change_port(port):
    old = proxy_port()
    if type(port) is int and port == old:
        return
    available(port)
    active = running()
    temp = home/'port.tmp'
    temp.write_text(str(port))
    moved = False
    try:
        if active:
            call('/configs','PATCH',{'mixed-port':port})
            if call('/configs')['mixed-port'] != port:
                raise RuntimeError()
            with socket.create_connection(('127.0.0.1',port),2) as sock:
                sock.sendall(b'\x05\x01\x00')
                if sock.recv(2)!=b'\x05\x00':
                    raise RuntimeError()
            moved = system_proxy.move_port(old, port)
        temp.replace(port_file)
    except Exception:
        if active:
            call('/configs','PATCH',{'mixed-port':old})
        if moved:
            system_proxy.move_port(port, old)
        raise
    finally:
        temp.unlink(missing_ok=True)


def protect(link):
    # Preserve the legacy ConvertFrom-SecureString file format.
    try:
        return dpapi(link.encode('utf-16-le')).hex().encode('ascii')
    except OSError as e:
        raise ImportProblem('Windows 无法加密订阅，请检查当前用户配置。') from e


def validate_provider(path):
    # Parse with the installed core, without starting a proxy or probing any nodes.
    with tempfile.TemporaryDirectory(dir=home) as folder:
        work=Path(folder)
        (work/'input.yaml').write_bytes(path.read_bytes())
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            addr='127.0.0.1:'+str(sock.getsockname()[1])
        token=secrets.token_hex(24)
        test={'external-controller':addr,'secret':token,'log-level':'silent',
              'proxy-providers':{'Check':{'type':'file','path':'./input.yaml'}},
              'proxy-groups':[{'name':'Route','type':'select','use':['Check']}],
              'rules':['MATCH,REJECT']}
        (work/'config.yaml').write_text(json.dumps(test))
        proc=subprocess.Popen([str(core),'-d',folder],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            req=net.Request('http://'+addr+'/providers/proxies/Check',
                            headers={'Authorization':'Bearer '+token})
            for _ in range(20):
                if proc.poll() is not None:
                    break
                try:
                    with web.open(req,timeout=1) as response:
                        items=json.load(response)['proxies']
                    if items and all(p['name'] not in ('Route','Auto','DIRECT','REJECT','COMPATIBLE','GLOBAL') for p in items):
                        return len(items)
                    break
                except OSError:
                    time.sleep(.1)
            raise ImportProblem('Mihomo 无法加载节点，请检查协议参数、节点名称及是否与内置分组重名。')
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait()


def refresh(link=None, preview=False):
    if link is not None:
        link=clean_link(link)
    single=link is not None and link.partition('://')[0] in schemes
    content=link+'\n' if single else parse_subscription(fetch(link))
    if preview:
        with tempfile.TemporaryDirectory(dir=home) as folder:
            path=Path(folder)/'preview.yaml'
            path.write_text(content,encoding='utf8')
            return validate_provider(path)
    temp=home/'candidate.yaml'
    pending=home/'pending.dat'
    active=running()
    before=nodes.read_bytes() if nodes.exists() else None
    try:
        temp.write_text(content,encoding='utf8')
        count=validate_provider(temp)
        if link and not single:
            pending.write_bytes(protect(link))
        temp.replace(nodes)
        try:
            if active:
                call('/providers/proxies/Supply','PUT')
            if single:
                subscription.unlink(missing_ok=True)
            elif link:
                pending.replace(subscription)
        except Exception:
            if before is None:
                nodes.unlink(missing_ok=True)
            else:
                temp.write_bytes(before)
                temp.replace(nodes)
                if active:
                    call('/providers/proxies/Supply','PUT')
            raise
        return count
    finally:
        temp.unlink(missing_ok=True)
        pending.unlink(missing_ok=True)


def call(path, method='GET', payload=None, timeout=12):
    token = json.loads(cfg.read_text(encoding='utf8'))['secret']
    req = net.Request(api+path,method=method,headers={'Authorization':'Bearer '+token,
                      'Content-Type':'application/json'},data=json.dumps(payload).encode() if payload else None)
    with web.open(req,timeout=timeout) as f:
        return json.loads(f.read() or b'null')


def save_latency(options):
    validate_latency(options)
    pending = latency_file.with_suffix('.tmp')
    pending.write_text(json.dumps(options), encoding='utf8')
    try:
        if running():
            previous = json.loads(cfg.read_text(encoding='utf8'))
            live = call('/configs')
            previous['mode'] = live['mode']
            previous['mixed-port'] = live['mixed-port']
            selected = call('/proxies/Route')['now']
            updated = configuration(nodes, previous['secret'], options)
            updated['mode'] = live['mode']
            keys = ('unified-delay','proxy-providers','proxy-groups')
            if any(previous.get(k)!=updated[k] for k in keys) or live['unified-delay']!=options['unified']:
                # Only reload latency-related fields. Keep the running listener and rules.
                updated = dict(previous, **{k:updated[k] for k in keys})
                def reload_core(conf):
                    call('/configs','PUT',{'payload':json.dumps(conf)})
                    if live['mode']=='global':
                        call('/proxies/GLOBAL','PUT',{'name':'Route'})
                    call('/proxies/Route','PUT',{'name':selected})
                    if call('/configs')['unified-delay'] != conf.get('unified-delay',False):
                        raise RuntimeError('Mihomo did not apply delay settings')
                    staging = cfg.with_suffix('.tmp')
                    staging.write_text(json.dumps(conf),encoding='utf8')
                    staging.replace(cfg)
                try:
                    reload_core(updated)
                    pending.replace(latency_file)
                except Exception:
                    reload_core(previous)
                    raise
                return
        pending.replace(latency_file)
    finally:
        pending.unlink(missing_ok=True)

def running():
    try:
        call('/version')
        return True
    except (OSError,FileNotFoundError):
        return False

def start():
    if running():
        print('Already running')
        return
    import socket
    for port in [proxy_port(),19091]:
        with socket.socket() as s:
            s.bind(('127.0.0.1',port))
    if not nodes.exists() or subscription.exists() and time.time()-nodes.stat().st_mtime>86400:
        try:
            refresh()
        except Exception:
            if not nodes.exists():
                raise
            print('Refresh failed. Using cached nodes.')
    conf = configuration(nodes,secrets.token_hex(32))
    check(conf)
    cfg.write_text(json.dumps(conf,ensure_ascii=False),encoding='utf8')
    proc = subprocess.Popen(cmd+['-f',str(cfg)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    initialized = False
    try:
        for _ in range(60):
            if proc.poll() is not None:
                raise RuntimeError('Core stopped')
            if running():
                break
            time.sleep(.2)
        else:
            raise TimeoutError()
        if saved_mode()=='global':
            apply_mode('global')
        initialized = True
        system_proxy.resume(proxy_port(), proxy_marker)
        print(f'HTTP + SOCKS5 127.0.0.1:{proxy_port()} | Ctrl+C to stop',flush=True)
        status()
        proc.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
        if initialized and cfg.exists() and not running():
            # A newer instance may own this data directory by now.
            last = json.loads(cfg.read_text(encoding='utf8'))
            if last.get('secret') == conf['secret']:
                system_proxy.pause(proxy_port() if port_file.exists() else conf['mixed-port'], proxy_marker)

def status():
    print('Route:',call('/proxies/Route')['now'],'| Auto:',call('/proxies/Auto')['now'],flush=True)

def main(action):
    if action=='start':
        start()
    elif action=='update':
        print('Nodes:',refresh())
    elif action=='status':
        status()
    elif action in ('list','select'):
        status()
        group=call('/proxies/Route')['all']
        for i,name in enumerate(group):
            print(i,name)
        if action=='select':
            i=int(sys.argv[2] if len(sys.argv)>2 else input('Select number (0 = Auto): '))
            if not 0<=i<len(group):
                raise ValueError()
            call('/proxies/Route','PUT',{'name':group[i]})
            status()
    else:
        print('start | update | list | select [number] | status')

if __name__=='__main__':
    try:
        main(sys.argv[1] if len(sys.argv)>1 else 'start')
    except Exception as e:
        print('Failed:',type(e).__name__,getattr(e,'code',''), 'See README.md')
        sys.exit(1)
