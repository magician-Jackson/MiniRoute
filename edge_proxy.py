import os
import subprocess
import time
from pathlib import Path

import route


def browser_args():
    for root in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
        exe = Path(os.environ.get(root, '')) / 'Microsoft/Edge/Application/msedge.exe'
        if exe.is_file():
            bypass = route.system_proxy.read().bypass
            return [str(exe), '--user-data-dir=' + str(route.home / 'EdgeProfile'),
                    f'--proxy-server=http://127.0.0.1:{route.proxy_port()}', '--disable-quic',
                    *(['--proxy-bypass-list='+bypass] if bypass else []),
                    '--no-first-run', '--no-default-browser-check']
    raise FileNotFoundError('Microsoft Edge not found')


if __name__ == '__main__':
    args = browser_args()
    if not route.running():
        subprocess.Popen(['cmd.exe', '/d', '/c', 'start.cmd'], cwd=route.base,
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
        for _ in range(120):
            time.sleep(.5)
            if route.running():
                break
        else:
            raise SystemExit('MiniRoute failed to start. Check the start.cmd window.')
    subprocess.Popen(args + ['--new-window', 'https://www.google.com/ncr'])
