"""好友列表的文字输出：字段顺序、时间格式与缺失字段。"""

from types import SimpleNamespace

from pcr_client import MaintenanceError

from friends import texts


def friend(**overrides):
    values = {
        "viewer_id": 1234567890123,
        "name": "栞栞",
        "level": 310,
        "last_login_time": 1_700_000_000,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_friend_line_shows_fields_in_fixed_order():
    line = texts.format_friend_line(friend())

    assert line == (
        "1234567890123 栞栞 Lv.310 最近登录 2023-11-15 06:13"
    )


def test_total_power_is_not_shown():
    line = texts.format_friend_line(friend(total_power=987654321))

    assert "战力" not in line
    assert "987654321" not in line


def test_missing_fields_show_unknown():
    item = friend(
        viewer_id=None,
        name=None,
        level=None,
        last_login_time=None,
    )

    assert texts.format_friend_line(item) == (
        "未知 未知 Lv.未知 最近登录 未知"
    )


def test_last_login_time_is_asia_shanghai_local_time():
    # 1735689600 = 2025-01-01 00:00:00 UTC = 2025-01-01 08:00 Asia/Shanghai
    assert texts.format_time(1_735_689_600) == "2025-01-01 08:00"


def test_invalid_or_missing_time_shows_unknown():
    for value in (None, "", "不是时间", 0, -1):
        assert texts.format_time(value) == "未知", value


def test_list_header_uses_actual_item_count():
    text = texts.format_list("好友 {count} 人", [friend(), friend(name="凯露")])

    lines = text.splitlines()
    assert lines[0] == "好友 2 人"
    assert len(lines) == 3
    assert lines[1].startswith("1234567890123 栞栞 ")
    assert lines[2].startswith("1234567890123 凯露 ")


def test_empty_list_keeps_header_only():
    assert texts.format_list("好友 {count} 人", []) == "好友 0 人"


def test_error_text_is_readable_and_falls_back_to_type_name():
    assert texts.format_error(RuntimeError("服务端炸了")) == "查询失败：服务端炸了"
    assert texts.format_error(RuntimeError()) == "查询失败：RuntimeError"


def test_invalid_target_text_requires_13_digits_and_one_target():
    assert "13 位数字" in texts.INVALID_TARGET
    assert "一次只处理一个目标" in texts.INVALID_TARGET


def test_write_error_text_is_readable_and_uses_operation_label():
    assert texts.format_write_error(RuntimeError("网络炸了")) == "操作失败：网络炸了"
    assert texts.format_write_error(RuntimeError()) == "操作失败：RuntimeError"


class EmptyMaintenanceError(MaintenanceError):
    def __init__(self):
        Exception.__init__(self)

    def __str__(self):
        return "  "


def test_maintenance_error_returns_its_own_text_without_label():
    error = MaintenanceError("2026-01-01 00:00:00")
    expected = str(error).strip()

    assert expected
    assert texts.format_error(error) == expected
    assert texts.format_write_error(error) == expected
    assert "查询失败" not in texts.format_error(error)
    assert "操作失败" not in texts.format_write_error(error)


def test_empty_maintenance_text_falls_back_to_generic_message():
    error = EmptyMaintenanceError()

    assert texts.format_error(error) == texts.MAINTENANCE_FALLBACK
    assert texts.format_write_error(error) == texts.MAINTENANCE_FALLBACK
    assert "维护" in texts.MAINTENANCE_FALLBACK
