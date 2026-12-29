"""消息里是否 @ 了其他群成员（@bot 与 @全体成员不算）。"""

from types import SimpleNamespace

from friends.mentions import mentions_other_member


def segment(type_, **data):
    return SimpleNamespace(type=type_, data=data)


def test_text_only_message_does_not_mention_others():
    message = [segment("text", text="查好友")]

    assert mentions_other_member(message, self_id=999) is False


def test_at_other_member_is_detected():
    message = [segment("text", text="查好友"), segment("at", qq="123456")]

    assert mentions_other_member(message, self_id=999) is True


def test_at_bot_and_at_all_are_allowed():
    message = [
        segment("at", qq="999"),
        segment("at", qq="all"),
        segment("text", text="查好友"),
    ]

    assert mentions_other_member(message, self_id=999) is False


def test_empty_or_missing_message_is_not_mention():
    assert mentions_other_member(None, self_id=999) is False
    assert mentions_other_member([], self_id=999) is False
