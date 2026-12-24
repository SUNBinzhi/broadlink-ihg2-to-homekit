# IHG2 连接检查工具 2.0

[下载免安装版](../README.md#下载桌面版)后解压并打开 IHG2。若使用源码，按下面的步骤操作。

## 一键获取设备

前提：这台电脑装有 mitmproxy（`brew install mitmproxy`、`pip install mitmproxy` 或从 mitmproxy.org 下载安装）。桌面 ZIP 不包含它。

1. 点左侧的「一键获取设备」。工具启动本机 mitmproxy（只监听 127.0.0.1 的随机端口），并临时把系统 HTTP(S) 代理指过去。
2. 第一次使用会请求信任 mitmproxy 根证书：macOS 弹授权（用户钥匙串，无需管理员），Windows 弹 `certutil` 的确认。拒绝授权就停止。
3. 在电脑版微信打开「全屋智控」→ 设备列表。收到全屋发现响应后，工具显示完整设备清单（含 `additionalApplianceDetails`、`actions`）并取得当时的会话（请求头 + cookie）。
4. 结束时工具恢复原来的系统代理、关闭 mitmproxy。成功后询问是否移除刚信任的根证书。

如果只看到「收到接口事件」而没有清单：小程序可能用了缓存，没有发全屋发现响应。工具会询问是否用刚抓到的会话向博联云查询一次只读设备清单，同意即可；也可以回到小程序的设备列表页再试。

5. 点「保存文件」选一个文件夹：一次写入 `devices.json` 和 `session.json`（0600；已存在会先询问是否覆盖）。随后提示下一步（放进 `/config/cloudthink_broadlink/` → 重启 HA → 添加集成）。

如果工具被强行结束：下次启动会读取缓存目录里的 `proxy-recovery.json`，把系统代理恢复成写入快照前的状态。

## 清单里的开关

清单里，`actions` 同时含 turnOn 和 turnOff 的设备（灯、开关、窗帘、空调等）在右侧显示一个开关：

1. 点一下 → 先读当前状态（turnOnState）
2. 发出相反的 TurnOnRequest / TurnOffRequest
3. 最多等约 5 秒回读，确认状态已变

成功时开关变绿（ON），失败会弹提示。没读过的设备显示为灰色，点一下才会去读状态并切换。传感器、场景面板没有开关。
右下角「读取状态」对选中的设备做一次只读的 ReportStateRequest。

## 已有文件

- 「本地清单」：选择以前保存的 devices.json，离线查看。
- 「载入会话」：选择 session.json；载入后可以读取状态、点开关。
- 载入清单后再载入同一家庭的会话即可；两个文件都不要分享给别人。

如果从浏览器下载（带 macOS 隔离属性）后 app 被 AppTranslocation 挪到临时路径、找不到旁边的 ihg_events.py：1.9 起会把内置的一份写到用户缓存目录（`~/Library/Caches/IHG2-Checker/ihg_events.py`）继续用。旧版可执行 `xattr -dr com.apple.quarantine <解压文件夹>` 后重开。

## 从源码启动

从仓库下载完整源码，使用带 Tk 的 Python 3.10+。解压整个目录，保留 tools 和 examples 的相对位置。以普通用户身份启动即可。macOS 如果无法双击脚本，先阅读源码，再从解压目录运行下表命令。Windows 安装 Python 时保留 Tcl/Tk 组件。若没有 py 命令，试用 python。

| 操作 | macOS | Windows PowerShell |
| --- | --- | --- |
| 检查图形组件 | `python3 -m tkinter` | `py -m tkinter` |
| 启动窗口 | `python3 tools/check.py` | `py tools/check.py` |
| 离线示例 | `python3 tools/check.py --demo` | `py tools/check.py --demo` |
| 仅检查本地清单 | `python3 tools/check.py --offline "/path/to/devices.json"` | `py tools/check.py --offline "D:\Private\devices.json"` |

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
