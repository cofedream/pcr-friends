"""好友写入：默认账号解析、目标校验、写接口调用与错误路径。"""

import asyncio
import functools
from types import SimpleNamespace

import pytest

from friends import writes


def async_test(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))

    return wrapper


def account(platform=0):
    return SimpleNamespace(
        platform=platform, viewer_id=1234567890123, name="我", id=1
    )


class FakeWriteClient:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    async def _call(self, method, **kwargs):
        self.calls.append((method, kwargs))
        if self.error is not None:
            raise self.error
        return SimpleNamespace()

    async def friend_request(self, target_viewer_id):
        return await self._call(
            "friend_request", target_viewer_id=target_viewer_id
        )

    async def friend_accept(self, target_viewer_id):
        return await self._call(
            "friend_accept", target_viewer_id=target_viewer_id
        )

    async def friend_reject(self, target_viewer_id):
        return await self._call(
            "friend_reject", target_viewer_id=target_viewer_id
        )

    async def friend_cancel(self, target_viewer_id):
        return await self._call(
            "friend_cancel", target_viewer_id=target_viewer_id
        )

    async def friend_remove(self, target_viewer_id):
        return await self._call(
            "friend_remove", target_viewer_id=target_viewer_id
        )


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


def write_for(command):
    return next(item for item in writes.WRITES if item.command == command)


def test_write_commands_and_aliases_match_spec():
    mapping = {item.command: item.aliases for item in writes.WRITES}

    assert mapping == {
        "加好友": (),
        "同意好友": ("接受好友",),
        "拒绝好友": (),
        "取消申请": ("取消好友申请",),
        "删好友": ("删除好友",),
    }
    assert {item.command: item.method for item in writes.WRITES} == {
        "加好友": "friend_request",
        "同意好友": "friend_accept",
        "拒绝好友": "friend_reject",
        "取消申请": "friend_cancel",
        "删好友": "friend_remove",
    }


@async_test
async def test_add_friend_uses_default_account_and_sends_one_request_with_target():
    default = account()
    client = FakeWriteClient()
    service = FakeAccountService(default=default, client=client)

    text = await writes.run_write(
        service, 100, write_for("加好友"), "1234567890123"
    )

    assert service.default_calls == [100]
    # 默认路径：只传 account，不传 is_force=True（也不传任何额外参数）。
    assert service.queries == [(default, (), {})]
    assert client.calls == [
        ("friend_request", {"target_viewer_id": 1234567890123})
    ]
    assert text == "已向 1234567890123 发送好友申请。"


@async_test
async def test_each_write_command_sends_one_request_and_is_not_cached():
    cases = [
        ("加好友", "friend_request", "已向 {viewer_id} 发送好友申请。"),
        ("同意好友", "friend_accept", "已同意 {viewer_id} 的好友申请。"),
        ("拒绝好友", "friend_reject", "已拒绝 {viewer_id} 的好友申请。"),
        ("取消申请", "friend_cancel", "已取消向 {viewer_id} 发出的好友申请。"),
        ("删好友", "friend_remove", "已删除好友 {viewer_id}。"),
    ]
    for command, method, success in cases:
        client = FakeWriteClient()
        service = FakeAccountService(default=account(), client=client)

        text = await writes.run_write(
            service, 100, write_for(command), "4567890123456"
        )

        assert text == success.format(viewer_id="4567890123456"), command
        assert client.calls == [
            (method, {"target_viewer_id": 4567890123456})
        ], command
        assert len(service.queries) == 1, command
        assert service.queries[0] == (account(), (), {}), command

        # 再次执行仍重新请求，不缓存好友关系。
        await writes.run_write(
            service, 100, write_for(command), "4567890123456"
        )
        assert client.calls == [
            (method, {"target_viewer_id": 4567890123456}),
            (method, {"target_viewer_id": 4567890123456}),
        ], command


@async_test
async def test_invalid_missing_or_extra_targets_are_rejected_without_game_request():
    client = FakeWriteClient()
    service = FakeAccountService(default=account(), client=client)

    for raw in (
        None,
        "",
        "   ",
        "123456789012",
        "12345678901234",
        "12345678901a3",
        "１２３４５６７８９０１２３",
        "昵称",
        "1",
        "1234567890123 4567890123456",
        "1234567890123,4567890123456",
    ):
        text = await writes.run_write(
            service, 100, write_for("加好友"), raw
        )

        assert "13 位数字" in text, raw
        assert "一次只处理一个目标" in text, raw

    assert service.default_calls == []
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_without_bound_account_prompts_and_sends_no_game_request():
    client = FakeWriteClient()
    service = FakeAccountService(default=None, client=client)

    text = await writes.run_write(
        service, 100, write_for("加好友"), "1234567890123"
    )

    assert "还没有绑定账号" in text
    assert "绑定账号帮助" in text
    assert service.default_calls == [100]
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_taiwan_account_is_rejected_without_game_request():
    client = FakeWriteClient()
    service = FakeAccountService(default=account(platform=2), client=client)

    text = await writes.run_write(
        service, 100, write_for("加好友"), "1234567890123"
    )

    assert "当前好友功能只支持 B服/渠道服" in text
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_taken_over_session_returns_relogin_hint_without_forced_relogin():
    from pcr_account import SessionTakenOverError

    default = account()
    service = FakeAccountService(
        default=default, query_error=SessionTakenOverError()
    )

    text = await writes.run_write(
        service, 100, write_for("加好友"), "1234567890123"
    )

    assert "【重登pcr】" in text
    assert "重试" in text
    # 仍然只走默认路径，不传 is_force=True。
    assert service.queries == [(default, (), {})]


@async_test
async def test_session_expired_during_write_request_also_returns_relogin_hint():
    from pcr_client import SessionExpiredError

    client = FakeWriteClient(error=SessionExpiredError())
    service = FakeAccountService(default=account(), client=client)

    text = await writes.run_write(
        service, 100, write_for("删好友"), "1234567890123"
    )

    assert "【重登pcr】" in text
    assert client.calls == [
        ("friend_remove", {"target_viewer_id": 1234567890123})
    ]


@async_test
async def test_unexpected_write_api_error_is_not_swallowed():
    client = FakeWriteClient(error=RuntimeError("服务端炸了"))
    service = FakeAccountService(default=account(), client=client)

    with pytest.raises(RuntimeError, match="服务端炸了"):
        await writes.run_write(
            service, 100, write_for("拒绝好友"), "1234567890123"
        )


@async_test
async def test_maintenance_error_is_not_turned_into_session_hint():
    from pcr_client import MaintenanceError

    error = MaintenanceError("2026-01-01 00:00:00")
    client = FakeWriteClient(error=error)
    service = FakeAccountService(default=account(), client=client)

    with pytest.raises(MaintenanceError):
        await writes.run_write(
            service, 100, write_for("加好友"), "1234567890123"
        )

    assert client.calls == [
        ("friend_request", {"target_viewer_id": 1234567890123})
    ]
