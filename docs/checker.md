# IHG2 连接检查工具 1.2

[下载免安装版](../README.md#下载桌面版)后解压并打开 IHG2。若使用源码，按下面的步骤操作。

## 从源码启动

从仓库下载完整源码，使用带 Tk 的 Python 3.10+。解压整个目录，保留 tools 和 examples 的相对位置。以普通用户身份启动即可。macOS 如果无法双击脚本，先阅读源码，再从解压目录运行下表命令。Windows 安装 Python 时保留 Tcl/Tk 组件。若没有 py 命令，试用 python。

| 操作 | macOS | Windows PowerShell |
| --- | --- | --- |
| 检查图形组件 | `python3 -m tkinter` | `py -m tkinter` |
| 启动窗口 | `python3 tools/check.py` | `py tools/check.py` |
| 离线示例 | `python3 tools/check.py --demo` | `py tools/check.py --demo` |
| 仅检查本地清单 | `python3 tools/check.py --offline "/path/to/devices.json"` | `py tools/check.py --offline "D:\Private\devices.json"` |

桌面示例包含三个房间、六台设备。右上角可以筛选房间，方向键可切换设备。右下角的按钮依次用于导入清单、载入登录会话和读取状态。每一行独立显示查询结果。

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
