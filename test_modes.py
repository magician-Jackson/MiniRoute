from pathlib import Path
import tempfile,subprocess,os,route,shutil,sys
with tempfile.TemporaryDirectory() as d:
 root=Path(d)
 for name in ['panel.py','route.py','panel.html','rules.json','edge_proxy.py']:
  (root/name).write_text(Path(name).read_text(encoding='utf-8-sig').replace('19091','19591').replace('19092','19592'),encoding='utf8')
 (root/'core').mkdir()
 shutil.copy(route.core,root/'core')
 env=dict(os.environ,LOCALAPPDATA=d,PYTHONUTF8='1')
 code=r"""
import panel,route,edge_proxy,threading,socket,sys,time
from playwright.sync_api import sync_playwright
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Handler(BaseHTTPRequestHandler):
 def do_CONNECT(self):
  self.send_response(200)
  self.end_headers()
  if not self.path.endswith(':19685'):return
  self.rfile.readline()
  while self.rfile.readline().strip():pass
  self.wfile.write(b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nproxy')
 def do_GET(self):
  self.send_response(200)
  self.end_headers()
  self.wfile.write(self.server.label)
 def log_message(self,*a):pass
def serve(port,handler,label):
 s=ThreadingHTTPServer(('127.0.0.1',port),handler)
 s.label=label
 threading.Thread(target=s.serve_forever,daemon=True).start()
serve(19592,panel.Page,b'panel')
serve(19685,Handler,b'direct')
serve(19686,Handler,b'proxy')
route.nodes.write_text('proxies:\n  - {name: Demo, type: http, server: 127.0.0.1, port: 19686}\n')
route.change_port(19681)
def test(expected):
 result=route.subprocess.check_output(['curl.exe','--max-time','4','-sS','--noproxy','unused.invalid','-x','http://127.0.0.1:19681','http://127.0.0.1:19685/'])
 print(route.call('/configs')['mode'],route.call('/proxies/GLOBAL')['now'],result)
 assert result==expected
try:
 panel.launch()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=edge_proxy.browser_args()[0],headless=True)
  page=b.new_page()
  page.set_default_timeout(5000)
  page.goto(panel.URL)
  page.wait_for_selector('#global:enabled')
  test(b'direct')
  for mode in ['global','rule','global']:
   page.click('#'+mode)
   page.wait_for_selector('#'+mode+'[aria-pressed=true]')
   test(b'proxy' if mode=='global' else b'direct')
  for w in (390,1300):
   page.set_viewport_size(dict(width=w,height=800))
   assert page.evaluate('document.documentElement.scrollWidth')==w
  b.close()
 panel.stop()
 assert panel.snapshot()['mode']=='global'
 panel.launch()
 time.sleep(.5)
 test(b'proxy')
finally:
 if route.running():panel.stop()
"""
 subprocess.run([sys.executable,'-c',code],cwd=d,env=env,check=True)
