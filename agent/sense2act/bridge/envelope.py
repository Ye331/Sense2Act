"""后端调查 context → 调查信封(纯代码映射,不走 LLM)。

信号命中(hits)由 signal-service 写入,detail 约定带 score / explanation / reliable:
- 招投标信号:还原成 TenderSignal 的四个检测器——检测解释因此成为调查的第一批证据(检测-调查置信贯通);
- 新闻信号(rule_type=news_event):detail.rumor 即 RumorSignal 载荷,线索卡成为第一批证据。
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..models.envelope import (AmountHistory, ClueCard, DetectorScore, FrequencyHistory,
                               InvestigationEnvelope, NoveltyHistory, RumorSignal, TenderSignal)

# 后端 rule_type → TenderSignal 字段
DETECTORS = {
    "amount_anomaly": "amount_anomaly",
    "frequency_burst": "frequency_anomaly",
    "novelty": "novelty_anomaly",
    "semantic_match": "relevance",
}


def _detector(hit: dict) -> DetectorScore:
    detail = hit.get("detail") or {}
    raw = detail.get("score", hit.get("weight", 0))
    score = min(max(float(raw if raw is not None else 0), 0.0), 1.0)
    return DetectorScore(
        score=round(score, 4),
        explanation=str(detail.get("explanation") or f"{hit.get('rule_type')} 命中(权重 {hit.get('weight')})"),
        basis_sufficient=bool(detail.get("reliable", True)))


def _float(value) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


NEWS_RULE = "news_event"
_PROJECT_NO_RE = re.compile(r"项目编号\s*[:：]\s*([A-Za-z0-9][A-Za-z0-9._-]{3,80})")


def _project_id(doc: dict, details: dict) -> str:
    """只取业务项目编号；Backend 的 doc_* 主键绝不能冒充项目编号。"""
    for detail in details.values():
        value = str((detail or {}).get("project_id") or "").strip()
        if value:
            return value
    text = f"{doc.get('title') or ''}\n{doc.get('content_text') or ''}"
    match = _PROJECT_NO_RE.search(text)
    return match.group(1).rstrip(".。,，;；") if match else ""


def signal_kind(context: dict) -> str:
    """信号类型:带新闻事件命中的是 rumor(传闻/动态核实),其余按招投标处理。"""
    request = context.get("user_request") or {}
    document = (context.get("signal") or {}).get("document") or {}
    if request.get("source_role") == "user_selected_document_not_a_signal" and document.get("doc_type") == "news":
        return "rumor"
    hits = (context.get("signal") or {}).get("hits") or []
    return "rumor" if any(h.get("rule_type") == NEWS_RULE for h in hits) else "tender"


def build_envelope(context: dict, event_id: str) -> InvestigationEnvelope:
    signal = context.get("signal") or {}
    doc = signal.get("document") or {}
    if not doc:
        raise ValueError("调查 context 缺少信号文档,无法装配信封")
    request = context.get("user_request") or {}
    if request.get("source_role") == "user_selected_document_not_a_signal" and doc.get("doc_type") == "news":
        url = str(doc.get("url") or "")
        host = urlsplit(url).hostname or "unknown_source"
        question = str(request.get("question") or "").strip()
        documents = [doc, *(request.get("supporting_documents") or [])]
        clues = []
        seen = set()
        for material in documents:
            if material["id"] in seen:
                continue
            seen.add(material["id"])
            material_url = str(material.get("url") or "")
            clues.append(ClueCard(
                clue_id=str(material["id"]), source=urlsplit(material_url).hostname or "unknown_source",
                platform="collected_web", title=str(material.get("title") or ""),
                content=str(material.get("content_text") or ""), url=material_url,
                published_at=str(material.get("publish_date") or ""), author_type="未核验"))
        source = RumorSignal(
            subject_name=str(request.get("subject") or doc.get("title") or "待核主体"),
            summary=str(doc.get("title") or "待核公开材料"), source=host,
            signal_time=str(doc.get("publish_date") or ""), watch_focus=question,
            clues=clues)
        return InvestigationEnvelope(kind="rumor", event_id=event_id, rumor=source,
                                     request_origin="user_request", requested_question=question)
    hits = signal.get("hits") or []
    if signal_kind(context) == "rumor":
        rumor = next(h for h in hits if h.get("rule_type") == NEWS_RULE).get("detail", {}).get("rumor")
        if not rumor:
            raise ValueError("新闻信号缺少 rumor 载荷(signal-service/bridge/news.py 写入),无法装配信封")
        return InvestigationEnvelope(kind="rumor", event_id=event_id, rumor=RumorSignal.model_validate(rumor))
    detectors = {DETECTORS[h["rule_type"]]: _detector(h) for h in hits if h.get("rule_type") in DETECTORS}
    details = {h.get("rule_type"): h.get("detail") or {} for h in hits}

    amount = details.get("amount_anomaly", {})
    novelty = details.get("novelty", {})
    frequency = details.get("frequency_burst", {})
    relevance = details.get("semantic_match", {})
    summary = (doc.get("content_text") or "").strip()
    tender = TenderSignal(
        project_id=_project_id(doc, details),
        project_name=doc.get("title") or doc["id"],
        purchaser=doc.get("org_name") or "",
        amount_yuan=_float(doc.get("amount")),
        published_date=str(doc.get("publish_date") or ""),
        domain=doc.get("category") or "",
        project_summary=summary[:1500] if summary else "(公告正文未采集)",
        source_url=doc.get("url") or "",
        company_profile=str(relevance.get("profile") or ""),
        amount_history=AmountHistory(
            historical_median_amount_yuan=_float(amount.get("historical_median")),
            amount_ratio=_float(amount.get("ratio")),
            history_count=amount.get("samples")) if amount else None,
        novelty_history=NoveltyHistory(
            history_count=novelty.get("samples"),
            max_history_similarity=_float(novelty.get("max_similarity"))) if novelty else None,
        frequency_history=FrequencyHistory(
            window_days=frequency.get("window_days"), recent_count=frequency.get("recent_count"),
            historical_window_average_count=_float(frequency.get("historical_average")),
            frequency_ratio=_float(frequency.get("ratio"))) if frequency else None,
        **detectors,
    )
    request = context.get("user_request") or {}
    question = str(request.get("question") or "").strip() if request.get("source_role") == "user_selected_document_not_a_signal" else ""
    return InvestigationEnvelope(kind="tender", event_id=event_id, tender=tender,
                                 request_origin="user_request" if question else "signal",
                                 requested_question=question)
