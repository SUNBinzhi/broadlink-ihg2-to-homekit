# 版本记录

## IHG2 Checker 2.0 · 精简界面

- 左侧三个入口（微信监听 / 云端发现 / 插件监听）与底部说明全部移除，只留一个主按钮「一键获取设备」（原「微信监听」改名）
- 「开关测试」大按钮及其确认/结果弹窗去掉；改为设备清单里每行一个直接可用的开关：
  点一下 = 读当前状态 → 发相反指令 → 回读确认，成功变绿
- 底部「复制匿名报告」「返回示例」移除（代码保留）
- 云发现、插件监听的后端函数保留，只是不在界面上显示


## IHG2 Checker 1.9 · 修复浏览器下载（AppTranslocation）后找不到 ihg_events.py

从浏览器下载的 ZIP 带 com.apple.quarantine，macOS 会把 app 挪到 AppTranslocation 的临时路径运行，
sys.executable 周围看不到解压目录里的 ihg_events.py。1.9 在内置模块里带了一份插件源码，
找不到文件时会把它写到 ~/Library/Caches/IHG2-Checker/ihg_events.py 再传给 mitmdump。
`xattr -dr com.apple.quarantine <文件夹>` 后重开也能绕过。


## IHG2 Checker 1.8 · 开关测试 + 一键保存

- 新增「开关测试」（选中设备 → 读取当前状态 → 发送相反的 TurnOn/TurnOff → 回读确认成功/失败）。
  仅支持 actions 含 turnOn+turnOff 的设备；每次先弹确认框；一次只动选中的那一台。
- 「另存清单」+「保存会话」合并为「保存文件」：选一个文件夹，一次写入 devices.json 和 session.json
  （0600，已存在会询问覆盖），并提示下一步（放进 /config/cloudthink_broadlink/ → 重启 HA → 添加集成）。
- 列表结果新增「可开关」；侧栏底部提示改为「默认只读；开关测试需确认」。


## IHG2 Checker 1.7 · 跳过未命名的场景面板记录

云端 discoveredAppliances 里混有 11 条未命名场景面板记录（friendlyName 为空、applianceTypes 为 ['']）。
1.6 的严格校验把整份 159 条清单判成「第 15 项缺少有效的设备 ID、房间或名称」，导致「用会话查询全屋」
和云端发现都失败。1.7 在校验时跳过这些无名称/无类型的记录，返回 148 条可用设备；
插件的事件预览（ihg_events.select_rows 之前）也一样过滤。


## IHG2 Checker 1.6 · 修复 macOS 证书信任

1.5 在 macOS 上用 `security add-trusted-cert -d ... /Library/Keychains/System.keychain`
需要管理员权限，被系统拒绝（CSSMERR_DL_OS_ACCESS_DENIED），界面提示「证书未被信任」。
1.6 改为用户域信任：`security add-trusted-cert -r trustRoot -k ~/Library/Keychains/login.keychain-db`
（无需管理员，`security verify-cert` 可确认），移除时也用 `security remove-trusted-cert`。
Windows 的 `certutil -user -addstore Root` 本来就是用户级，未变。

另外：1.5 的微信监听只在收到「全屋发现响应」时才抓清单；只控制设备时小程序发的是控制/状态请求，
界面会停在「收到接口事件」。1.6 起任何一条请求都会带上会话，收到接口事件时可以同意用该会话向
博联云查询一次设备清单（只读 DiscoverAppliancesRequest）；也可以重新进入小程序设备列表触发全屋发现。


## IHG2 Checker 1.5 · 一键微信监听

桌面工具新增「微信监听」：自己启动本机 mitmproxy、临时设置系统 HTTP(S) 代理并引导信任 mitmproxy 根证书；
在电脑版微信打开「全屋智控」→ 设备列表后，抓到完整的 devices.json（含 additionalApplianceDetails 和 actions）
和 session.json（会话头 + cookie）。结束后自动恢复原代理设置，并询问是否移除刚信任的证书。

- 入口改名：微信监听（新）/ 云端发现 / 插件监听（原来的「开始监听」）
- 抓到的会话只经 127.0.0.1 回环交给桌面工具；插件不向外部发送
- 新增「另存清单」「保存会话」（新建文件 0600）
- 中断恢复：下次启动时若发现代理恢复文件，自动把系统代理还原
- 需要本机已安装 mitmproxy（ZIP 不含），未安装时给出安装提示
- HA 集成仍为 0.6.0，无需改动


## 0.6.0 · 灯光能力、云端回读与 HomeKit

### 升级前

1. 备份 HA 配置，保留当前集成目录的副本。备份应放在 `custom_components` 之外。
2. 使用 HACS 更新，或手动替换 `custom_components/cloudthink_broadlink/`。保留 `/config/cloudthink_broadlink/`、原有配置条目和设备注册表。
3. 安排短暂停机并重启 HA。只重新加载房间无法更新已导入的 Python 模块。

### 升级后检查

- **灯具**按发现清单中的 `actions` 区分开关、亮度、亮度加色温。缺少能力声明时仅保留开关。普通开灯去掉了固定等待，开灯后紧跟调光时仍保留间隔。
- **状态同步**改为每个房间约 45 秒一次。全局最多 3 个云端请求，其中后台轮询最多 2 个。手动操作通常很快回读，慢回读等待 1.5 秒后转入后台。失败时最多补查一次状态，不自动重发控制命令。请以最终读数和实际设备为准。
- **故障恢复**保留一次偶发读取失败前的有效状态。连续失败时设备会显示不可用并延长查询间隔，最长约 6 分钟。明确的 HTTP 401/403 会触发 HA 通知，网络超时单独处理。
- **除湿机**保留原 HA 实体及温度读数，另提供电源开关和湿度传感器。需要在 [HomeKit Bridge 筛选](docs/05-homekit.md)中手动替换旧配件。变更之前先记录 Apple 家庭中的房间、场景和自动化关联。
- **房间选项**保存后自动重新加载对应条目。升级后请核对灯组和额外灯，并确认其他房间不受影响。

### 回退

如果只更新了集成，恢复原集成目录并重启 HA。若改过桥接筛选，也要恢复之前勾选的实体。若同时升级过 HA Core，按相应版本的完整备份恢复，不要用旧版 Core 打开新版数据库。

### English

Version 0.6.0 detects light capabilities, limits cloud concurrency, and retries state reads without replaying writes. Back up your configuration, update only the component and restart HA. For HomeKit, replace the legacy dehumidifier accessory with the power switch and humidity sensor. Check any scenes referencing the old accessory.
