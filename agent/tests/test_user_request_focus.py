"""A user question must guide S1 without becoming a source assertion."""
from unittest.mock import patch

from sense2act.bridge.envelope import build_envelope, signal_kind
from sense2act.stages.s1_signal import LLMSignalAnalyzer, envelope_evidence_seeds


def test_user_question_reaches_planning_but_not_evidence():
    question = "第四章是否列出了 GPU 数量与资质条件？"
    context = {
        "signal": {"id": None, "hits": [], "document": {
            "id": "doc_1", "title": "采购公告", "org_name": "采购人",
            "content_text": "公告正文待查", "url": "https://example.gov.cn/notice/1",
        }},
        "user_request": {"question": question,
                         "source_role": "user_selected_document_not_a_signal"},
    }
    envelope = build_envelope(context, "evt_user_1")
    assert envelope.request_origin == "user_request"
    assert envelope.requested_question == question
    assert not envelope_evidence_seeds(envelope)
    with patch("sense2act.stages.s1_signal.call_structured") as call:
        LLMSignalAnalyzer(object()).analyze_light(envelope, ["正常采购"])
        assert question in call.call_args.kwargs["user"]
        assert "不是事实或证据" in call.call_args.kwargs["user"]


def test_user_selected_news_is_dynamic_with_unverified_source_role():
    context = {"signal": {"id": None, "hits": [], "document": {
        "id": "doc_video", "doc_type": "news", "title": "官方发布会视频",
        "content_text": "带时间的字幕摘录", "url": "https://developer.apple.com/videos/play/example/",
        "publish_date": "2025-06-09"}},
        "user_request": {"subject": "产品框架", "question": "当前可用吗？",
                         "source_role": "user_selected_document_not_a_signal"}}
    assert signal_kind(context) == "rumor"
    envelope = build_envelope(context, "evt_video")
    assert envelope.request_origin == "user_request"
    assert envelope.rumor.watch_focus == "当前可用吗？"
    assert envelope.rumor.clues[0].author_type == "未核验"
