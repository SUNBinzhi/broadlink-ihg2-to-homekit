# 博联 IHG2 接入 Home Assistant 与 Apple 家庭

**CloudThink BroadLink** 为使用微信「全屋智控」的博联 `IC.IHG2` 工程网关提供 Home Assistant 自定义集成。把灯、窗帘、空调等设备加入 HA 后，可通过 HomeKit Bridge 交给 Apple 家庭、Siri 和自动化控制。无需拆机或刷写网关。

[安装指南](docs/04-home-assistant.md) · [升级到 0.6](CHANGELOG.md) · [接入 Apple 家庭](docs/05-homekit.md) · [常见问题](docs/06-pitfalls.md) · [English](#english)

> [!IMPORTANT]
> **先确认适用范围。** 本项目依赖博联云端、有效的账号会话以及设备清单。适用于有权管理的 IHG2 系统，其他博联网关请先核对[硬件和控制入口](docs/01-hardware.md)。断网或会话失效时，这条控制链路会中断。

```mermaid
flowchart LR
    A["Apple 家庭 / Siri"] <--> B["HomeKit Bridge"]
    B <--> C["Home Assistant<br/>CloudThink BroadLink"]
    C <-->|HTTPS| D["博联云 houseproxy"]
    D <--> E["IHG2 网关"]
    E <--> F["家居设备"]
```

## 可以控制哪些设备？

| 设备 | HA 功能 | 使用建议 |
| --- | --- | --- |
| 灯与虚拟灯组 | 开关、调光、色温，按设备能力显示 | 先选总灯组，再补选独立灯 |
| 空调 | 电源、模式、目标温度、风速 | Apple 家庭显示的选项取决于配件类型 |
| 窗帘、窗纱 | 开合、目标位置 | 电机运行期间会读到中间位置 |
| 新风 | 开关 | 按房间接入 |
| 除湿机 | 电源、温湿度读数 | 桥接电源开关和湿度传感器，目标湿度不可写 |
| 环境传感器 | 温湿度、照度、PM2.5、CO₂ | 可用读数取决于型号和云端返回值 |

## 第一次安装

1. **准备两份本地文件。** 按[会话和清单指南](docs/02-capture.md)获取自己账号的 `session.json` 和 `devices.json`。保留设备的 `actions`。仓库中的 [examples](examples/) 仅演示格式。
2. **安装集成。** 在 HACS 的「自定义存储库」添加下方地址，类别选 **Integration**，下载 **CloudThink BroadLink**。手动安装可直接复制 [cloudthink_broadlink](custom_components/cloudthink_broadlink/) 文件夹。
3. **核对路径并重启 HA。** Docker 用户以容器内的 `/config` 为准。重启会中断运行中的自动化。
4. **从一个房间开始。** 在「设置 → 设备与服务 → 添加集成」搜索 **CloudThink BroadLink**，选择房间和灯组。先检查状态，再确认一盏灯的实际响应。
5. **按需桥接。** 在 [HomeKit Bridge](docs/05-homekit.md) 中选“包含”，逐个勾选实体。已有桥接可编辑原有筛选。

```text
https://github.com/SUNBinzhi/broadlink-ihg2-to-homekit
```

```text
/config/
├── custom_components/cloudthink_broadlink/    ← 集成代码
│   ├── manifest.json
│   └── …
└── cloudthink_broadlink/                      ← 仅保存在本地的数据
    ├── session.json
    └── devices.json
```

> [!WARNING]
> 会话、设备清单、抓包文件、备份和完整日志可能包含凭据与家庭信息。请勿将它们放进 Issue、截图、聊天或代码提交。参阅[隐私与清理](docs/07-privacy.md)。

## 已经在用 0.5？

先备份，再仅替换集成代码。保留原来的房间条目和两份数据文件。新版会按灯具能力调整控件，增加适用于 HomeKit 的除湿机电源和湿度实体，并限制多个房间同时访问云端的请求数。详见[升级、验证与回退](CHANGELOG.md)。

| 遇到的情况 | 先检查 |
| --- | --- |
| 灯只有开关 | 清单中的 `actions` 是否包含调光、色温能力 |
| 墙壁面板操作后 HA 稍晚更新 | 常规轮询间隔为 45 秒，连续失败会退避 |
| 多个房间同时不可用 | 先查网络和小程序，再查会话与权限 |
| 除湿机仍显示湿度调节 | 检查桥接是否仍选中了旧的 `humidifier` 实体 |

## 开发与反馈

- [接口与字段](docs/03-protocol.md) · [集成实现](docs/04-home-assistant.md) · [离线测试](tests/test_integration.py)
- 在 Python 3.14 虚拟环境中安装 `homeassistant==2026.12.3` 和 `pytest`，在仓库根目录执行 `python -m pytest -q`。测试使用模拟设备，不需要家庭凭据。
- 反馈问题请提供版本、设备类别、预期结果和脱敏后的错误类型。项目采用 [MIT 许可](LICENSE)，由社区维护，与厂商无隶属关系。

## English

A community Home Assistant integration for **BroadLink IC.IHG2** installations controlled through the WeChat mini program 全屋智控. It uses a private cloud API and requires a valid session. Install through HACS as a custom integration or copy the component manually. Keep both JSON files private, add one room at a time, then expose selected entities through HomeKit Bridge. See the [upgrade notes](CHANGELOG.md) before replacing an existing installation.
