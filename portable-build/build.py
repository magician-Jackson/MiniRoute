from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import yaml,importlib.metadata as md
base=Path('portable-build')
from hashlib import sha256
from urllib.request import urlopen

def download(name,url,digest):
 path=base/name
 if not path.exists():
  with urlopen(url, timeout=90) as res:
   path.write_bytes(res.read())
 if sha256(path.read_bytes()).hexdigest()!=digest:
  raise ValueError('Checksum mismatch: '+name)
 return path

if md.version('PyYAML')!='6.0.3':
 raise RuntimeError('Install PyYAML 6.0.3 first')
runtime=download('runtime.zip','https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip','76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0')
download('mihomo-source.zip','https://codeload.github.com/MetaCubeX/mihomo/zip/refs/tags/v1.19.35','158224195fb642cfa4c048b10acbc783852e87e0f46cddf4ac9c9133997e5d2a')
if sha256(Path('core/mihomo-windows-amd64-v1.exe').read_bytes()).hexdigest()!='91252a65f22b21fe9185872f38b58e793c994bd2a3749df2327612c827eef292':
 raise ValueError('Unexpected core. Run setup.ps1 first.')
target=Path.cwd()/'MiniRoute-Windows-x64-v2.zip'
with ZipFile(target,'w',ZIP_DEFLATED,compresslevel=5) as out:
 def add(name,data):
  out.writestr('MiniRoute/'+name,data)
 for name in ['panel.py','panel.html','route.py','windows_proxy.py','rules.json','edge_proxy.py','core/mihomo-windows-amd64-v1.exe']:
  add(name,Path(name).read_bytes())
 for f in map(Path,['Panel.cmd','start.cmd','select.cmd','status.cmd','update.cmd','Edge-Proxy.cmd']):
  text=f.read_text().replace('python ',r'"%~dp0runtime\python.exe" -X utf8 ').replace('-X utf8 -X utf8','-X utf8')
  if f.name.lower()=='panel.cmd':
   text=text.replace('cd /d "%~dp0"','''cd /d "%~dp0"
title MiniRoute - Panel
if not exist "runtime\\python.exe" goto missing
if not exist "core\\mihomo-windows-amd64-v1.exe" goto missing
if not exist "panel.py" goto missing''')
   text+='''exit /b
:missing
echo Missing files. Extract the entire ZIP before running Panel.cmd.
pause
exit /b 1
'''
  add(f.name,text.replace('\n','\r\n'))
 add('QuickStart.txt',(base/'QuickStart.txt').read_bytes())
 with ZipFile(runtime) as py:
  for name in py.namelist():
   add('runtime/'+name,py.read(name) if not name.endswith('._pth') else b'python313.zip\r\n.\r\n..\r\n')
 add('licenses/MiniRoute-LICENSE.txt',Path('LICENSE').read_bytes())
 for f in Path(yaml.__file__).parent.glob('*.py'):
  add('runtime/yaml/'+f.name,f.read_bytes())
 add('licenses/PyYAML-LICENSE.txt',md.distribution('PyYAML').read_text('licenses/LICENSE'))
 with ZipFile(base/'mihomo-source.zip') as z:
  add('licenses/Mihomo-LICENSE.txt',z.read('mihomo-1.19.35/LICENSE'))
 add('licenses/mihomo-v1.19.35-source.zip',(base/'mihomo-source.zip').read_bytes())
with ZipFile(target) as z:
 assert not z.testzip()
 print(target,target.stat().st_size,len(z.namelist()))
 print(z.read('MiniRoute/Panel.cmd').decode())
