# MeaFolia Python SDK (`0.1.0-preview.4`)

零第三方依赖（仅 Python 3.8+ 标准库），支持离线计算与基于 RFC 9727 的公开发现及匿名排程调用。

> **状态说明**：当前处于本地预览与集成验收阶段，尚未发布到 PyPI，请勿向外部包仓库推送。

## 本地离线用法

```python
from meafolia import TimeWindow, find_common_slot

res = find_common_slot(
    [TimeWindow(540, 630), TimeWindow(570, 660)],
    duration_minutes=30,
)
print(res.to_dict())
# {'module': 'schedule.find_slots', 'version': '1.0.0',
#  'slot': {'start_minute': 570, 'end_minute': 600}, 'reason': 'found', 'fee_minor': 0}
```

## 连接 MeaFolia 公开服务（RFC 9727 自动发现）

```python
from meafolia import MeaFoliaClient

client = MeaFoliaClient("https://api.meafolia.com")
info = client.discover()
res = client.find_slots(
    [{"start_minute": 540, "end_minute": 630}, {"start_minute": 570, "end_minute": 660}],
    duration_minutes=30,
)
print(info.module, res.slot, res.reason)
```

## 安全与数据边界

- 远程地址强制 HTTPS，仅本机回环地址允许 HTTP；拒绝内嵌账号密码或重定向；
- 仅接受 2–8 个同一 UTC 日整数分钟区间及 1–240 分钟时长，不接收姓名、邮箱、日历文件或身份凭证；
- 仅返回建议结果，不创建预约、不发送邀请、不产生费用（`fee_minor == 0`）。
