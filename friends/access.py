"""好友指令共用的账号入口：默认账号、平台限制与 ``query()`` 默认路径。

查询与写操作都必须走这里，保证两边使用同一套登录策略：只用发送者的默认
绑定账号、台服直接拒绝、共享会话被顶号时提示用户【重登pcr】而不在后台
强制重登（绝不传 ``is_force=True``）。
"""

from __future__ import annotations

from typing import Awaitable, Callable, TypeVar

from pcr_account import SessionTakenOverError
from pcr_client import Platform, SessionExpiredError

from .texts import NOT_BOUND, SESSION_TAKEN_OVER, TAIWAN_UNSUPPORTED

T = TypeVar("T")


async def with_default_account(
    service,
    user_id: int,
    request: Callable[[object], Awaitable[T]],
) -> T | str:
    """用发送者的默认账号执行一次 ``request(client)``，失败时返回提示文案。"""
    account = await service.default_account(user_id)
    if account is None:
        return NOT_BOUND
    if account.platform == Platform.tw_id.value:
        return TAIWAN_UNSUPPORTED

    try:
        client = await service.query(account)
        return await request(client)
    except (SessionTakenOverError, SessionExpiredError):
        return SESSION_TAKEN_OVER
