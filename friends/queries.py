"""好友查询：账号解析、实时请求与方向映射。不依赖 Hoshino。

``pending_list`` / ``request_list`` 的收发方向还没有真实账号验证；首版按
字面含义假设：

- 查「待我确认的申请」→ ``friend_pending_list`` 的 ``pending_list``；
- 查「我发出的申请」→ ``friend_request_list`` 的 ``request_list``。

方向集中在 :data:`INCOMING_ENDPOINT` / :data:`OUTGOING_ENDPOINT` 两个常量里；
工单 06 实测若发现相反，只对调这两个常量即可（命令名、标题和文案保持不
变）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from pcr_account import SessionTakenOverError
from pcr_client import Platform, SessionExpiredError

from .texts import (
    NOT_BOUND,
    SESSION_TAKEN_OVER,
    TAIWAN_UNSUPPORTED,
    format_list,
)

# 方向映射（首版假设，待工单 06 真实账号确认）：(客户端方法, 响应字段)。
INCOMING_ENDPOINT = ("friend_pending_list", "pending_list")
OUTGOING_ENDPOINT = ("friend_request_list", "request_list")

FRIEND_HEADER = "好友 {count} 人"
INCOMING_HEADER = "待我确认的申请 {count} 条"
OUTGOING_HEADER = "我发出的申请 {count} 条"


@dataclass(frozen=True)
class FriendQuery:
    command: str
    aliases: Tuple[str, ...]
    method: str
    response_field: str
    header: str


FRIEND_LIST_QUERY = FriendQuery(
    command="查好友",
    aliases=("好友列表",),
    method="friend_list",
    response_field="friend_list",
    header=FRIEND_HEADER,
)
INCOMING_QUERY = FriendQuery(
    command="查好友申请",
    aliases=("收到的申请",),
    method=INCOMING_ENDPOINT[0],
    response_field=INCOMING_ENDPOINT[1],
    header=INCOMING_HEADER,
)
OUTGOING_QUERY = FriendQuery(
    command="查已发申请",
    aliases=("发出的申请",),
    method=OUTGOING_ENDPOINT[0],
    response_field=OUTGOING_ENDPOINT[1],
    header=OUTGOING_HEADER,
)

QUERIES = (FRIEND_LIST_QUERY, INCOMING_QUERY, OUTGOING_QUERY)


async def run_query(service, user_id: int, query: FriendQuery) -> str:
    """用发送者的默认绑定账号实时查一次，返回给用户看的文字。

    ``service`` 是 pcr-account 的 ``AccountService``（或测试替身），需要提供
    ``default_account(user_id)`` 与 ``query(account)``。请求始终走
    ``query(account)`` 默认路径，不传 ``is_force=True``：共享会话被顶号时
    只提示用户【重登pcr】，不在后台自动强制重登把玩家踢下线。
    """
    account = await service.default_account(user_id)
    if account is None:
        return NOT_BOUND
    if account.platform == Platform.tw_id.value:
        return TAIWAN_UNSUPPORTED

    try:
        client = await service.query(account)
        response = await getattr(client, query.method)()
    except (SessionTakenOverError, SessionExpiredError):
        return SESSION_TAKEN_OVER

    items = getattr(response, query.response_field, None) or []
    return format_list(query.header, items)
