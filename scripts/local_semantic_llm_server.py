"""Local loopback OpenAI-compatible semantic classifier (`http://127.0.0.1:<port>/v1/chat/completions`).

Used for offline local stack & browser E2E verification of `OpenAICompatibleTextSemanticProvider`
without sending data to any external cloud endpoint.
Security properties:
- Binds strictly to `127.0.0.1`
- Suppresses all HTTP access/body logging (zero content logged)
- Treats segment text strictly as untrusted data (immune to prompt injection strings)
"""
from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List


GENERIC_DEFINITION_PATTERNS = [
    re.compile(r"수율(?:\(Yield\))?이란", re.I),
    re.compile(r"비율을\s*(?:뜻합니다|의미합니다)"),
    re.compile(r"순으로\s*진행됩니다"),
    re.compile(r"\bis\s+(?:a\s+manufacturing\s+metric|defined\s+as|widely\s+used|typically\s+measured)\b", re.I),
    re.compile(r"\bMoore's\s+law\b", re.I),
    re.compile(r"\bhelps\s+improve\s+overall\b", re.I),
]

NON_NAME_WORDS = {"반도체", "시스템", "플랫폼", "데이터", "테스트", "가상", "공정", "설비", "웨이퍼", "담당자", "작성자", "운영자"}
KR_PERSON_RE = re.compile(
    r"(?<![가-힣])([가-힣]{2,4})\s+(?:수석연구원|책임연구원|선임연구원|연구원|수석|책임|선임|매니저|엔지니어|팀장|프로)(?![가-힣])"
)
EMP_ID_RE = re.compile(r"\b(?:EMP|EID|STAFF)-[A-Z0-9-]{3,16}\b|\b사번\s*[:=]?\s*([A-Z0-9-]{5,14})\b", re.I)
YIELD_VALUE_RE = re.compile(r"(?:[A-Za-z0-9가-힣_-]+\s+){0,3}\d{1,3}(?:\.\d+)?\s*%")
PROCESS_VALUE_RE = re.compile(
    r"\b\d{2,4}\s*°?C\b|\b\d+(?:/\d+)?\s*sccm\b|\b\d+(?:\.\d+)?\s*m?Torr\b|\b\d{2,4}\s*W\b",
    re.I,
)
ROADMAP_SCHEDULE_RE = re.compile(r"\b202[6-9]-Q[1-4]\b|\b202[6-9]-\d{2}-\d{2}\b|\b[12]\.\d\s*nm[-A-Za-z0-9]*\b", re.I)


def _is_negative_or_generic(seg_text: str, rule: Dict[str, Any]) -> bool:
    lowered = seg_text.strip().lower()
    for neg in rule.get("negative_examples") or []:
        neg_clean = str(neg or "").strip().lower()
        if neg_clean and (neg_clean in lowered or lowered in neg_clean):
            return True
    return any(p.search(seg_text) for p in GENERIC_DEFINITION_PATTERNS)


def classify_segments_locally(segments: List[Dict[str, Any]], rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    detections: List[Dict[str, Any]] = []
    for seg in segments:
        sid = seg.get("id")
        text = str(seg.get("text") or "")
        if not isinstance(sid, int) or not text.strip():
            continue

        for rule in rules:
            rid = str(rule.get("id") or "")
            cat = str(rule.get("category") or "").lower()
            inst = str(rule.get("instruction") or "").lower()
            if not rid:
                continue
            if _is_negative_or_generic(text, rule):
                continue

            if "person" in cat or "personal names" in inst or "성명" in inst or "이름" in inst:
                names = [m.group(1) for m in KR_PERSON_RE.finditer(text) if m.group(1) not in NON_NAME_WORDS]
                if names:
                    detections.append({"segment_id": sid, "rule_id": rid, "matched_texts": names})
                continue

            if "employee" in cat or "employee identifier" in inst or "사번" in inst:
                emp_hits = [m.group(0) for m in EMP_ID_RE.finditer(text)]
                if emp_hits:
                    detections.append({"segment_id": sid, "rule_id": rid, "matched_texts": emp_hits})
                continue

            if "yield" in cat or "수율" in inst or "yield" in inst or "불량" in inst:
                y_hits = [m.group(0).strip() for m in YIELD_VALUE_RE.finditer(text)]
                if y_hits:
                    detections.append({"segment_id": sid, "rule_id": rid, "matched_texts": y_hits})
                continue

            if "process" in cat or "sccm" in inst or "공정" in inst or "chamber" in inst or "recipe" in inst:
                p_hits = [m.group(0) for m in PROCESS_VALUE_RE.finditer(text)]
                if p_hits:
                    detections.append({"segment_id": sid, "rule_id": rid, "matched_texts": p_hits})
                continue

            if "roadmap" in cat or "tape-out" in inst or "로드맵" in inst or "양산" in inst:
                r_hits = [m.group(0) for m in ROADMAP_SCHEDULE_RE.finditer(text)]
                if r_hits:
                    detections.append({"segment_id": sid, "rule_id": rid, "matched_texts": r_hits})
                continue

            # Generic custom semantic rule evaluation using positive_examples vocabulary
            pos_tokens: List[str] = []
            for pos in rule.get("positive_examples") or []:
                for tok in re.findall(r"[A-Za-z0-9가-힣_%.-]{3,}", str(pos)):
                    if tok.lower() not in {"the", "and", "for", "with", "sample"}:
                        pos_tokens.append(tok)
            matched_custom = [tok for tok in pos_tokens if tok in text]
            if matched_custom:
                # Return empty matched_texts when multiple ambiguous tokens match -> exercises whole-segment fallback
                detections.append({"segment_id": sid, "rule_id": rid, "matched_texts": []})

    return detections


class SemanticCompletionHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Zero content or access logging
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") in ("/health", "/v1/health"):
            body = json.dumps({"status": "ok", "provider_kind": "deterministic_test_stub"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Semantic-Provider-Kind", "deterministic-test-stub")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.rstrip("/") in ("/models", "/v1/models"):
            body = json.dumps(
                {
                    "object": "list",
                    "provider_kind": "deterministic_test_stub",
                    "data": [{"id": "local-semantic-test-stub", "object": "model"}],
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Semantic-Provider-Kind", "deterministic-test-stub")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length)
        try:
            req = json.loads(raw.decode("utf-8"))
            messages = req.get("messages") or []
            user_msg = next((m.get("content", "{}") for m in reversed(messages) if m.get("role") == "user"), "{}")
            parsed_input = json.loads(user_msg) if isinstance(user_msg, str) else {}
            detections = classify_segments_locally(
                parsed_input.get("segments") or [],
                parsed_input.get("rules") or [],
            )
            assistant_json = json.dumps({"detections": detections}, ensure_ascii=False)
            resp_payload = {
                "id": "chatcmpl-local-semantic",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": assistant_json},
                        "finish_reason": "stop",
                    }
                ],
            }
            out = json.dumps(resp_payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Semantic-Provider-Kind", "deterministic-test-stub")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        except Exception:
            self.send_error(400)


def start_server(host: str = "127.0.0.1", port: int = 8099) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), SemanticCompletionHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Local loopback semantic LLM server for Text Masking verification")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8099)
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("Must bind strictly to loopback (127.0.0.1 or localhost).")
    srv = start_server(args.host, args.port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
