"""好友写命令：命令表、目标校验与五条写接口调用。不依赖 Hoshino。

每条写命令只处理一个目标：目标必须是完整的 13 位数字 ``viewer_id``，
不接受昵称、列表序号、批量或清空；指令发出即执行，不做二次确认。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple

from .access import with_default_account
from .texts import INVALID_TARGET

VIEWER_ID_PATTERN = re.compile(r"[0-9]{13}")


@dataclass(frozen=True)
class FriendWrite:
    command: str
    aliases: Tuple[str, ...]
    method: str
    success: str


ADD_FRIEND = FriendWrite(
    command="加好友",
    aliases=(),
    method="friend_request",
    success="已向 {viewer_id} 发送好友申请。",
)
ACCEPT_FRIEND = FriendWrite(
    command="同意好友",
    aliases=("接受好友",),
    method="friend_accept",
    success="已同意 {viewer_id} 的好友申请。",
)
REJECT_FRIEND = FriendWrite(
    command="拒绝好友",
    aliases=(),
    method="friend_reject",
    success="已拒绝 {viewer_id} 的好友申请。",
)
CANCEL_REQUEST = FriendWrite(
    command="取消申请",
    aliases=("取消好友申请",),
    method="friend_cancel",
    success="已取消向 {viewer_id} 发出的好友申请。",
)
REMOVE_FRIEND = FriendWrite(
    command="删好友",
    aliases=("删除好友",),
    method="friend_remove",
    success="已删除好友 {viewer_id}。",
)

WRITES = (
    ADD_FRIEND,
    ACCEPT_FRIEND,
    REJECT_FRIEND,
    CANCEL_REQUEST,
    REMOVE_FRIEND,
)


def parse_viewer_id(raw: Optional[str]) -> Optional[str]:
    """只接受完整的 13 位 ASCII 数字；缺失、昵称、序号和多余参数都返回 None。"""
    text = (raw or "").strip()
    if VIEWER_ID_PATTERN.fullmatch(text) is None:
        return None
    return text


async def run_write(
    service, user_id: int, write: FriendWrite, raw_target: Optional[str]
) -> str:
    """用发送者的默认账号发一次写请求，返回给用户看的文字。"""
    viewer_id = parse_viewer_id(raw_target)
    if viewer_id is None:
        return INVALID_TARGET

    async def send(client) -> str:
        await getattr(client, write.method)(
            target_viewer_id=int(viewer_id)
        )
        return write.success.format(viewer_id=viewer_id)

    return await with_default_account(service, user_id, send)
