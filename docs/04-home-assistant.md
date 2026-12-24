# 04 · Home Assistant 集成

## 1. 为什么写自定义集成，而不是 MQTT

| 方案 | 优点 | 缺点 |
|---|---|---|
| **自定义集成** | 实体原生、状态由协调器统一管理、可按房间配置 | 要写 Python |
| MQTT 桥接 | 与语言无关 | 需要额外 broker，实体是"影子"，配置分散 |
| RESTful / command_line | 最快 | 做不了气候/窗帘这类复杂实体 |

本仓库提供的是**自定义集成**参考实现（`custom_components/cloudthink_broadlink/`）。

## 2. 集成结构

```
custom_components/cloudthink_broadlink/
├── __init__.py        # 配置入口、设备筛选
├── coordinator.py     # 跨房间请求限流、状态回读与退避
├── api.py             # 通过执行器调用 urllib
├── config_flow.py     # 选房间 → 选灯光 → 创建条目
├── const.py
├── entity.py          # 公共属性 / 状态读取
├── light.py           # 灯（含亮度、色温映射）
├── climate.py         # 空调
├── cover.py           # 窗帘
├── switch.py          # 新风等
├── sensor.py          # 环境传感器
├── humidifier.py      # 除湿机（开关 + 当前湿度）
├── manifest.json
├── strings.json
└── translations/
```

### 核心设计

1. **一个房间一个配置条目**，`entry.data = {"room": "主卧", "light": "主卧的灯"}`
2. **请求调度**。每个房间约 45 秒轮询一次，共享 3 个请求名额，常规轮询最多占 2 个。控制后的慢回读在后台完成，最多再查一次，不自动重发控制指令。
3. **设备筛选**：按 `roomName` 取该房间的空调 / 窗帘 / 新风 / 传感器 + 一个灯组
4. **灯的策略**：优先用虚拟灯组；没有灯组时，把该房间所有灯都接进来
5. **附加灯**：如果虚拟灯组漏了某几盏（常见于后期加装的灯），可以在「配置 → 选项」里
   勾选「额外灯」，灯组照旧工作，同时多出几个独立灯实体
6. **让灯组开关带上一并控制**：灯组本身改不了，可以加一条自动化，监听灯组状态，
   开/关时同步控制那几个额外灯，效果等于「总开关」

## 3. 请求实现要点

```python
def call(self, name, device, extra=None, namespace="DuerOS.ConnectedHome.Control"):
    session = json.loads(self.session_path.read_text())   # 每次重读，换会话不用重启
    payload = {
        "cookie": session["cookie"],
        "appliance": {
            "additionalApplianceDetails": device["additionalApplianceDetails"],
            "applianceId": device["applianceId"],
        },
        "applianceId": device["applianceId"],
    }
    if extra:
        payload.update(extra)
    body = {
        "header": {
            "messageId": f"wxmini_{random.randrange(10**9, 10**10)}",
            "name": name,
            "namespace": namespace,
            "payloadVersion": "1",
        },
        "payload": payload,
    }
    ...
```

> 状态查询建议用 `ReportStateRequest` + `Query` namespace（小程序原始用法）。

## 4. 灯：色温映射

云端给的是 **0–100 的百分比**，不是开尔文：

```python
MIN_KELVIN, MAX_KELVIN = 2700, 6500

def pct_to_kelvin(pct):
    return round(MIN_KELVIN + max(0, min(100, pct)) / 100 * (MAX_KELVIN - MIN_KELVIN))

def kelvin_to_pct(k):
    k = max(MIN_KELVIN, min(MAX_KELVIN, k))
    return round((k - MIN_KELVIN) / (MAX_KELVIN - MIN_KELVIN) * 100)
```

集成读取每盏灯的 `actions`。缺失或未声明 `setBrightnessPercentage` 时使用 `ONOFF`，支持亮度时使用 `BRIGHTNESS`，同时支持 `setColorTemperature` 时使用 `COLOR_TEMP`。亮度在 HA 的 0–255 与云端的 0–100 之间换算。

## 5. 空调：加上"一键开关"

HA 的 `climate.toggle` 需要实体声明 `TURN_ON` / `TURN_OFF` 特性，否则会报
`ServiceNotSupported`。所以：

```python
_attr_supported_features = (
    ClimateEntityFeature.TARGET_TEMPERATURE
    | ClimateEntityFeature.FAN_MODE
    | ClimateEntityFeature.TURN_ON
    | ClimateEntityFeature.TURN_OFF
)

async def async_turn_on(self):
    await self.coordinator.command(self.device, "TurnOnRequest")

async def async_turn_off(self):
    await self.coordinator.command(self.device, "TurnOffRequest")
```

这样 HomeKit 里的电源按钮、HA 里的 `climate.toggle` 才能用。

## 6. 部署步骤

1. 把 `custom_components/cloudthink_broadlink/` 复制到 HA 配置目录的 `custom_components/`
2. 新建 `config/cloudthink_broadlink/`，放入：
   - `session.json`（见 02 篇）
   - `devices.json`（全量设备清单）
3. **重启 HA**（Python 模块必须重启才生效）
4. 设置 → 设备与服务 → 添加集成 → `CloudThink BroadLink`
5. 选择房间 → 选择灯光（默认"自动"）→ 提交
6. 每个房间重复一次

## 7. 文件权限

```bash
chmod 600 config/cloudthink_broadlink/session.json
```

> 注意：部分 NAS（如极空间）的 SMB 挂载会忽略 chmod，需要在 NAS 的文件管理器里设置。

## 8. 更新与会话过期

- **换会话**：只替换 `session.json`，不需要重启 HA（代码每次请求都会重读）
- **改设备清单**：替换 `devices.json` 后重新加载条目
- **改代码**：必须重启 HA

## 9. 与小米等其它生态共存

如果家里还有小米设备，建议：

- 小米设备用**官方 Xiaomi Home** 集成（支持中枢网关本地推送）
- 博联设备用本项目
- 两者在 HA 里统一编排，再一起桥接到 HomeKit
