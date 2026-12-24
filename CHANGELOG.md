# 版本记录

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
