"""好友查询：默认账号解析、实时请求、方向映射与错误路径。"""

import asyncio
import functools
from types import SimpleNamespace

import pytest

from friends import queries


def async_test(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))

    return wrapper


def account(platform=0):
    return SimpleNamespace(
        platform=platform, viewer_id=1234567890123, name="我", id=1
    )


def item(viewer_id=1234567890123, name="栞栞", level=310, last_login_time=1_700_000_000,
         total_power=1234567, **extra):
    values = {
        "viewer_id": viewer_id,
        "name": name,
        "level": level,
        "last_login_time": last_login_time,
        "total_power": total_power,
    }
    values.update(extra)
    return SimpleNamespace(**values)


class FakeClient:
    def __init__(self, responses=None, error=None):
        self.calls = []
        self.responses = responses or {}
        self.error = error

    async def _call(self, method):
        self.calls.append(method)
        if self.error is not None:
            raise self.error
        return self.responses.get(method)

    async def friend_list(self):
        return await self._call("friend_list")

    async def friend_pending_list(self):
        return await self._call("friend_pending_list")

    async def friend_request_list(self):
        return await self._call("friend_request_list")


class FakeAccountService:
    def __init__(self, default=None, client=None, query_error=None):
        self.default = default
        self.client = client
        self.query_error = query_error
        self.default_calls = []
        self.queries = []

    async def default_account(self, user_id):
        self.default_calls.append(user_id)
        return self.default

    async def query(self, account, *args, **kwargs):
        self.queries.append((account, args, kwargs))
        if self.query_error is not None:
            raise self.query_error
        return self.client


@async_test
async def test_friend_list_uses_default_account_and_default_query_path():
    default = account()
    client = FakeClient(
        {
            "friend_list": SimpleNamespace(
                friend_list=[
                    item(),
                    item(
                        viewer_id=4567890123456,
                        name="凯露",
                        level=280,
                        last_login_time=None,
                        total_power=999,
                    ),
                ],
                campaign_target_list=[],
            )
        }
    )
    service = FakeAccountService(default=default, client=client)

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert service.default_calls == [100]
    # 默认路径：只传 account，不传 is_force=True（也不传任何额外参数）。
    assert service.queries == [(default, (), {})]
    assert client.calls == ["friend_list"]
    assert text == "\n".join(
        [
            "好友 2 人",
            "1234567890123 栞栞 Lv.310 最近登录 2023-11-15 06:13 战力 1234567",
            "4567890123456 凯露 Lv.280 最近登录 未知 战力 999",
        ]
    )


@async_test
async def test_empty_friend_list_reports_zero():
    service = FakeAccountService(
        default=account(),
        client=FakeClient(
            {"friend_list": SimpleNamespace(friend_list=[], campaign_target_list=[])}
        ),
    )

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert text == "好友 0 人"


@async_test
async def test_without_bound_account_prompts_and_sends_no_game_request():
    client = FakeClient()
    service = FakeAccountService(default=None, client=client)

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert "还没有绑定账号" in text
    assert "绑定账号帮助" in text
    assert service.default_calls == [100]
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_taiwan_account_is_rejected_without_game_request():
    client = FakeClient()
    service = FakeAccountService(default=account(platform=2), client=client)

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert "当前好友功能只支持 B服/渠道服" in text
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_taken_over_session_returns_relogin_hint():
    from pcr_account import SessionTakenOverError

    service = FakeAccountService(
        default=account(), query_error=SessionTakenOverError()
    )

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert "【重登pcr】" in text
    assert "重试" in text


@async_test
async def test_session_expired_during_request_also_returns_relogin_hint():
    from pcr_client import SessionExpiredError

    client = FakeClient(error=SessionExpiredError())
    service = FakeAccountService(default=account(), client=client)

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert "【重登pcr】" in text
    assert client.calls == ["friend_list"]


@async_test
async def test_incoming_application_query_maps_to_pending_list_and_report_count():
    client = FakeClient(
        {
            "friend_pending_list": SimpleNamespace(
                pending_list=[item(), item(viewer_id=4567890123456, name="凯露")],
                # 语义未确认的上限数字不参与输出。
                friend_num=99,
                campaign_target_list=[],
            )
        }
    )
    service = FakeAccountService(default=account(), client=client)

    text = await queries.run_query(service, 100, queries.INCOMING_QUERY)

    assert client.calls == ["friend_pending_list"]
    lines = text.splitlines()
    assert lines[0] == "待我确认的申请 2 条"
    assert len(lines) == 3
    assert "friend_num" not in text
    assert "99" not in text


@async_test
async def test_outgoing_application_query_maps_to_request_list_and_report_count():
    client = FakeClient(
        {
            "friend_request_list": SimpleNamespace(
                request_list=[item(viewer_id=4567890123456, name="凯露")],
                friend_num=99,
                campaign_target_list=[],
            )
        }
    )
    service = FakeAccountService(default=account(), client=client)

    text = await queries.run_query(service, 100, queries.OUTGOING_QUERY)

    assert client.calls == ["friend_request_list"]
    assert text.splitlines()[0] == "我发出的申请 1 条"
    assert "凯露" in text


@async_test
async def test_query_order_and_missing_fields_are_kept():
    first = item(viewer_id=1111111111111, name="甲")
    second = item(viewer_id=2222222222222, name=None, level=None,
                  last_login_time=None, total_power=None)
    client = FakeClient(
        {"friend_list": SimpleNamespace(friend_list=[first, second])}
    )
    service = FakeAccountService(default=account(), client=client)

    text = await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    lines = text.splitlines()
    assert lines[1].startswith("1111111111111 甲 ")
    assert lines[2] == (
        "2222222222222 未知 Lv.未知 最近登录 未知 战力 未知"
    )


@async_test
async def test_unexpected_api_error_is_not_swallowed():
    client = FakeClient(error=RuntimeError("服务端炸了"))
    service = FakeAccountService(default=account(), client=client)

    with pytest.raises(RuntimeError, match="服务端炸了"):
        await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)


@async_test
async def test_maintenance_error_is_not_turned_into_session_hint():
    from pcr_client import MaintenanceError

    error = MaintenanceError("2026-01-01 00:00:00")
    client = FakeClient(error=error)
    service = FakeAccountService(default=account(), client=client)

    with pytest.raises(MaintenanceError):
        await queries.run_query(service, 100, queries.FRIEND_LIST_QUERY)

    assert client.calls == ["friend_list"]
