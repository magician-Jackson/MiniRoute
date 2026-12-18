# MiniRoute

在 Windows 上用本地网页管理 [Mihomo](https://github.com/MetaCubeX/mihomo)。从订阅链接导入节点，按延迟选择线路，在规则和全局模式之间切换。可以单独启动代理版 Edge，也可以同步 Windows 手动代理与例外列表。

**[下载 Windows x64 免安装版](https://github.com/magician-Jackson/MiniRoute/releases/latest)** · [从源码运行](#从源码运行) · [常见问题](#常见问题)

![MiniRoute 面板，展示模式切换、订阅导入、端口和节点延迟](docs/panel.png)

截图中的节点和延迟为演示数据。软件不附带订阅或代理服务，需要自备可信链接。

## 首次使用

1. 在 [Releases](https://github.com/magician-Jackson/MiniRoute/releases) 下载 **MiniRoute-Windows-x64-v2.zip**。选择 **全部解压**。GitHub 自动生成的 `Source code` 压缩包只含源码。
2. 双击 **Panel.cmd**，保持命令窗口打开。浏览器没有自动打开时，访问 [本机控制面板](http://127.0.0.1:19092/)。
3. 粘贴 HTTPS 订阅或单节点链接。先点 **仅验证** 查看能加载的节点数，再点 **验证并导入**。导入成功后会替换现有列表。
4. 点击 **启动代理** 和 **全部测速**。可以保持自动选择，也可以点节点卡片手动切换。验证成功只说明配置可以加载，实际连通性以测速和访问结果为准。
5. 点击 **打开代理版 Edge**。这个窗口使用单独的浏览器配置。其他应用中选择 HTTP 或 SOCKS5，填写面板显示的地址和端口。
6. 使用结束后点击 **停止代理**，再关闭面板窗口。仅关闭网页不会停止内核。

免安装版适用于 Windows 10/11 x64，内置 Python 3.13.12、PyYAML 6.0.3 和 Mihomo v1.19.35。首次下载订阅需要能直接访问订阅站点。

## 连接与分流

| 用途 | 默认地址 | 说明 |
| --- | --- | --- |
| HTTP / SOCKS5 代理 | `127.0.0.1:17890` | 端口可修改，保存后同步更新客户端 |
| 网页面板 | `127.0.0.1:19092` | 在浏览器中访问 |
| Mihomo 控制接口 | `127.0.0.1:19091` | 供面板调用，请保留 |

- **规则模式**按 [rules.json](rules.json) 顺序匹配。默认直连 localhost、`.local`、`.cn` 和列出的本地 IP 网段，其余走所选节点。内网域名可在 `MATCH,Route` 前添加 `"DOMAIN-SUFFIX,corp.example,DIRECT"`，然后重启代理。
- **全局模式**让所有送入本机代理的新连接使用当前节点，包括内网目标。未设置代理的应用仍按原方式联网。切换模式后，已有连接可能需要重新建立。
- **自动选择**每 5 分钟按保存的测速地址检测一次，切换容差为 50 ms。测速会使用节点流量。

## Windows 系统代理与例外

1. 启动内核后，在面板打开 **Windows 系统代理**。检查本机端口和例外列表，点击 **保存到 Windows**。这会写入当前用户的手动代理设置，不修改 PAC、自动检测或 WinHTTP。
2. 用分号或换行分隔例外，例如 `localhost;127.*;10.*;192.168.*;*.example.org`。勾选 **本地 (Intranet) 地址不使用代理** 对应 `<local>`。Chromium 的 `<-loopback>` 会撤销默认回环豁免，并非“绕过本地”的开关。详见 [Chromium 代理规则](https://chromium.googlesource.com/chromium/src/+/HEAD/net/docs/proxy.md)。
3. 面板每 5 秒读取 Windows 设置。编辑期间若外部设置发生变化，请先保留草稿，再点击 **重新读取**。检测到其他手动代理时，面板会阻止覆盖。
4. 当系统代理指向当前 MiniRoute 端口时，修改端口会同步更新 Windows。正常停止时暂停该代理，重启时若设置未变则恢复。若要持续关闭，请取消开关并保存。异常退出后若网络不通，请检查 Windows 手动代理。

例外由使用 Windows 代理的应用处理，具体匹配规则取决于客户端。代理版 Edge 在启动时读取例外，修改后请完全退出该独立实例再打开。自行指定 HTTP/SOCKS5 的应用可能忽略系统设置，内网访问请另外配置应用例外或使用规则模式。请勿将实际内网列表贴到公开 Issue 中。

## 测速设置

默认使用 **统一延迟**，测试地址为 `https://www.gstatic.com/generate_204`，超时 5000 毫秒。修改选项后点 **保存测速设置**。点击卡片底部的 **测速** 只测该节点，不会将手动选择切换到该节点。

| 选项 | 含义 |
| --- | --- |
| 统一延迟 | Mihomo 优先取第二次请求的耗时，第二次失败时可能回退到首次请求。 |
| 首次连接 | 从拨号开始计时，包含建连、握手和请求耗时。 |
| 测速地址与超时 | 自动和手动测试共用 HTTP(S) 地址，单轮超时可设为 1000–30000 毫秒。地址会保存到本机并发送给所测节点，请勿填入订阅、凭据或私人链接。 |
| 手动测速 | 选择单次、3 次或 5 次。多次测量按成功样本取中位数，并标注成功次数。全部失败时显示“失败”。 |

手动统计仅用于面板展示，下一轮内核自动检测会更新为最新单次值。自动选路仍由 Mihomo 决定。两种模式衡量的是不同阶段的延迟，较低的复用耗时不代表首次打开网页更快。设置保存在用户数据目录的 `latency.json` 中。

## 订阅和本地数据

支持 Clash / ClashX YAML、包含代理列表的 JSON、Base64 和逐行节点链接订阅。单节点可尝试 SS、VMess、VLESS、Trojan、Hysteria2、AnyTLS 等，具体以当前内核校验为准。导入只取节点，分流沿用本地规则。

点击 **更新订阅** 可立即刷新。启动时若订阅缓存超过 24 小时，程序尝试更新，下载失败时沿用缓存。单节点没有订阅更新功能。

**不要公开订阅地址或上传用户数据目录。** 数据保存在 `%LOCALAPPDATA%\MiniRoute` (升级用户沿用旧目录)。订阅地址由 Windows 当前用户加密保存，节点文件和控制密钥含明文凭据。换电脑或 Windows 账户后请重新导入。面板仅限本机，勿转发控制端口。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| `Failed to fetch` | 检查地址栏。若是 `file://`，关闭页面并双击 `Panel.cmd`。确认启动窗口仍在运行，访问 `http://127.0.0.1:19092/`。 |
| `chcp` 找不到，或验证成功但导入报 `FileNotFoundError` | 关闭旧面板，完整解压 v2 到新目录。新版直接调用 Windows 加密接口保存订阅。 |
| 面板可用，普通浏览器无法连接 | 点击“打开代理版 Edge”，或手动配置应用代理。更改端口后请彻底退出代理版 Edge 再打开。 |
| 提示端口占用 | 关闭重复启动的实例，检查面板和控制端口。若只有代理端口冲突，可在面板另选空闲端口。 |

## 从源码运行

准备 Windows x64、Git 和 Python 3.11 或更高版本。在 PowerShell 中执行以下命令。安装脚本会安装 PyYAML、下载并校验 Mihomo，随后启动面板。

```powershell
git clone https://github.com/magician-Jackson/MiniRoute.git
cd MiniRoute
.\setup.ps1
```

再次运行时双击 `Panel.cmd`。也可运行 `python route.py start` 单独启动代理，使用 `python route.py status` 查看状态。

### 测试和打包

安装内核后，使用本机 Edge 和 Playwright 验证规则分流、全局代理、模式持久化以及面板布局。测试在临时目录中运行，使用本地模拟服务。

```powershell
python -m pip install playwright
python test_modes.py
python portable-build/build.py
```

构建脚本下载并校验嵌入式 Python 和对应的 Mihomo 源码，生成 `MiniRoute-Windows-x64-v2.zip`。打包文件按清单选取，不读取当前用户的订阅。

## 许可证

MiniRoute 采用 [GPL-3.0-only](LICENSE)。[Mihomo](https://github.com/MetaCubeX/mihomo/tree/v1.19.35)、[Python](https://www.python.org/) 和 [PyYAML](https://github.com/yaml/pyyaml) 各自保留原许可证。免安装包内附第三方许可和对应版本的 Mihomo 源码。
