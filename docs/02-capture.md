# 02 · 准备自己的两份 JSON 文件

新的桌面工具可以先用[微信监听](checker.md)一键抓到完整的 `devices.json` 和 `session.json`；已有会话也可走「云端发现 → 另存清单」。成功后跳过下面手动整理的部分。

已有本人授权导出的文件，可以直接跳到第 6、7 节核对结构。示例只展示字段，不能登录或控制设备。真实文件应留在仓库和同步盘之外。

| 文件 | 内容 | 常见错误 |
| --- | --- | --- |
| [devices.json](../examples/devices.json.example) | 设备数组，保留 actions 和原始 details | 把整个响应对象保存为清单 |
| [session.json](../examples/session.json.example) | 同一个家庭的接口地址、请求头和 cookie | 混用了不同家庭的会话或保留了占位符 |

优先向服务方询问个人数据导出方式。以下旧版诊断说明仅适用于本人有权调试的环境。代理可能影响其他程序并记录无关隐私。不要在共享电脑上操作，不要绕过客户端的证书保护。若客户端拒绝连接，停止并恢复环境。

## 1. 本机诊断环境

如确有需要，使用 [mitmproxy 安装说明](https://docs.mitmproxy.org/stable/overview/installation/) 中对应系统的发行版。在单独的私人工作目录运行，仅监听本机回环地址。

```text
mitmdump --listen-host 127.0.0.1 --listen-port 8080 -w flows.mitm
```

## 2. 设置系统代理

先记下原设置，退出不相关的应用。只在本人管理的测试环境中临时使用本机代理。

- macOS 的网络设置中，查看当前连接的代理选项。
- Windows 的「设置 → 网络和 Internet → 代理」中，查看手动代理选项。

本机地址为 `127.0.0.1`，端口为 `8080`。不要开放给局域网。

## 3. 证书和授权

信任代理证书会改变系统的信任范围。不了解影响时请停止，向服务方申请导出。仅在自有隔离测试环境参考[工具的证书说明](https://docs.mitmproxy.org/stable/concepts/certificates/)，用完恢复。

## 4. 在小程序查看设备

先打开设备列表并查看一台设备状态。无需批量开关灯具、启动电机或触发场景。若没有对应数据，不要猜测参数。

## 5. 找到关键请求

停止 mitmproxy，用脚本扫描 flows 文件：

```python
from mitmproxy import io, http

with open("flows.mitm", "rb") as f:
    for flow in io.FlowReader(f).stream():
        if not isinstance(flow, http.HTTPFlow):
            continue
        if "houseproxy" in flow.request.path:
            print(flow.request.method, flow.request.pretty_url)
```

你会看到类似：

```
POST https://app-service-chn-xxxxxxxx.ibroadlink.com/appfront/v1/houseproxy/v1/dueros
```

这条就是控制入口。

## 6. 提取会话（session.json）

从**任意一条**成功请求里取出：

- 请求头：`loginsession`、`userid`、`familyid`、`licenseid`、`activationcode`、`companyid`
- 请求体：`payload.cookie`

写成：

```json
{
  "url": "https://app-service-chn-xxxxxxxx.ibroadlink.com/appfront/v1/houseproxy/v1/dueros",
  "headers": {
    "loginsession": "<会话>",
    "userid": "<用户ID>",
    "familyid": "<家庭ID>",
    "licenseid": "<授权ID>",
    "activationcode": "<固定授权码>",
    "companyid": "<厂商ID>",
    "Content-Type": "application/json"
  },
  "cookie": "<设备 cookie（Base64）>"
}
```

> `datatrace` 是埋点，可以丢弃；`messageid` 每次随机。

## 7. 提取设备清单（devices.json）

从 `DiscoverAppliancesRequest` 的响应里导出 `discoveredAppliances` 数组，
这就是全屋设备清单（含每个设备的 `additionalApplianceDetails`）。

**不要手改这份文件**：`applianceId` 和 `additionalApplianceDetails` 必须成对出现。

## 8. 清理与验证

停止代理，恢复之前的代理设置。移除本次临时信任的证书并清理临时文件，见[隐私说明](07-privacy.md)。两份 JSON 保存为无 BOM 的 UTF-8。Windows 请检查文件扩展名，避免保存成 .json.txt。

从[检查工具](checker.md)先加载清单，再加载会话。不要把原始文件交给 AI。
