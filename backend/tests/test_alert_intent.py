"""Only validate structured model decisions against the current message."""
from smartflight.agent.extract_preference import AlertDecision


def test_authorized_recipient():
    text = "请有票时通知 me@example.com"
    decision = AlertDecision(intent="create", email="me@example.com", evidence=text)
    assert decision.validated_request(text)["enabled"]


def test_no_replay_or_invented_recipient():
    decision = AlertDecision(intent="create", email="other@example.com", evidence="通知我")
    assert decision.validated_request("通知我 me@example.com")["intent"] == "clarify"
    assert decision.validated_request("重新查票")["intent"] == "clarify"


def test_cancel_requires_scope():
    decision = AlertDecision(intent="cancel", evidence="取消提醒")
    assert decision.validated_request("取消提醒")["intent"] == "clarify"
    assert AlertDecision(intent="cancel", evidence="取消全部提醒", all_in_session=True).validated_request("取消全部提醒")["intent"] == "cancel"
