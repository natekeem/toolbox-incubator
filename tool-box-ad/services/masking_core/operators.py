"""12-Mode Masking Operator Engine with Consistent Pseudonymization & Mandatory Safety Guards.

Supported operators:
1. `asterisk`         — `*` replacement (length-preserving or fixed `****`)
2. `custom_char`      — user-chosen character (e.g. `█`, `#`, `X`)
3. `category_label`   — `[MASKED:CATEGORY]` or Korean `[이름]`, `[전화번호]`
4. `custom_label`     — `[<CUSTOM_LABEL>]` (e.g. `[REDACTED]`, `[대외비]`)
5. `redact_delete`    — complete removal (`""`)
6. `partial_mask`     — safe partial masking for non-restricted entities (`홍*동`, `010-****-5678`)
7. `pseudonym`        — consistent 1:1 synthetic replacement within run scope (person, project, equipment, LOT, RRN/card with invalid checksums, never persisted to DB)
8. `synthetic_random` — fresh non-consistent synthetic value per occurrence (prevents frequency analysis)
9. `hmac_token`       — keyed HMAC-SHA256 deterministic token `[TOK:CAT:<hex>]`
10. `numeric_bucket`  — generalizes numbers/percentages/amounts/temperatures into ranges (`[80%~85% 구간]`)
11. `date_generalize` — generalizes dates into month / quarter / year / decade (`2027-Q3`, `1990-05`)
12. `column_drop`     — drops entire column in tabular/CSV/TSV/JSONL processing

Portions of non-revealing pseudonym draw and checksum-invalidating fake RRN/Card generation are adapted
from `ChoHyeonChan/maskingtape` (`anonymizers/pseudonym.py`, Apache License 2.0).
"""
from __future__ import annotations

import hashlib
import hmac
import math
import os
import random
import re
import secrets
import string
from typing import Dict, List, Optional, Sequence, Set, Tuple

from services.masking_core.recognizers.pii_recognizers import luhn_ok, rrn_checksum_ok
from services.masking_core.types import OperatorName, OperatorSettings

KOREAN_CATEGORY_LABELS: Dict[str, str] = {
    "person_name": "이름",
    "patient_name": "환자명",
    "account_holder": "예금주",
    "identity_number": "주민등록번호",
    "foreigner_reg_no": "외국인등록번호",
    "passport_number": "여권번호",
    "driver_license": "운전면허번호",
    "birth_date": "생년월일",
    "personal_id": "개인식별ID",
    "phone": "전화번호",
    "extension_number": "내선번호",
    "email": "이메일",
    "address": "주소",
    "postal_code": "우편번호",
    "bank_account": "계좌번호",
    "card_number": "카드번호",
    "financial_info": "금융정보",
    "patient_id": "환자번호",
    "diagnosis": "진단명",
    "disease_code": "질병코드",
    "medical_record": "진료기록",
    "prescription": "처방정보",
    "employee_id": "사번",
    "org_unit": "부서",
    "job_title": "직급",
    "business_reg_no": "사업자등록번호",
    "corp_reg_no": "법인등록번호",
    "contract_id": "계약번호",
    "customer_supplier": "거래처정보",
    "customer_data": "고객사정보",
    "credential": "인증정보",
    "private_key": "개인키",
    "connection_string": "연결문자열",
    "ip_address": "IP주소",
    "mac_address": "MAC주소",
    "infra_endpoint": "내부인프라경로",
    "project_id": "과제코드",
    "product_project": "제품과제정보",
    "equipment_id": "설비코드",
    "equipment_facility": "설비시설정보",
    "process_parameter": "공정파라미터",
    "process_recipe": "공정레시피",
    "yield_metric": "수율지표",
    "yield_defect": "수율불량정보",
    "defect_analysis": "불량분석",
    "product_roadmap": "미공개일정",
    "unpublished_schedule": "미공개일정",
    "quality_capa": "품질CAPA",
    "production_capacity": "생산캐파",
}

_FAKE_SURNAMES = "김이박최정강조윤장임한오서신권황안송유전"
_FAKE_GIVEN = (
    "서준", "하은", "도윤", "지우", "예준", "지호", "수아", "지민", "서연", "하준",
    "민준", "지아", "예린", "시우", "주원", "유진", "채원", "은우", "다은", "현우",
)
_FAKE_EN_FIRST = ("Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Avery", "Quinn")
_FAKE_EN_LAST = ("Carter", "Bennett", "Hayes", "Foster", "Brooks", "reed", "Parker", "cole")
_FAKE_CITIES = ("서울특별시", "부산광역시", "대전광역시", "인천광역시", "대구광역시")
_FAKE_GUS = ("서초구", "마포구", "유성구", "수영구", "노원구", "광진구")
_FAKE_DONGS = ("서초동", "합정동", "봉명동", "광안동", "상계동", "자양동")
_FAKE_PROJECTS = (
    "PROJECT-SYNTH-A1", "PROJECT-SYNTH-B2", "PROJECT-SYNTH-C3", "PROJECT-SYNTH-D4",
    "PROJECT-SYNTH-E5", "PROJECT-SYNTH-F6", "PROJECT-SYNTH-G7", "PROJECT-SYNTH-H8",
)

# Operators prohibited when `forbid_partial_or_reversible=True` on mandatory high-risk categories
RESTRICTED_OPERATORS_ON_STRICT_MANDATORY: Set[str] = {"partial_mask", "numeric_bucket", "date_generalize"}

_EPHEMERAL_RUNTIME_HMAC_KEY: bytes = secrets.token_bytes(32)


def _resolve_hmac_key(explicit_key: Optional[bytes]) -> bytes:
    if explicit_key:
        return explicit_key
    env_key = os.environ.get("MASKING_HMAC_SECRET", "").strip()
    if len(env_key) >= 16:
        return env_key.encode("utf-8")
    return _EPHEMERAL_RUNTIME_HMAC_KEY


def format_category_tag(category: str, label_style: str = "masked_tag") -> str:
    if label_style == "fixed_redacted":
        return "[REDACTED]"
    if label_style == "korean_bracket":
        ko = KOREAN_CATEGORY_LABELS.get(category)
        if ko:
            return f"[{ko}]"
    safe_cat = re.sub(r"[^A-Za-z0-9_.-]+", "_", category.strip()).upper() or "SENSITIVE"
    return f"[MASKED:{safe_cat}]"


def _apply_partial_mask(raw_slice: str, category: str) -> str:
    n = len(raw_slice)
    if n <= 2:
        return "*" * max(2, n)
    if category in ("person_name", "patient_name", "account_holder") and n <= 5 and not raw_slice.isascii():
        if n == 2:
            return raw_slice[0] + "*"
        return raw_slice[0] + ("*" * (n - 2)) + raw_slice[-1]
    if category == "phone":
        m = re.match(r"^([+()0-9]{2,5}[-.\s]+)(\d{3,4})([-.\s]+\d{4})$", raw_slice)
        if m:
            return m.group(1) + ("*" * len(m.group(2))) + m.group(3)
    if category == "email" and "@" in raw_slice:
        local, dom = raw_slice.split("@", 1)
        vis = local[:1] if len(local) <= 3 else local[:2]
        return f"{vis}***@{dom}"
    keep_head = min(2, max(1, n // 4))
    return raw_slice[:keep_head] + ("*" * max(3, n - keep_head))


def _apply_numeric_bucket(raw_slice: str, category: str) -> str:
    # Percentage bucket (e.g. `84.7%` -> `[80%~85% 구간]`)
    pct_m = re.search(r"(-?\d+(?:\.\d+)?)\s*%", raw_slice)
    if pct_m:
        val = float(pct_m.group(1))
        lo = int(math.floor(val / 5.0) * 5)
        return f"[{lo}%~{lo + 5}% 구간]"
    # Currency / price bucket (`$16,800` -> `[$15,000~$20,000 구간]`)
    cur_m = re.search(r"([$₩])\s*(\d[\d,]*(?:\.\d+)?)", raw_slice)
    if cur_m:
        sym = cur_m.group(1)
        val = float(cur_m.group(2).replace(",", ""))
        step = 5000 if val >= 10000 else (1000 if val >= 1000 else 100)
        lo = int(math.floor(val / step) * step)
        return f"[{sym}{lo:,}~{sym}{lo + step:,} 구간]"
    # Temperature / flow / generic numeric bucket (`940C` -> `[900~1000C 구간]`)
    num_m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*([A-Za-z/%]+)?", raw_slice)
    if num_m:
        val = float(num_m.group(1).replace(",", ""))
        unit = (num_m.group(2) or "").strip()
        step = 100 if val >= 200 else (10 if val >= 20 else 5)
        lo = int(math.floor(val / step) * step)
        u_str = f"{unit} " if unit else ""
        return f"[{lo}~{lo + step}{u_str}구간]"
    return format_category_tag(category)


def _apply_date_generalize(raw_slice: str, granularity: str, category: str) -> str:
    # Quarter pattern already present (`2027-Q4` -> `2027-H2` or `2027년`)
    qm = re.search(r"((?:19|20)\d{2})[-/\s]?Q([1-4])", raw_slice, flags=re.IGNORECASE)
    if qm:
        yr, q = int(qm.group(1)), int(qm.group(2))
        if granularity in ("year", "decade"):
            return f"{(yr // 10) * 10}년대" if granularity == "decade" else f"{yr}년"
        half = "H1" if q <= 2 else "H2"
        return f"{yr}-{half}"

    dm = re.search(r"((?:19|20)\d{2})[./\-년\s]+(\d{1,2})(?:[./\-월\s]+(\d{1,2})일?)?", raw_slice)
    if dm:
        yr, mo = int(dm.group(1)), max(1, min(12, int(dm.group(2))))
        if granularity == "decade":
            return f"{(yr // 10) * 10}년대"
        if granularity == "year":
            return f"{yr}"
        if granularity == "quarter":
            q = ((mo - 1) // 3) + 1
            return f"{yr}-Q{q}"
        return f"{yr}-{mo:02d}"

    ym6 = re.fullmatch(r"(\d{2})(\d{2})(\d{2})", raw_slice.strip())
    if ym6:
        yy, mo = int(ym6.group(1)), max(1, min(12, int(ym6.group(2))))
        yr = (2000 + yy) if yy <= 35 else (1900 + yy)
        if granularity == "decade":
            return f"{(yr // 10) * 10}년대"
        if granularity == "year":
            return f"{yr}"
        return f"{yr}-{mo:02d}"

    return format_category_tag(category)


class EphemeralPseudonymSession:
    """In-memory, single-run pseudonym mapper. Never persisted to disk or database."""

    def __init__(self, all_originals: Set[str], seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self._originals = {o for o in all_originals if o}
        self._used: Set[str] = set()
        self._mapping: Dict[Tuple[str, str], str] = {}
        self._counters: Dict[str, int] = {}

    def _next_seq(self, prefix: str) -> int:
        val = self._counters.get(prefix, 0) + 1
        self._counters[prefix] = val
        return val

    def _is_safe(self, candidate: str) -> bool:
        if not candidate or candidate in self._used or candidate in self._originals:
            return False
        for orig in self._originals:
            if len(orig) >= 2 and (orig in candidate or candidate in orig):
                return False
        return True

    def _generate_one(self, category: str, raw_slice: str) -> str:
        for _ in range(40):
            cand = self._draw_by_category(category, raw_slice)
            if self._is_safe(cand):
                self._used.add(cand)
                return cand
        seq = self._next_seq(category)
        fallback = f"[{KOREAN_CATEGORY_LABELS.get(category, category.upper())}_{seq:02d}]"
        self._used.add(fallback)
        return fallback

    def _draw_by_category(self, category: str, raw_slice: str) -> str:
        if category in ("person_name", "patient_name", "account_holder"):
            if raw_slice.isascii() and any(c.isalpha() for c in raw_slice):
                return f"{self._rng.choice(_FAKE_EN_FIRST)} {self._rng.choice(_FAKE_EN_LAST).capitalize()}"
            return self._rng.choice(_FAKE_SURNAMES) + self._rng.choice(_FAKE_GIVEN)
        if category == "phone":
            return f"010-{self._rng.randint(1000, 9999):04d}-{self._rng.randint(1000, 9999):04d}"
        if category == "email":
            handle = "".join(self._rng.choices(string.ascii_lowercase, k=7))
            return f"{handle}@example.invalid"
        if category in ("identity_number", "foreigner_reg_no"):
            # Guarantee checksum DOES NOT PASS real RRN validation
            while True:
                yy = self._rng.randint(50, 99)
                mm = self._rng.randint(1, 12)
                dd = self._rng.randint(1, 28)
                g = self._rng.choice((1, 2)) if category == "identity_number" else self._rng.choice((5, 6))
                tail = self._rng.randint(0, 999999)
                d13 = f"{yy:02d}{mm:02d}{dd:02d}{g}{tail:06d}"
                if not rrn_checksum_ok(d13):
                    return f"{d13[:6]}-{d13[6:]}"
        if category == "card_number":
            # Guarantee Luhn DOES NOT PASS real credit card validation
            while True:
                d16 = "".join(self._rng.choices(string.digits, k=16))
                if not luhn_ok(d16):
                    return f"{d16[:4]}-{d16[4:8]}-{d16[8:12]}-{d16[12:]}"
        if category == "bank_account":
            return f"999-{self._rng.randint(100, 999):03d}-{self._rng.randint(100000, 999999):06d}"
        if category == "address":
            return f"{self._rng.choice(_FAKE_CITIES)} {self._rng.choice(_FAKE_GUS)} {self._rng.choice(_FAKE_DONGS)} {self._rng.randint(100, 499)}-{self._rng.randint(1, 50)}"
        if category == "employee_id":
            seq = self._next_seq("emp")
            return f"EMP-SYNTH-{seq:04d}"
        if category == "ip_address":
            return f"198.51.100.{self._rng.randint(10, 250)}"
        if category in ("project_id", "product_project"):
            seq = self._next_seq("prj")
            return f"PRJ-SYNTH-{seq:02d}"
        if category in ("equipment_id", "equipment_facility"):
            if "LOT" in raw_slice.upper():
                seq = self._next_seq("lot")
                return f"LOT-SYNTH-{seq:03d}"
            if "WFR" in raw_slice.upper():
                seq = self._next_seq("wfr")
                return f"WFR-SYNTH-{seq:03d}"
            seq = self._next_seq("eqp")
            return f"EQP-SYNTH-{seq:02d}"
        if category in ("customer_supplier", "customer_data"):
            seq = self._next_seq("partner")
            return f"PARTNER-SYNTH-{seq:02d}"
        if category in ("process_parameter", "process_recipe"):
            seq = self._next_seq("rcp")
            return f"RCP-SYNTH-{seq:03d}"
        seq = self._next_seq(category)
        return f"[{KOREAN_CATEGORY_LABELS.get(category, category.upper())}_{seq:02d}]"

    def pseudonymize(self, category: str, raw_slice: str, *, consistent: bool = True) -> str:
        norm_key = (category, " ".join(raw_slice.split()))
        if consistent and norm_key in self._mapping:
            return self._mapping[norm_key]
        fake = self._generate_one(category, raw_slice)
        if consistent:
            self._mapping[norm_key] = fake
        return fake


def compute_operator_replacement(
    raw_slice: str,
    category: str,
    *,
    forbid_partial_or_reversible: bool,
    settings: OperatorSettings,
    pseudo_session: EphemeralPseudonymSession,
) -> Tuple[str, OperatorName]:
    """Compute replacement string for `raw_slice` and return `(replacement, effective_operator)`."""
    requested_op: OperatorName = settings.category_operators.get(category, settings.default_operator)
    effective_op: OperatorName = requested_op

    # Enforce mandatory policy restriction against partial exposure
    if forbid_partial_or_reversible and effective_op in RESTRICTED_OPERATORS_ON_STRICT_MANDATORY:
        effective_op = "asterisk" if settings.default_operator == "partial_mask" else "category_label"

    span_len = max(1, len(raw_slice))

    if effective_op == "asterisk":
        if settings.asterisk_preserve_length:
            return "*" * max(4, min(span_len, 24)), effective_op
        return "****", effective_op

    if effective_op == "custom_char":
        ch = (settings.custom_char or "█")[0]
        return ch * max(4, min(span_len, 16)), effective_op

    if effective_op == "category_label":
        return format_category_tag(category, settings.label_style), effective_op

    if effective_op == "custom_label":
        lbl = (settings.custom_label or "REDACTED").strip("[] ") or "REDACTED"
        return f"[{lbl}]", effective_op

    if effective_op == "redact_delete":
        return "", effective_op

    if effective_op == "partial_mask":
        return _apply_partial_mask(raw_slice, category), effective_op

    if effective_op == "pseudonym":
        return pseudo_session.pseudonymize(category, raw_slice, consistent=True), effective_op

    if effective_op == "synthetic_random":
        return pseudo_session.pseudonymize(category, raw_slice, consistent=False), effective_op

    if effective_op == "hmac_token":
        key = _resolve_hmac_key(settings.hmac_secret)
        digest = hmac.new(key, f"{category}:{raw_slice}".encode("utf-8"), hashlib.sha256).hexdigest()
        hex_len = max(8, min(int(settings.hmac_token_hex_len or 12), 32))
        safe_cat = re.sub(r"[^A-Za-z0-9]+", "_", category).upper()[:16]
        return f"[TOK:{safe_cat}:{digest[:hex_len]}]", effective_op

    if effective_op == "numeric_bucket":
        return _apply_numeric_bucket(raw_slice, category), effective_op

    if effective_op == "date_generalize":
        return _apply_date_generalize(raw_slice, settings.date_granularity, category), effective_op

    if effective_op == "column_drop":
        return "", effective_op

    return format_category_tag(category, settings.label_style), "category_label"
