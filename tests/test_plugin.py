"""插件壳：Service 注册、群聊/私聊入口、账号解析与错误提示。"""

import asyncio
import functools
from types import SimpleNamespace
from unittest.mock import AsyncMock

from pcr_account import SessionTakenOverError
from pcr_client import MaintenanceError


def async_test(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))

    return wrapper


def account(platform=0):
    return SimpleNamespace(
        platform=platform, viewer_id=1234567890123, name="我", id=1
    )


def item(**overrides):
    values = {
        "viewer_id": 1234567890123,
        "name": "栞栞",
        "level": 310,
        "last_login_time": 1_700_000_000,
        "total_power": 1234567,
    }
    values.update(overrides)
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


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send(self, event, message, **kwargs):
        self.sent.append((str(message), kwargs))


def bind_service(monkeypatch, plugin, service):
    async def fake_get_ready_service():
        return service

    monkeypatch.setattr(plugin.module, "get_ready_service", fake_get_ready_service)


def response_for(method):
    if method == "friend_list":
        return SimpleNamespace(friend_list=[item()], campaign_target_list=[])
    if method == "friend_pending_list":
        return SimpleNamespace(pending_list=[item()], friend_num=99)
    return SimpleNamespace(request_list=[item()], friend_num=99)


def group_event(user_id=100, self_id=999, message=None):
    return SimpleNamespace(
        user_id=user_id, self_id=self_id, message=[] if message is None else message
    )


def private_session(user_id=200, detail_type="private", self_id=999, message=None):
    return SimpleNamespace(
        ctx=SimpleNamespace(
            detail_type=detail_type,
            user_id=user_id,
            self_id=self_id,
            message=[] if message is None else message,
        ),
        send=AsyncMock(),
    )


def private_handler(plugin, name):
    return next(c.func for c in plugin.commands if c.name == name)


class FakeMessage(list):
    def extract_plain_text(self):
        return "".join(
            str((getattr(segment, "data", None) or {}).get("text", ""))
            for segment in self
            if getattr(segment, "type", None) == "text"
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


def write_group_event(text="", user_id=100, self_id=999, message=None):
    if message is None:
        message = FakeMessage(
            [SimpleNamespace(type="text", data={"text": text})]
        )
    return SimpleNamespace(
        user_id=user_id, self_id=self_id, message=message
    )


def private_write_session(
    user_id=200, arg="", detail_type="private", self_id=999, message=None
):
    return SimpleNamespace(
        ctx=SimpleNamespace(
            detail_type=detail_type,
            user_id=user_id,
            self_id=self_id,
            message=[] if message is None else message,
        ),
        send=AsyncMock(),
        current_arg_text=arg,
        current_arg=arg,
    )


def test_package_exports_registered_service(plugin):
    assert plugin.package.sv is plugin.sv


def test_service_metadata_help_and_defaults(plugin):
    assert plugin.sv.name == "好友"
    assert plugin.sv.bundle == "pcr好友"
    assert plugin.sv.visible is True
    assert plugin.sv.enable_on_default is True
    for word in ("查好友", "查好友申请", "查已发申请", "B服/渠道服"):
        assert word in plugin.sv.help


def test_group_triggers_cover_commands_and_aliases_only(plugin):
    assert set(plugin.sv.fullmatches) == {
        "查好友",
        "好友列表",
        "查好友申请",
        "收到的申请",
        "查已发申请",
        "发出的申请",
    }


def test_private_commands_cover_commands_and_aliases(plugin):
    mapping = {c.name: c.aliases for c in plugin.commands}
    assert mapping == {
        "查好友": ("好友列表",),
        "查好友申请": ("收到的申请",),
        "查已发申请": ("发出的申请",),
        "加好友": (),
        "同意好友": ("接受好友",),
        "拒绝好友": (),
        "取消申请": ("取消好友申请",),
        "删好友": ("删除好友",),
    }


def test_friend_help_command_is_not_registered(plugin):
    names = set(plugin.sv.fullmatches) | set(plugin.sv.prefixes)
    for command in plugin.commands:
        names.add(command.name)
        names.update(command.aliases)
    assert "好友帮助" not in names


def test_service_help_lists_write_commands_target_format_and_no_confirmation(plugin):
    help_text = plugin.sv.help
    for word in (
        "加好友",
        "同意好友",
        "接受好友",
        "拒绝好友",
        "取消申请",
        "取消好友申请",
        "删好友",
        "删除好友",
        "13 位数字",
        "二次确认",
    ):
        assert word in help_text, word


def test_group_prefix_triggers_cover_write_commands_and_aliases(plugin):
    assert set(plugin.sv.prefixes) == {
        "加好友",
        "同意好友",
        "接受好友",
        "拒绝好友",
        "取消申请",
        "取消好友申请",
        "删好友",
        "删除好友",
    }


@async_test
async def test_group_friend_query_uses_sender_default_account(plugin, monkeypatch):
    default = account()
    client = FakeClient({"friend_list": response_for("friend_list")})
    service = FakeAccountService(default=default, client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.fullmatches["查好友"](bot, group_event(user_id=100))

    assert len(bot.sent) == 1
    assert bot.sent[0][0] == "\n".join(
        [
            "好友 1 人",
            "1234567890123 栞栞 Lv.310 最近登录 2023-11-15 06:13 战力 1234567",
        ]
    )
    assert service.default_calls == [100]
    assert service.queries == [(default, (), {})]
    assert client.calls == ["friend_list"]


@async_test
async def test_group_triggers_and_aliases_each_call_their_own_query(plugin, monkeypatch):
    cases = [
        ("查好友", "friend_list", "好友 1 人"),
        ("好友列表", "friend_list", "好友 1 人"),
        ("查好友申请", "friend_pending_list", "待我确认的申请 1 条"),
        ("收到的申请", "friend_pending_list", "待我确认的申请 1 条"),
        ("查已发申请", "friend_request_list", "我发出的申请 1 条"),
        ("发出的申请", "friend_request_list", "我发出的申请 1 条"),
    ]
    for command, method, header in cases:
        client = FakeClient({method: response_for(method)})
        service = FakeAccountService(default=account(), client=client)
        bind_service(monkeypatch, plugin, service)
        bot = FakeBot()

        await plugin.sv.fullmatches[command](bot, group_event())

        assert len(bot.sent) == 1, command
        assert bot.sent[0][0].splitlines()[0] == header, command
        assert client.calls == [method], command
        assert len(service.queries) == 1, command


@async_test
async def test_group_at_other_member_is_rejected_before_any_query(plugin, monkeypatch):
    service = FakeAccountService(
        default=account(), client=FakeClient({"friend_list": response_for("friend_list")})
    )
    get_ready = AsyncMock(return_value=service)
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    bot = FakeBot()
    message = [
        SimpleNamespace(type="text", data={"text": "查好友"}),
        SimpleNamespace(type="at", data={"qq": "123456"}),
    ]

    await plugin.sv.fullmatches["查好友"](bot, group_event(message=message))

    assert len(bot.sent) == 1
    assert "只操作本人账号" in bot.sent[0][0]
    get_ready.assert_not_awaited()
    assert service.default_calls == []
    assert service.queries == []


@async_test
async def test_group_at_bot_and_at_all_are_not_treated_as_other_member(plugin, monkeypatch):
    service = FakeAccountService(
        default=account(),
        client=FakeClient({"friend_list": response_for("friend_list")}),
    )
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()
    message = [
        SimpleNamespace(type="at", data={"qq": "999"}),
        SimpleNamespace(type="at", data={"qq": "all"}),
        SimpleNamespace(type="text", data={"text": "查好友"}),
    ]

    await plugin.sv.fullmatches["查好友"](
        bot, group_event(self_id=999, message=message)
    )

    assert bot.sent[0][0].splitlines()[0] == "好友 1 人"
    assert len(service.queries) == 1


@async_test
async def test_group_without_bound_account_prompts_and_skips_game_request(plugin, monkeypatch):
    client = FakeClient()
    service = FakeAccountService(default=None, client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.fullmatches["查好友"](bot, group_event(user_id=100))

    text = bot.sent[0][0]
    assert "还没有绑定账号" in text
    assert "绑定账号帮助" in text
    assert service.default_calls == [100]
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_group_taiwan_account_is_rejected_without_game_request(plugin, monkeypatch):
    client = FakeClient()
    service = FakeAccountService(default=account(platform=2), client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.fullmatches["查好友"](bot, group_event())

    assert "当前好友功能只支持 B服/渠道服" in bot.sent[0][0]
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_group_taken_over_session_prompts_relogin(plugin, monkeypatch):
    service = FakeAccountService(
        default=account(), query_error=SessionTakenOverError()
    )
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.fullmatches["查好友"](bot, group_event())

    text = bot.sent[0][0]
    assert "【重登pcr】" in text
    assert "重试" in text


@async_test
async def test_group_api_error_is_reported_and_logged(plugin, monkeypatch):
    client = FakeClient(error=RuntimeError("服务端炸了"))
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.fullmatches["查好友"](bot, group_event())

    text = bot.sent[0][0]
    assert "查询失败" in text
    assert "服务端炸了" in text
    assert any(
        "RuntimeError" in message and "服务端炸了" in message
        for message in plugin.sv.logger.errors
    ), plugin.sv.logger.errors


@async_test
async def test_each_query_hits_api_again_without_cache(plugin, monkeypatch):
    client = FakeClient({"friend_list": response_for("friend_list")})
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)

    for _ in range(2):
        bot = FakeBot()
        await plugin.sv.fullmatches["查好友"](bot, group_event())
        assert bot.sent[0][0].splitlines()[0] == "好友 1 人"

    assert client.calls == ["friend_list", "friend_list"]
    assert len(service.queries) == 2


@async_test
async def test_private_handlers_use_sender_default_account(plugin, monkeypatch):
    cases = [
        ("查好友", "friend_list", "好友 1 人"),
        ("查好友申请", "friend_pending_list", "待我确认的申请 1 条"),
        ("查已发申请", "friend_request_list", "我发出的申请 1 条"),
    ]
    for name, method, header in cases:
        client = FakeClient({method: response_for(method)})
        default = account()
        service = FakeAccountService(default=default, client=client)
        bind_service(monkeypatch, plugin, service)
        session = private_session(user_id=200)

        await private_handler(plugin, name)(session)

        session.send.assert_awaited_once()
        text = session.send.await_args.args[0]
        assert text.splitlines()[0] == header, name
        assert service.default_calls == [200], name
        assert service.queries == [(default, (), {})], name
        assert client.calls == [method], name


@async_test
async def test_private_handler_ignores_group_messages(plugin, monkeypatch):
    get_ready = AsyncMock()
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    session = private_session(detail_type="group")

    await private_handler(plugin, "查好友")(session)

    get_ready.assert_not_awaited()
    session.send.assert_not_awaited()


@async_test
async def test_private_handler_rejects_mentioning_another_member(plugin, monkeypatch):
    get_ready = AsyncMock()
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    session = private_session(
        message=[SimpleNamespace(type="at", data={"qq": "123456"})]
    )

    await private_handler(plugin, "查好友")(session)

    text = session.send.await_args.args[0]
    assert "只操作本人账号" in text
    get_ready.assert_not_awaited()


@async_test
async def test_private_handler_reports_api_errors(plugin, monkeypatch):
    client = FakeClient(error=RuntimeError("服务端炸了"))
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    session = private_session()

    await private_handler(plugin, "查好友")(session)

    text = session.send.await_args.args[0]
    assert "查询失败" in text
    assert "服务端炸了" in text
    assert any("RuntimeError" in message for message in plugin.sv.logger.errors)


def maintenance_error():
    return MaintenanceError("2026-01-01 00:00:00")


@async_test
async def test_group_query_maintenance_returns_text_and_logs_only_warning(
    plugin, monkeypatch
):
    error = maintenance_error()
    client = FakeClient(error=error)
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.fullmatches["查好友"](bot, group_event())

    text = bot.sent[0][0]
    assert text == str(error).strip()
    assert "查询失败" not in text
    assert plugin.sv.logger.errors == []
    assert len(plugin.sv.logger.warnings) == 1
    assert text in plugin.sv.logger.warnings[0]
    assert "Traceback" not in plugin.sv.logger.warnings[0]


@async_test
async def test_private_query_maintenance_returns_text_and_logs_only_warning(
    plugin, monkeypatch
):
    error = maintenance_error()
    client = FakeClient(error=error)
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    session = private_session()

    await private_handler(plugin, "查好友")(session)

    text = session.send.await_args.args[0]
    assert text == str(error).strip()
    assert "查询失败" not in text
    assert plugin.sv.logger.errors == []
    assert len(plugin.sv.logger.warnings) == 1
    assert text in plugin.sv.logger.warnings[0]
    assert "Traceback" not in plugin.sv.logger.warnings[0]


@async_test
async def test_group_write_commands_and_aliases_call_their_write_method(
    plugin, monkeypatch
):
    cases = [
        ("加好友", "friend_request", "已向 {viewer_id} 发送好友申请。"),
        ("同意好友", "friend_accept", "已同意 {viewer_id} 的好友申请。"),
        ("接受好友", "friend_accept", "已同意 {viewer_id} 的好友申请。"),
        ("拒绝好友", "friend_reject", "已拒绝 {viewer_id} 的好友申请。"),
        (
            "取消申请",
            "friend_cancel",
            "已取消向 {viewer_id} 发出的好友申请。",
        ),
        (
            "取消好友申请",
            "friend_cancel",
            "已取消向 {viewer_id} 发出的好友申请。",
        ),
        ("删好友", "friend_remove", "已删除好友 {viewer_id}。"),
        ("删除好友", "friend_remove", "已删除好友 {viewer_id}。"),
    ]
    for command, method, success in cases:
        default = account()
        client = FakeWriteClient()
        service = FakeAccountService(default=default, client=client)
        bind_service(monkeypatch, plugin, service)
        bot = FakeBot()

        await plugin.sv.prefixes[command](
            bot, write_group_event("4567890123456")
        )

        assert len(bot.sent) == 1, command
        assert bot.sent[0][0] == success.format(
            viewer_id="4567890123456"
        ), command
        assert service.default_calls == [100], command
        assert service.queries == [(default, (), {})], command
        assert client.calls == [
            (method, {"target_viewer_id": 4567890123456})
        ], command


@async_test
async def test_private_write_handlers_use_sender_default_account(
    plugin, monkeypatch
):
    cases = [
        ("加好友", "friend_request", "已向 {viewer_id} 发送好友申请。"),
        ("同意好友", "friend_accept", "已同意 {viewer_id} 的好友申请。"),
        ("拒绝好友", "friend_reject", "已拒绝 {viewer_id} 的好友申请。"),
        (
            "取消申请",
            "friend_cancel",
            "已取消向 {viewer_id} 发出的好友申请。",
        ),
        ("删好友", "friend_remove", "已删除好友 {viewer_id}。"),
    ]
    for name, method, success in cases:
        default = account()
        client = FakeWriteClient()
        service = FakeAccountService(default=default, client=client)
        bind_service(monkeypatch, plugin, service)
        session = private_write_session(user_id=200, arg="4567890123456")

        await private_handler(plugin, name)(session)

        session.send.assert_awaited_once()
        text = session.send.await_args.args[0]
        assert text == success.format(viewer_id="4567890123456"), name
        assert service.default_calls == [200], name
        assert service.queries == [(default, (), {})], name
        assert client.calls == [
            (method, {"target_viewer_id": 4567890123456})
        ], name


@async_test
async def test_private_write_handler_ignores_group_messages(plugin, monkeypatch):
    get_ready = AsyncMock()
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    session = private_write_session(
        detail_type="group", arg="1234567890123"
    )

    await private_handler(plugin, "加好友")(session)

    get_ready.assert_not_awaited()
    session.send.assert_not_awaited()


@async_test
async def test_write_invalid_targets_are_rejected_before_service_or_game_request(
    plugin, monkeypatch
):
    get_ready = AsyncMock()
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    cases = [
        ("加好友", ""),
        ("加好友", "1234567890123 4567890123456"),
        ("删好友", "凯露"),
        ("同意好友", "123"),
        ("取消申请", "1234567890123 额外参数"),
    ]
    for command, raw in cases:
        bot = FakeBot()
        await plugin.sv.prefixes[command](
            bot, write_group_event(raw)
        )
        assert "13 位数字" in bot.sent[0][0], (command, raw)

        session = private_write_session(arg=raw)
        await private_handler(plugin, command)(session)
        assert "13 位数字" in session.send.await_args.args[0], (
            command,
            raw,
        )

    get_ready.assert_not_awaited()


@async_test
async def test_group_write_rejects_mentioning_another_member_before_service(
    plugin, monkeypatch
):
    get_ready = AsyncMock()
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    message = FakeMessage(
        [
            SimpleNamespace(type="text", data={"text": "1234567890123"}),
            SimpleNamespace(type="at", data={"qq": "123456"}),
        ]
    )
    bot = FakeBot()

    await plugin.sv.prefixes["加好友"](
        bot, write_group_event(message=message)
    )

    assert "只操作本人账号" in bot.sent[0][0]
    get_ready.assert_not_awaited()


@async_test
async def test_private_write_rejects_mentioning_another_member_before_service(
    plugin, monkeypatch
):
    get_ready = AsyncMock()
    monkeypatch.setattr(plugin.module, "get_ready_service", get_ready)
    session = private_write_session(
        arg="1234567890123",
        message=[SimpleNamespace(type="at", data={"qq": "123456"})],
    )

    await private_handler(plugin, "删好友")(session)

    assert "只操作本人账号" in session.send.await_args.args[0]
    get_ready.assert_not_awaited()


@async_test
async def test_group_write_without_bound_account_prompts_and_skips_request(
    plugin, monkeypatch
):
    client = FakeWriteClient()
    service = FakeAccountService(default=None, client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.prefixes["加好友"](
        bot, write_group_event("1234567890123")
    )

    text = bot.sent[0][0]
    assert "还没有绑定账号" in text
    assert "绑定账号帮助" in text
    assert service.default_calls == [100]
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_group_write_taiwan_account_is_rejected_without_request(
    plugin, monkeypatch
):
    client = FakeWriteClient()
    service = FakeAccountService(default=account(platform=2), client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.prefixes["删好友"](
        bot, write_group_event("1234567890123")
    )

    assert "当前好友功能只支持 B服/渠道服" in bot.sent[0][0]
    assert service.queries == []
    assert client.calls == []


@async_test
async def test_group_write_taken_over_session_prompts_relogin(
    plugin, monkeypatch
):
    default = account()
    service = FakeAccountService(
        default=default, query_error=SessionTakenOverError()
    )
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.prefixes["同意好友"](
        bot, write_group_event("1234567890123")
    )

    text = bot.sent[0][0]
    assert "【重登pcr】" in text
    assert "重试" in text
    assert service.queries == [(default, (), {})]


@async_test
async def test_group_write_api_error_is_reported_and_logged_without_success(
    plugin, monkeypatch
):
    client = FakeWriteClient(error=RuntimeError("服务端炸了"))
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.prefixes["加好友"](
        bot, write_group_event("1234567890123")
    )

    text = bot.sent[0][0]
    assert "操作失败" in text
    assert "服务端炸了" in text
    assert "发送好友申请" not in text
    assert any(
        "RuntimeError" in message and "服务端炸了" in message
        for message in plugin.sv.logger.errors
    ), plugin.sv.logger.errors


@async_test
async def test_group_write_maintenance_returns_text_and_logs_only_warning(
    plugin, monkeypatch
):
    error = maintenance_error()
    client = FakeWriteClient(error=error)
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    bot = FakeBot()

    await plugin.sv.prefixes["加好友"](
        bot, write_group_event("1234567890123")
    )

    text = bot.sent[0][0]
    assert text == str(error).strip()
    assert "操作失败" not in text
    assert "发送好友申请" not in text
    assert plugin.sv.logger.errors == []
    assert len(plugin.sv.logger.warnings) == 1
    assert text in plugin.sv.logger.warnings[0]
    assert "Traceback" not in plugin.sv.logger.warnings[0]


@async_test
async def test_private_write_api_error_is_reported_and_logged_without_success(
    plugin, monkeypatch
):
    client = FakeWriteClient(error=RuntimeError("服务端炸了"))
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    session = private_write_session(arg="1234567890123")

    await private_handler(plugin, "删好友")(session)

    text = session.send.await_args.args[0]
    assert "操作失败" in text
    assert "服务端炸了" in text
    assert "已删除好友" not in text
    assert any(
        "RuntimeError" in message and "服务端炸了" in message
        for message in plugin.sv.logger.errors
    ), plugin.sv.logger.errors


@async_test
async def test_private_write_maintenance_returns_text_and_logs_only_warning(
    plugin, monkeypatch
):
    error = maintenance_error()
    client = FakeWriteClient(error=error)
    service = FakeAccountService(default=account(), client=client)
    bind_service(monkeypatch, plugin, service)
    session = private_write_session(arg="1234567890123")

    await private_handler(plugin, "删好友")(session)

    text = session.send.await_args.args[0]
    assert text == str(error).strip()
    assert "操作失败" not in text
    assert "已删除好友" not in text
    assert plugin.sv.logger.errors == []
    assert len(plugin.sv.logger.warnings) == 1
    assert text in plugin.sv.logger.warnings[0]
    assert "Traceback" not in plugin.sv.logger.warnings[0]
