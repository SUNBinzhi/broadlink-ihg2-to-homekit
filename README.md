# 博联 IHG2 接入 Apple 家庭

精装房交付时，灯、空调和窗帘都在微信「全屋智控」里。想用 Siri 关灯，可以把原来的博联网关留在原位，让 Home Assistant 通过博联云读写设备，再用 HomeKit Bridge 把选中的设备交给 Apple 家庭。

这里有两样东西。**电脑上的检查工具**用来抓设备清单和会话、读取状态，也可以对单台设备做开关测试。**Home Assistant 集成**负责日常控制。把两个文件交给集成后，就可以关掉电脑；运行 Home Assistant 的那台机器需要保持在线。

## 下载桌面版

| 电脑 | 下载 IHG2 Checker 1.9 | 解压后打开 |
| --- | --- | --- |
| Mac · Apple 芯片（M 系列） | [macOS arm64](https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit/releases/download/v0.7.4/IHG2-Checker-1.9-macOS-arm64.zip) | IHG2.app |
| Mac · Intel 芯片 | [macOS x64](https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit/releases/download/v0.7.4/IHG2-Checker-1.9-macOS-x64.zip) | IHG2.app |
| Windows · Intel / AMD 64 位 | [Windows x64](https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit/releases/download/v0.7.4/IHG2-Checker-1.9-Windows-x64.zip) | IHG2.exe |

桌面版已内置 Python，下载对应的 ZIP 后完整解压。Mac 可在「关于本机」查看芯片。Mac 版未做 Apple 开发者签名和公证，Windows 版未做发行商签名，系统可能提示或阻止启动。请核对[文件校验值](https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit/releases/download/v0.7.4/IHG2-Checker-1.9-SHA256.txt)，有疑虑时使用源码版。

**1.8 新增「开关测试」和「保存文件」**：选中设备点「开关测试」会真的开/关一次（先读状态→发相反指令→回读确认，每次先弹确认框）；监听成功后点「保存文件」一次把 devices.json 和 session.json 存到同一个文件夹。

**1.5 新增「微信监听」**（1.6 修复了 macOS 证书信任改用用户钥匙串）：桌面工具会自己启动 mitmproxy、临时设置系统代理；你只要在电脑版微信打开「全屋智控」的设备列表，就能拿到完整设备清单和会话，结束时自动恢复代理。首次需要信任 mitmproxy 根证书（会弹系统授权框）。ZIP 不含 mitmproxy，装上它才能用一键监听。

![1.9 的三个发现入口和六台示例设备](docs/images/ihg2-mac.jpg)

[源码运行说明](docs/checker.md) · [下载完整仓库](https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit/archive/refs/heads/main.zip) · [升级记录](CHANGELOG.md)

## 我家能用吗？

先看弱电箱里的网关标签。这里适配的是 **IC.IHG2**，小程序使用博联中国区的 `houseproxy/v1/dueros` 接口。即使面板长得一样，不同楼盘也可能使用不同平台。只有品牌相同，先看[硬件识别](docs/01-hardware.md)。普通博联红外遥控器用户可直接看 [Home Assistant 的 Broadlink 集成](https://www.home-assistant.io/integrations/broadlink/)。

这套方案依赖云端和有效会话。没有互联网或会话过期时，Apple 家庭也无法通过这条路径控制设备。工具不会扫描局域网，也不能代替小程序登录。

## 第一次打开

启动后是三个房间、六台虚构设备。左侧有三个入口，按手头的条件选一个。

### 一键微信监听（推荐）

前提：这台电脑装有 mitmproxy（`brew install mitmproxy`，或到 mitmproxy.org 下载；`pip install mitmproxy` 也可以）。

1. 点「微信监听」。工具会启动本机 mitmproxy，并临时把系统 HTTP(S) 代理指到 127.0.0.1。
2. 第一次使用要信任 mitmproxy 根证书：macOS 会弹管理员授权，Windows 弹 `certutil` 确认。拒绝授权就停止。
3. 在电脑版微信打开「全屋智控」→ 设备列表。收到全屋发现响应后，工具列出完整设备清单并取得当时的会话。
4. 结束时工具自动把系统代理恢复原样、关闭 mitmproxy。
5. 点「保存文件」选一个文件夹——一次写入 `devices.json` 和 `session.json`（已存在会先问是否覆盖）。

抓到的会话和完整清单只在本机。「微信监听」成功后，工具会问你要不要移除刚信任的根证书——不再监听时建议移除。90 秒内没收到清单时，重新进入小程序设备列表再试。

### 已有本机诊断环境

如果你已经有自己配置好的 mitmproxy 诊断环境，可以不用一键监听：

1. 首次使用，在自己有权调试的本机 mitmproxy 环境加载 ZIP 中的 [ihg_events.py](tools/ihg_events.py)。[连接说明](docs/checker.md)
2. 点「插件监听」。显示「已连接」后，重新进入电脑版微信「全屋智控」的设备列表。无需录屏、滚动或逐台操作。
3. 若小程序发出全屋发现请求，工具收到响应就列出设备名称、ID、房间和类型，随后停止监听。90 秒内没有收到清单会保留原列表。按 Esc 可提前结束。

单设备响应只证明接口有活动。若已有会话并在开始时同意查询，工具可以在同一服务地址出现活动后，查询**该会话对应家庭**的清单。没有会话时请尝试重新打开设备列表。小程序可能使用缓存，操作一盏灯不能保证触发全屋发现。

### 已有博联会话

点击「云端发现」。工具会优先询问能否使用个人目录下的 `IHG2/session.json`，也可以选择自己的[会话文件](docs/02-capture.md)。确认目标域名后，工具向博联云请求该家庭的清单，无需手工整理 `devices.json`。**微信已登录不会自动给本工具授权。**

成功后核对房间，选一盏灯点「读取状态」看云端是否返回属性。想验证这台设备能不能真的动作，点「开关测试」——先读状态、发送相反指令、再回读确认（每次都弹确认）。点「保存文件」一次保存 `devices.json` 和 `session.json`。不要把会话和清单发给 AI 或上传到 GitHub。

三个入口均为实验功能。已通过模拟响应和本地离线回放测试。已有两份文件仍可用「本地清单」和「载入会话」。[排错和使用说明](docs/checker.md)

## 从一盏灯到一个房间

在 HACS 的自定义存储库里添加 `https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit`，类别选 **Integration**，安装 **CloudThink BroadLink**。手动安装请从完整仓库复制集成文件夹。两种安装方式都要单独放入自己的数据文件。

```text
/config/
├── custom_components/cloudthink_broadlink/manifest.json
└── cloudthink_broadlink/
    ├── devices.json
    └── session.json
```

备份后重启 HA，运行中的自动化会中断。进入「设置 → 设备与服务 → 添加集成」，搜索 **CloudThink BroadLink**，先配置一个房间。Docker 的 `/config` 指容器内路径。详见[安装和房间选项](docs/04-home-assistant.md)。

比如书房有总灯、六个筒灯和一条书架灯带。先在小程序里观察总灯覆盖哪些灯。若书架灯带独立，在集成选项里补选它。想单独调六个筒灯，可以把它们加到 HA，再用灯光组助手合成「书房筒灯」。Apple 家庭只放常用的总灯、筒灯组和灯带。这样说“关掉书房筒灯”时，书架仍能亮着。

| 设备 | 可以先验证的功能 |
| --- | --- |
| 灯和灯组 | 开关。亮度和色温取决于设备声明的能力 |
| 窗帘、窗纱 | 开合和位置。等电机停稳后核对 |
| 空调、新风 | 空调模式、温度、风速和新风开关 |
| 除湿机 | 电源、湿度和温度。目标湿度不可写 |
| 环境传感器 | 温湿度、照度、PM2.5、CO₂，以实际返回为准 |

## 在 Apple 家庭里使用

在 HA 添加 **HomeKit Bridge**，选择「包含」并指定实体。已有桥就编辑原桥。只想给除湿机保留电源和湿度时，去掉整个 Humidifier 类别，保留需要的 Switch 和 Sensor 实体。只清空某个类别下的勾选，可能会把整个类别都带进来。

首次用 iPhone 的「家庭」扫描配对码。新增配件可能集中出现在桥所在的房间，用 iPhone 或 Mac 打开「配件设置 → 房间」调整。若 HA 正常而整桥未响应，先检查活跃家居中枢能否发现 HA，尤其留意双路由和访客网络。先保留配对。[桥接与排错](docs/05-homekit.md)

## 请 AI 帮忙

把下面这段交给能阅读仓库的助手。遇到问题，可以附上工具「复制匿名报告」的结果，发送前先自行检查。

> 请先读这个仓库的 AGENTS.md。我使用的电脑是 ___，网关型号是 ___，小程序是 ___，Home Assistant 安装方式是 ___。先帮我判断适配范围，跑离线示例，再根据匿名报告解释下一步。先接一个房间，保留已有配对和自动化。不要读取或索要真实会话、设备清单和抓包文件。每一步告诉我如何判断成功。

[协议字段](docs/03-protocol.md) · [常见问题](docs/06-pitfalls.md) · [隐私与清理](docs/07-privacy.md) · [MIT License](LICENSE)

## English

For BroadLink IC.IHG2 installations using the Chinese WeChat mini program 全屋智控. The desktop ZIPs above include Python. For a source checkout, run `python3 tools/check.py --demo` on macOS or `py tools/check.py --demo` on Windows for a local sample. The desktop checker reads one device's cloud state on confirmation. The Home Assistant integration and HomeKit Bridge provide ongoing control. Keep your session and inventory private.
