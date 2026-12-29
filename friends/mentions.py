"""判断消息是否 @ 了其他群成员（@bot 与 @全体成员不算）。"""

from __future__ import annotations

from typing import Any, Iterable, Optional


def mentions_other_member(message: Optional[Iterable[Any]], self_id: Any = None) -> bool:
    """消息里有指向别人的 ``at`` 段时返回 True。

    ``@全体成员``（``qq == "all"``）是广播，包含本 bot；指向本 bot 的
    ``at`` 也不代表操作别人。两者都放行，其余 ``at`` 一律算 @ 了别人。
    """
    for segment in message or ():
        if getattr(segment, "type", None) != "at":
            continue
        data = getattr(segment, "data", None) or {}
        qq = data.get("qq")
        if qq is None:
            continue
        target = str(qq)
        if not target or target == "all":
            continue
        if self_id is not None and target == str(self_id):
            continue
        return True
    return False
