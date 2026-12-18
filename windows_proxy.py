"""Current user's Windows manual proxy and bypass settings (default LAN connection)."""
import ctypes as c
import hashlib
import json
import re
import winreg
from ctypes import wintypes as w
from dataclasses import dataclass, replace

KEY = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
PROXY = 2
PER_CONNECTION_OPTION = 75


class ProxyError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    flags: int
    server: str
    bypass: str

    @property
    def enabled(self):
        return bool(self.flags & PROXY)

    @property
    def revision(self):
        payload = json.dumps([self.flags, self.server, self.bypass])
        return hashlib.sha256(payload.encode()).hexdigest()

    def owns(self, port):
        return self.server.lower() in (address(port), 'localhost:'+str(port))


def address(port):
    return f'127.0.0.1:{port}'


def read():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        def get(name, default):
            try:
                return winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                return default
        flags = 1
        try:
            with winreg.OpenKey(key, 'Connections') as con:
                data = winreg.QueryValueEx(con, 'DefaultConnectionSettings')[0]
                if len(data)>=12:
                    flags = int.from_bytes(data[8:12], 'little')
        except FileNotFoundError:
            pass
        flags = (flags & ~PROXY) | (PROXY if get('ProxyEnable', 0) else 0)
        return Settings(flags, get('ProxyServer',''), get('ProxyOverride',''))


class Value(c.Union):
    _fields_ = [('number', w.DWORD), ('text', w.LPWSTR), ('date', w.FILETIME)]


class Option(c.Structure):
    _fields_ = [('key', w.DWORD), ('value', Value)]


class OptionList(c.Structure):
    _fields_ = [('size', w.DWORD), ('connection', w.LPWSTR), ('count', w.DWORD),
                ('error', w.DWORD), ('options', c.POINTER(Option))]


def write(before, after):
    # Only set fields that changed. Leave PAC and autodetection settings alone.
    changes = []
    if before.flags != after.flags:
        changes.append(Option(1, Value(number=after.flags)))
    if before.server != after.server:
        changes.append(Option(2, Value(text=after.server)))
    if before.bypass != after.bypass:
        changes.append(Option(3, Value(text=after.bypass)))
    if not changes:
        return
    items = (Option * len(changes))(*changes)
    options = OptionList(c.sizeof(OptionList), None, len(items), 0, items)
    fn = c.WinDLL('wininet.dll', use_last_error=True).InternetSetOptionW
    fn.argtypes = [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD]
    fn.restype = w.BOOL
    if not fn(None, PER_CONNECTION_OPTION, c.byref(options), options.size):
        raise c.WinError(c.get_last_error())
    fn(None, 39, None, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
    fn(None, 37, None, 0)  # INTERNET_OPTION_REFRESH


def commit(before, after):
    if read() != before:
        raise ProxyError('Windows 设置已变化，请重新读取后再保存。')
    try:
        write(before, after)
    except OSError as exc:
        raise ProxyError('Windows 未允许更改系统代理，请检查账户权限或组织策略。') from exc
    current = read()
    if (current.enabled, current.server, current.bypass) != (after.enabled, after.server, after.bypass):
        raise ProxyError('Windows 回读结果不一致，请重新读取并检查系统代理。')
    return current


def split(text):
    parts = []
    local = False
    for raw in re.split(r'[;；\r\n]', text):
        item = raw.strip().replace(r'\*', '*')
        if item.lower() == '<local>':
            local = True
        elif item:
            parts.append(item)
    return parts, local


def combine(text, local):
    if not isinstance(text, str) or type(local) is not bool:
        raise ProxyError('请检查例外列表。')
    parts, specified = split(text)
    if local or specified:
        parts.append('<local>')
    value = ';'.join(parts)
    if len(value)>8192 or any(ord(ch)<32 or ch in '"\\' for ch in value):
        raise ProxyError('列表最多 8192 字符，请用分号分隔，不能包含引号、反斜杠或控制字符。')
    return value


def describe(port, marker):
    current = read()
    parts, local = split(current.bypass)
    return dict(enabled=current.enabled and current.owns(port),
                other=current.enabled and not current.owns(port),
                paused=paused(current, marker), local=local, bypass=';'.join(parts),
                revision=current.revision)


def save(port, marker, running, data):
    current = read()
    if current.revision != data.get('revision'):
        raise ProxyError('Windows 设置已变化，请重新读取后再保存。')
    if current.enabled and not current.owns(port):
        raise ProxyError('其他代理正在使用 Windows 手动代理，请先在系统设置中关闭它。')
    enable = data.get('enabled')
    deferred = not running and paused(current, marker)
    if type(enable) is not bool or (enable and not running and not deferred):
        raise ProxyError('请先启动 MiniRoute 代理。')
    bypass = combine(data.get('bypass'), data.get('local'))
    active = enable and running
    target = replace(current, flags=current.flags | PROXY if active else current.flags & ~PROXY,
                     server=address(port) if active else current.server, bypass=bypass)
    result = commit(current, target)
    if deferred and enable:
        marker.write_text(result.revision,encoding='ascii')
    else:
        marker.unlink(missing_ok=True)


def paused(current, marker):
    return (not current.enabled and marker.is_file()
            and marker.read_text(encoding='ascii') == current.revision)


def pause(port, marker):
    current = read()
    if current.enabled and current.owns(port):
        off = commit(current, replace(current, flags=current.flags & ~PROXY))
        marker.write_text(off.revision, encoding='ascii')


def resume(port, marker):
    if not marker.is_file():
        return
    current = read()
    if paused(current, marker):
        commit(current, replace(current, flags=current.flags | PROXY, server=address(port)))
    marker.unlink(missing_ok=True)


def move_port(old, new):
    current = read()
    if current.enabled and current.owns(old):
        commit(current, replace(current, server=address(new)))
        return True
    return False
