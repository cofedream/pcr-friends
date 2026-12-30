"""好友列表的纯文本输出与错误提示。不依赖 Hoshino。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from pcr_client import MaintenanceError

UNKNOWN = "未知"

# 列表里的时间统一按游戏服务器所在时区展示，和运行 bot 的机器时区无关。
SHANGHAI = ZoneInfo("Asia/Shanghai")

NOT_BOUND = "你还没有绑定账号。发送【绑定账号帮助】查看绑定方式。"
TAIWAN_UNSUPPORTED = "当前好友功能只支持 B服/渠道服，暂不支持台服。"
OTHER_MEMBER = "好友指令只操作本人账号，不支持 @ 其他群成员。"
SESSION_TAKEN_OVER = (
    "游戏会话已失效（可能被顶号了）。若你已退出游戏，发送【重登pcr】后重试；"
    "否则请等游戏下线后再试。"
)
INVALID_TARGET = (
    "目标必须是完整的 13 位数字 viewer_id，例如：加好友 1234567890123；"
    "一次只处理一个目标。"
)
MAINTENANCE_FALLBACK = "游戏正在维护中，请耐心等待维护完成。"


def _field(value: Any) -> str:
    """缺失字段显示「未知」；0 和空串按原样展示。"""
    if value is None:
        return UNKNOWN
    text = str(value).strip()
    return text or UNKNOWN


def format_time(value: Any) -> str:
    """把 ``last_login_time``（Unix 秒）转成 Asia/Shanghai 的 ``YYYY-MM-DD HH:MM``。"""
    if value is None or value == "":
        return UNKNOWN
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return UNKNOWN
    if timestamp <= 0:
        return UNKNOWN
    try:
        return datetime.fromtimestamp(timestamp, SHANGHAI).strftime(
            "%Y-%m-%d %H:%M"
        )
    except (OverflowError, OSError, ValueError):
        return UNKNOWN


def format_friend_line(item: Any) -> str:
    """一行好友/申请：viewer_id 昵称 Lv.等级 最近登录 时间 战力 total_power。"""
    return (
        f"{_field(getattr(item, 'viewer_id', None))} "
        f"{_field(getattr(item, 'name', None))} "
        f"Lv.{_field(getattr(item, 'level', None))} "
        f"最近登录 {format_time(getattr(item, 'last_login_time', None))} "
        f"战力 {_field(getattr(item, 'total_power', None))}"
    )


def format_list(header: str, items: Iterable[Any]) -> str:
    """顶部是带实际条目数的标题，下面按接口返回顺序逐行列出。"""
    items = list(items)
    lines = [header.format(count=len(items))]
    lines.extend(format_friend_line(item) for item in items)
    return "\n".join(lines)


def format_error(exc: BaseException, label: str = "查询失败") -> str:
    if isinstance(exc, MaintenanceError):
        return str(exc).strip() or MAINTENANCE_FALLBACK
    detail = str(exc).strip() or type(exc).__name__
    return f"{label}：{detail}"


def format_write_error(exc: BaseException) -> str:
    return format_error(exc, "操作失败")
