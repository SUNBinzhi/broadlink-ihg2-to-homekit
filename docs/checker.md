# IHG2 连接检查工具 1.3

[下载免安装版](../README.md#下载桌面版)后解压并打开 IHG2。若使用源码，按下面的步骤操作。

## 选择入口

- **识别微信窗口**。只匹配微信进程中标题为「全屋智控」或带指定微信后缀的单个独立窗口，不匹配聊天主窗口。若找不到，请先还原最小化窗口。多个同名窗口时只保留一个。授权后持续最多 45 秒，可按 Esc 停止。识别结果只在内存中显示，启动新一轮后会重新统计。报告的 window 表示候选名称，同名合并，房间和设备类型为推测。
- **云端发现**。需本人已有有效会话。Mac 默认位置为 `~/IHG2/session.json`，Windows 为 `%USERPROFILE%/IHG2/session.json`。文件不存在时可选择其他位置。确认后只发一次 DiscoverAppliancesRequest，使用会话的 cookie。没有收到支持的发现响应时保留原列表。不同项目的协议可能有差异。成功后报告来源为 cloud。可另存到空目录，敏感数据仅供自己使用。
- **本地清单**。选择原有的 devices.json 离线查看。要读取状态时再载入同一家庭的会话。

Mac 窗口识别需要 macOS 14+ 和屏幕录制权限，拒绝授权时仍能用云端和本地清单。Windows 10/11 需要安装简体中文文字识别组件。窗口空白、非标准设备名称或界面布局变化都可能导致漏识别。工具不会改系统代理、安装证书或从微信提取会话。

## 从源码启动

从仓库下载完整源码，使用带 Tk 的 Python 3.10+。解压整个目录，保留 tools 和 examples 的相对位置。以普通用户身份启动即可。macOS 如果无法双击脚本，先阅读源码，再从解压目录运行下表命令。Windows 安装 Python 时保留 Tcl/Tk 组件。若没有 py 命令，试用 python。

| 操作 | macOS | Windows PowerShell |
| --- | --- | --- |
| 检查图形组件 | `python3 -m tkinter` | `py -m tkinter` |
| 启动窗口 | `python3 tools/check.py` | `py tools/check.py` |
| 离线示例 | `python3 tools/check.py --demo` | `py tools/check.py --demo` |
| 仅检查本地清单 | `python3 tools/check.py --offline "/path/to/devices.json"` | `py tools/check.py --offline "D:\Private\devices.json"` |

窗口识别另需编译本机组件。在仓库根目录，Mac 用 Xcode 工具运行 `swiftc -parse-as-library -O tools/Window.swift -o ihg-window`，Windows 安装 Visual Studio C# 构建工具、Windows SDK 和 .NET Framework 4.8 开发包后运行 `./tools/build-window.ps1`。免安装版已包含对应组件。

桌面示例包含三个房间、六台设备。右上角可以筛选房间，方向键可切换设备。每一行独立显示查询结果。

命令行示例使用 examples 里的两条协议样例，预期输出如下。命令行只做离线检查。

```json
{"rooms": 2, "entries": 2, "types": {"LIGHT": 1, "AIR_CONDITION": 1}}
```

每条记录只统计第一个匹配的类型。OTHER 表示未匹配到集成已知类型。匿名报告包含房间数量、条目数量、类型统计和最近一次结果。报告里 source 为 demo 表示示例。个人设备名会显示在本地表格里，请勿截屏分享。

## 结果怎么读

| 提示 | 处理 |
| --- | --- |
| 清单格式错误 | 检查是否只导出数组，保留 ID、名称、房间、类型和原始 details。文件上限 16 MiB |
| 会话格式通过 | 只校验了字段和地址。更换清单后要重新选择会话 |
| 地址不支持 | 支持的主机格式为 app-service-chn-分区名.ibroadlink.com，路径见会话样例。不要手改成其他服务器 |
| 401 / 403 | 核对管理权限，在原小程序重新登录并更新本地文件 |
| TLS 或连接失败 | 检查网络、系统时间、代理残留。保留证书校验 |
| 无可用属性 | 先换一台实体灯，场景键可能没有可读状态 |
| 成功 | 云端返回了状态属性。不能由此判断物理开关对应哪几盏灯，也没有测试 HA 和 Apple 中枢 |

联网时仅使用已知请求头、会话 cookie、所选设备的 ID 和 details。程序通过 HTTPS 直连博联云，不跟随重定向，不写日志或复制原始文件。关掉窗口结束会话使用。复制报告会使用系统剪贴板。

开发者可以在仓库根目录执行 `python -m unittest discover -s tests -p test_checker.py`。联网部分使用模拟服务响应。
