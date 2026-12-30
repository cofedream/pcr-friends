"""好友 Hoshino 插件壳：Service 注册、群聊/私聊入口与错误兜底。

好友的查询逻辑、方向映射和列表排版在 ``friends/`` 包里；这里只负责把
Hoshino 的群聊触发器与私聊全局命令接到同一套处理函数上。三条查询走
``on_fullmatch``，五条写命令走 ``on_prefix``（参数是 13 位数字
``viewer_id``），私聊都注册对应的全局命令。
"""

from __future__ import annotations

import traceback

from hoshino import Service
from hoshino.typing import CommandSession, CQEvent, HoshinoBot
from nonebot import on_command

from pcr_account import get_ready_service
from pcr_client import MaintenanceError

from .friends.mentions import mentions_other_member
from .friends.queries import QUERIES, FriendQuery, run_query
from .friends.texts import (
    INVALID_TARGET,
    OTHER_MEMBER,
    format_error,
    format_write_error,
)
from .friends.writes import (
    WRITES,
    FriendWrite,
    parse_viewer_id,
    run_write,
)

sv_help = """
【查好友】查看你的游戏好友列表（别名：好友列表）
【查好友申请】查看待我确认的申请（别名：收到的申请）
【查已发申请】查看我发出的申请（别名：发出的申请）
【加好友 viewer_id】向 13 位数字 viewer_id 的玩家发送好友申请
【同意好友 viewer_id】同意待我确认的申请（别名：接受好友）
【拒绝好友 viewer_id】拒绝待我确认的申请
【取消申请 viewer_id】取消我发出的申请（别名：取消好友申请）
【删好友 viewer_id】删除好友（别名：删除好友）
写指令的目标只能是完整的 13 位数字 viewer_id，一次只处理一个目标，发出即执行、无需二次确认。
只操作发送者本人的默认绑定账号，群聊和私聊均可使用；当前只支持 B服/渠道服。
""".strip()

sv = Service(
    "好友",
    help_=sv_help,
    enable_on_default=True,
    visible=True,
    bundle="pcr好友",
)


def _warn_maintenance(action: str, exc: BaseException) -> None:
    detail = str(exc).strip() or type(exc).__name__
    sv.logger.warning(f"好友{action}遇到游戏维护，已返回维护提示：{detail}")


async def _answer(user_id: int, query: FriendQuery) -> str:
    try:
        service = await get_ready_service()
        return await run_query(service, user_id, query)
    except MaintenanceError as exc:
        _warn_maintenance("查询", exc)
        return format_error(exc)
    except Exception as exc:
        sv.logger.error(traceback.format_exc())
        return format_error(exc)


async def _answer_write(
    user_id: int, write: FriendWrite, raw_target: str
) -> str:
    # 目标非法时直接拒绝，不加载账号服务、不发出游戏请求。
    if parse_viewer_id(raw_target) is None:
        return INVALID_TARGET
    try:
        service = await get_ready_service()
        return await run_write(service, user_id, write, raw_target)
    except MaintenanceError as exc:
        _warn_maintenance("操作", exc)
        return format_write_error(exc)
    except Exception as exc:
        sv.logger.error(traceback.format_exc())
        return format_write_error(exc)


def _mentions_other(event) -> bool:
    return mentions_other_member(
        getattr(event, "message", None),
        getattr(event, "self_id", None),
    )


def _group_handler(query: FriendQuery):
    async def handler(bot: HoshinoBot, ev: CQEvent):
        if _mentions_other(ev):
            await bot.send(ev, OTHER_MEMBER)
            return
        await bot.send(ev, await _answer(ev.user_id, query))

    return handler


def _private_handler(query: FriendQuery):
    async def handler(session: CommandSession):
        # 群消息由 Service 触发器处理，全局命令只负责私聊。
        if session.ctx.detail_type != "private":
            return
        if _mentions_other(session.ctx):
            await session.send(OTHER_MEMBER)
            return
        await session.send(await _answer(session.ctx.user_id, query))

    return handler


def _event_argument(ev) -> str:
    message = getattr(ev, "message", None)
    extract = getattr(message, "extract_plain_text", None)
    if not callable(extract):
        return ""
    return extract().strip()


def _session_argument(session) -> str:
    arg = getattr(session, "current_arg_text", "") or ""
    return str(arg).strip()


def _group_write_handler(write: FriendWrite):
    async def handler(bot: HoshinoBot, ev: CQEvent):
        if _mentions_other(ev):
            await bot.send(ev, OTHER_MEMBER)
            return
        await bot.send(
            ev,
            await _answer_write(
                ev.user_id, write, _event_argument(ev)
            ),
        )

    return handler


def _private_write_handler(write: FriendWrite):
    async def handler(session: CommandSession):
        if session.ctx.detail_type != "private":
            return
        if _mentions_other(session.ctx):
            await session.send(OTHER_MEMBER)
            return
        await session.send(
            await _answer_write(
                session.ctx.user_id, write, _session_argument(session)
            )
        )

    return handler


for _query in QUERIES:
    sv.on_fullmatch(_query.command, *_query.aliases)(_group_handler(_query))
    on_command(_query.command, aliases=_query.aliases)(_private_handler(_query))

for _write in WRITES:
    sv.on_prefix(_write.command, *_write.aliases)(
        _group_write_handler(_write)
    )
    on_command(_write.command, aliases=_write.aliases)(
        _private_write_handler(_write)
    )
