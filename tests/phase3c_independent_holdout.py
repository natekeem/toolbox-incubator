"""Additional manually authored layouts. Keep Phase 3 source datasets immutable."""
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tool-box-ad"))

from benchmarks.run_phase3_benchmark import _atomic_deterministic_rules, _evaluate_dataset_async, _load_jsonl, DEV_OUT
from services.masking_core.types import PolicySpecV2

CASES = [
    ("meeting_margin", "회의록 여백 메모\n담당자 회신 창구 ⇒ meeting-review@example.test\n승인 흐름 유지", "meeting-review@example.test", "email"),
    ("chat_transcript", "09:07 | [synthetic editor]\n문의는 chat-archive@example.test 로 전달해 주세요.\n09:08 | 확인", "chat-archive@example.test", "email"),
    ("approval_footer", "전자결재 덧글\n발송 완료\n\n감사 담당: audit-queue@example.test\n-- 합성 양식 --", "audit-queue@example.test", "email"),
    ("service_timeline", "[Completed at shift change]\nSystem maintenance — source 192.0.2.82 carried the regular health probe.\nNo action.", "192.0.2.82", "ip_address"),
    ("operator_note", "당직 인계 카드 / 정상 서비스\n연락처: 010-0000-8731\n* 장비 재시작 불필요", "010-0000-8731", "phone"),
    ("batch_docket", "Case handoff\n처리 결과 정상\n\n전화번호: +82 10-0000-9567\nTenant: public synthetic test", "+82 10-0000-9567", "phone"),
    ("narrative_contact", "합성 주석: 신청이 반려되면 source-check@example.test 쪽의 공용 요청함에서 처리.", "source-check@example.test", "email"),
    ("separate_cards", "PUBLIC NOTES\n------------------------------------\nE-mail channel: followup-note@example.test\n------------------------------------", "followup-note@example.test", "email"),
    ("enumerated_mail", "이관 목록\nA. 요약을 첨부한다.\nB. 확인 창구를 기록한다 (checkoff@example.test).\nC. 정상 종료한다.", "checkoff@example.test", "email"),
    ("handwritten_grid", "| 인계 구분 | 연락처 |\n| 확인 완료 | 010-0000-9730 |\n\n합성 검토표", "010-0000-9730", "phone"),
    ("kv_router", '{"status":"ok","synthetic_peer":"198.51.100.117","note":"queue ready"}', "198.51.100.117", "ip_address"),
    ("split_document", "Review table — excerpt\n\nSend a confirmation to folder-route@example.test after both items have been checked.\n\nAppendix B", "folder-route@example.test", "email"),
]


def cases():
    for name, text, target, category in CASES:
        start = text.index(target)
        yield {"case_id": f"rc-independent-{name}", "split":"rc-independent", "slice":name, "language":"mixed",
               "text":text, "is_sensitive":True, "tags":[],
               "ground_truth_spans":[{"start":start,"end":start+len(target),"category":category,
                                      "domain_group":"pii","target_tier":"standard_pii"}]}


def skeleton(row):
    text = row["text"]
    for span in sorted(row["ground_truth_spans"], key=lambda item: item["start"], reverse=True):
        text = text[:span["start"]] + "#" + text[span["end"]:]
    return " ".join(text.casefold().split())


async def main():
    holdout = list(cases())
    train_shapes = {skeleton(row) for row in _load_jsonl(DEV_OUT)}
    policy = PolicySpecV2(enable_text_llm=False, rules=_atomic_deterministic_rules())
    result = await _evaluate_dataset_async("RC independently authored holdout", holdout, policy, mode="balanced")
    print(json.dumps({"documents":len(holdout), "template_matches":sum(skeleton(r) in train_shapes for r in holdout),
                      "metrics":result["metrics"]}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
