"""好友 Hoshino 插件壳：Service 注册、群聊/私聊入口与错误兜底。

好友的查询逻辑、方向映射和列表排版在 ``friends/`` 包里；这里只负责把
Hoshino 的群聊触发器与私聊全局命令接到同一套处理函数上。写命令由工单 04
交付，本文件首版只注册三条查询命令。
"""

from __future__ import annotations

import traceback

from hoshino import Service
from hoshino.typing import CommandSession, CQEvent, HoshinoBot
from nonebot import on_command

from pcr_account import get_ready_service

from .friends.mentions import mentions_other_member
from .friends.queries import QUERIES, FriendQuery, run_query
from .friends.texts import OTHER_MEMBER, format_error

sv_help = """
【查好友】查看你的游戏好友列表（别名：好友列表）
【查好友申请】查看待我确认的申请（别名：收到的申请）
【查已发申请】查看我发出的申请（别名：发出的申请）
只操作发送者本人的默认绑定账号，群聊和私聊均可使用；当前只支持 B服/渠道服。
""".strip()

sv = Service(
    "好友",
    help_=sv_help,
    enable_on_default=True,
    visible=True,
    bundle="pcr好友",
)


async def _answer(user_id: int, query: FriendQuery) -> str:
    try:
        service = await get_ready_service()
        return await run_query(service, user_id, query)
    except Exception as exc:
        sv.logger.error(traceback.format_exc())
        return format_error(exc)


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


for _query in QUERIES:
    sv.on_fullmatch(_query.command, *_query.aliases)(_group_handler(_query))
    on_command(_query.command, aliases=_query.aliases)(_private_handler(_query))
