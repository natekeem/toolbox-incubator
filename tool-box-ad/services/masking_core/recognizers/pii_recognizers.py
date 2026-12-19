"""Comprehensive Built-in Default PII, Financial, Medical, Corporate & Infrastructure Recognizers.

Covers all 6 domains required in Phase 3:
1. Personal Identity: Korean Name, English Name, RRN, FRN, Passport, Driver License, Birthdate, Personal ID
2. Contact & Address: Mobile Phone, Landline, International Phone, Email (incl. [at]), Road/Jibun/Detail Address, Postal Code
3. Financial: Bank Account, Account Holder, Card Number (Luhn + label fallback), Financial Tx / Labels
4. Medical: Patient Name, Patient ID, Diagnosis, Disease/ICD/KCD Code, Medical Record, Prescription
5. Employee & Corporate: Employee ID, Organization, Job Title, Contact Person, Extension, Business Reg No (NTS checksum + label), Corp Reg No (checksum + label), Contract ID, Customer/Partner
6. Auth & Infrastructure: API Key, JWT, Access/Refresh Token, Password, Secret, Session ID, Private Key, IPv4/IPv6 (with software version & OID disambiguation), MAC, Internal URL, Hostname, Server Path, Connection String

Portions of Korean RRN, BRN, Card, Account, Address, Phone, Passport, Driver License, and Name recognition
algorithms are adapted and extended from `ChoHyeonChan/maskingtape` (Apache License 2.0).
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

import regex

from services.masking_core.normalizer import NormalizedTextView
from services.masking_core.timeouts import current_timeout
from services.masking_core.types import ConfidenceType, RawCandidateHit, SeverityLevel

REGEX_TIMEOUT = 0.05  # floor; see timeouts.py

# Catalog metadata for Policy Manager & Left Sidebar UI (Mandatory vs Optional Default PII)
DEFAULT_PII_CATALOG: List[Dict[str, Any]] = [
    # 1. Personal Identity
    {"id": "pii.identity.rrn", "group": "identity", "title": "주민등록번호", "category": "identity_number", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.identity.frn", "group": "identity", "title": "외국인등록번호", "category": "foreigner_reg_no", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.identity.passport", "group": "identity", "title": "여권번호", "category": "passport_number", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.identity.driver_license", "group": "identity", "title": "운전면허번호", "category": "driver_license", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.person_name.kr", "group": "identity", "title": "한국어 이름", "category": "person_name", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.person_name.en", "group": "identity", "title": "영문 이름", "category": "person_name", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.personal.birth_date", "group": "identity", "title": "생년월일", "category": "birth_date", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.personal.user_id", "group": "identity", "title": "개인 식별 ID", "category": "personal_id", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    # 2. Contact & Address
    {"id": "pii.contact.phone_mobile", "group": "contact_address", "title": "휴대전화번호", "category": "phone", "mandatory": True, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.contact.phone_landline", "group": "contact_address", "title": "유선전화·안심번호", "category": "phone", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.contact.phone_intl", "group": "contact_address", "title": "국제 전화번호", "category": "phone", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.contact.email", "group": "contact_address", "title": "이메일 주소", "category": "email", "mandatory": True, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.address.kr", "group": "contact_address", "title": "도로명·지번·상세 주소", "category": "address", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.address.postal_code", "group": "contact_address", "title": "우편번호", "category": "postal_code", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    # 3. Financial
    {"id": "pii.finance.bank_account", "group": "financial", "title": "계좌번호", "category": "bank_account", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.finance.account_holder", "group": "financial", "title": "예금주", "category": "account_holder", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.finance.card_number", "group": "financial", "title": "카드번호", "category": "card_number", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.finance.tx_and_label", "group": "financial", "title": "금융거래 식별자 및 금액 라벨", "category": "financial_info", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    # 4. Medical
    {"id": "pii.medical.patient_name", "group": "medical", "title": "환자명", "category": "patient_name", "mandatory": True, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.medical.patient_id", "group": "medical", "title": "환자번호·차트번호", "category": "patient_id", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.medical.diagnosis", "group": "medical", "title": "진단명·상병명", "category": "diagnosis", "mandatory": True, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.medical.icd_code", "group": "medical", "title": "질병코드(KCD/ICD)", "category": "disease_code", "mandatory": True, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.medical.clinical_note", "group": "medical", "title": "진료기록·소견", "category": "medical_record", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.medical.prescription", "group": "medical", "title": "처방정보·투약", "category": "prescription", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    # 5. Employee & Corporate
    {"id": "pii.corp.employee_id", "group": "corporate", "title": "사번(Employee ID)", "category": "employee_id", "mandatory": True, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.org_unit", "group": "corporate", "title": "조직·부서", "category": "org_unit", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.job_title", "group": "corporate", "title": "직급·직책", "category": "job_title", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.extension", "group": "corporate", "title": "내선번호", "category": "extension_number", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.business_reg_no", "group": "corporate", "title": "사업자등록번호", "category": "business_reg_no", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.corp_reg_no", "group": "corporate", "title": "법인등록번호", "category": "corp_reg_no", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.contract_id", "group": "corporate", "title": "계약·발주번호", "category": "contract_id", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.corp.partner", "group": "corporate", "title": "고객사·거래처 라벨", "category": "customer_supplier", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    # 6. Auth & Infrastructure
    {"id": "pii.infra.api_key", "group": "auth_infra", "title": "API Key", "category": "credential", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.infra.jwt", "group": "auth_infra", "title": "JWT 토큰", "category": "credential", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.infra.tokens_secrets", "group": "auth_infra", "title": "Access/Refresh Token·Password·Secret·세션ID", "category": "credential", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.infra.private_key", "group": "auth_infra", "title": "Private Key 블록", "category": "private_key", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
    {"id": "pii.infra.ip_address", "group": "auth_infra", "title": "IP 주소 (IPv4/IPv6)", "category": "ip_address", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.infra.mac_address", "group": "auth_infra", "title": "MAC 주소", "category": "mac_address", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.infra.internal_url_host", "group": "auth_infra", "title": "내부 URL·호스트명·서버 경로", "category": "infra_endpoint", "mandatory": False, "forbid_partial_or_reversible": False, "default_enabled": True},
    {"id": "pii.infra.connection_string", "group": "auth_infra", "title": "DB/인프라 연결 문자열", "category": "connection_string", "mandatory": True, "forbid_partial_or_reversible": True, "default_enabled": True},
]

MANDATORY_PII_RULE_IDS: Set[str] = {item["id"] for item in DEFAULT_PII_CATALOG if item["mandatory"]}


# =====================================================================
# Checksum & Validation Helpers
# =====================================================================

_RRN_WEIGHTS = (2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5)
_BRN_WEIGHTS = (1, 3, 7, 1, 3, 7, 1, 3, 5)
_CORP_WEIGHTS = (1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2)


def valid_yymmdd(front6: str) -> bool:
    if len(front6) != 6 or not front6.isdigit():
        return False
    yy, mm, dd = int(front6[:2]), int(front6[2:4]), int(front6[4:6])
    for century in (1900, 2000):
        try:
            date(century + yy, mm, dd)
            return True
        except ValueError:
            continue
    return False


def rrn_checksum_ok(digits13: str) -> bool:
    if len(digits13) != 13 or not digits13.isdigit():
        return False
    total = sum(int(d) * w for d, w in zip(digits13[:12], _RRN_WEIGHTS))
    return (11 - (total % 11)) % 10 == int(digits13[12])


def frn_checksum_ok(digits13: str) -> bool:
    """Korean Foreigner Registration Number (gender digit 5..8) checksum (`(13 - sum%11) % 10`)."""
    if len(digits13) != 13 or not digits13.isdigit():
        return False
    total = sum(int(d) * w for d, w in zip(digits13[:12], _RRN_WEIGHTS))
    return (13 - (total % 11)) % 10 == int(digits13[12])


def brn_checksum_ok(digits10: str) -> bool:
    if len(digits10) != 10 or not digits10.isdigit():
        return False
    total = sum(int(digits10[i]) * _BRN_WEIGHTS[i] for i in range(9))
    total += (int(digits10[8]) * 5) // 10
    return (10 - (total % 10)) % 10 == int(digits10[9])


def corp_reg_checksum_ok(digits13: str) -> bool:
    if len(digits13) != 13 or not digits13.isdigit():
        return False
    total = sum(int(digits13[i]) * _CORP_WEIGHTS[i] for i in range(12))
    return (10 - (total % 10)) % 10 == int(digits13[12])


def luhn_ok(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def _search_every_start(pattern: regex.Pattern, text: str) -> Iterator[regex.Match]:
    pos = 0
    n = len(text)
    while pos < n:
        m = pattern.search(text, pos, timeout=current_timeout())
        if m is None:
            break
        yield m
        pos = m.start() + 1


# =====================================================================
# Precompiled Recognizer Patterns
# =====================================================================

# 1. RRN & FRN (supports YYMMDD-GXXXXXX, YYYYMMDD-GXXXXXX, YYYY.MM.DD-GXXXXXX, partial back 1******)
_RRN_FRN_RE = regex.compile(
    r"(?<!\d)(?:(?P<y4>19|20)?(?P<front>\d{6})|(?P<fdate>(?:19|20)\d{2}[./\-]\d{1,2}[./\-]\d{1,2}))"
    r"(?:[ \t]*[-./_~|·][ \t]*|[ \t]{1,2})"
    r"(?P<back>[1-8]\d{6}|[1-8]\d{0,5}[*Xx●○■#]{1,6})(?![\dA-Za-z])"
)
_RRN_LABEL_RE = regex.compile(r"주민\s*(?:등록\s*)?번호|외국인\s*(?:등록\s*)?번호|RRN|FRN|SSN", regex.IGNORECASE)

# 2. Passport & Driver License
_PASSPORT_RE = regex.compile(
    r"(?<![A-Za-z0-9])[MSROD](?:\d{8}|\d{3}[A-Z]\d{4})(?![A-Za-z0-9])",
    regex.IGNORECASE,
)
_PASSPORT_LABELED_RE = regex.compile(
    r"(?:여권\s*번호|여권|Passport(?:\s*No\.?)?)[ \t]{0,3}[:=]?[ \t]{0,3}(?P<val>[A-Z]{1,2}[ -]?\d{3}[A-Z0-9]\d{4}|[A-Z]{1,2}[ -]?\d{7,8})(?![A-Za-z0-9])",
    regex.IGNORECASE,
)
_DL_NUMERIC_RE = regex.compile(r"(?<![\d-])(?:1[1-9]|2[0-6]|28)[- ]?\d{2}[- ]?\d{6}[- ]?\d{2}(?![\d-])")
_DL_NAMED_RE = regex.compile(
    r"(?<![가-힣])(?:서울|부산|경기|강원|충북|충남|전북|전남|경북|경남|제주|대구|인천|대전|울산)(?![가-힣])[ ]{0,2}\d{2}-\d{6}-\d{2}(?!\d)"
)

# 3. Birthdate & Personal User ID (context-gated to prevent masking generic document timestamps)
_BIRTHDATE_LABELED_RE = regex.compile(
    r"(?:생년월일|출생일|출생연월일|생일|DOB|Date\s+of\s+Birth|Birth\s*Date)"
    r"[ \t]{0,3}[:=|]?[ \t]{0,3}"
    r"(?P<val>(?:19|20)\d{2}[./\-년]\s?\d{1,2}[./\-월]\s?\d{1,2}일?|\d{6}(?!\d|[- ]\d))",
    regex.IGNORECASE,
)
_PERSONAL_ID_RE = regex.compile(
    r"(?<![A-Za-z0-9가-힣])(?:회원\s*ID|계정\s*ID|로그인\s*ID|사용자\s*ID|개인\s*식별\s*ID|학번|User\s*ID|Login\s*ID|Member\s*ID)"
    r"[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[A-Za-z0-9_.-]{4,32})(?![A-Za-z0-9_.-])",
    regex.IGNORECASE,
)

# 4. Korean Name & English Name
_KR_SURNAMES = (
    "남궁", "선우", "제갈", "황보", "독고", "서문", "사공",
    "김", "이", "박", "최", "정", "강", "조", "윤", "장", "임",
    "한", "오", "서", "신", "권", "황", "안", "송", "전", "홍",
    "유", "고", "문", "양", "손", "배", "백", "허", "남", "심",
    "노", "하", "곽", "성", "차", "주", "우", "구", "민", "나",
    "진", "지", "엄", "채", "원", "천", "방", "공", "현", "함", "류", "변", "탁",
)
_KR_TITLES = (
    "수석연구원", "책임연구원", "선임연구원", "주임연구원", "연구원", "엔지니어",
    "부사장", "본부장", "센터장", "지점장", "지사장", "사업부장", "그룹장", "파트장",
    "팀장", "실장", "부장", "차장", "과장", "대리", "주임", "사원", "책임", "선임", "수석", "프로",
    "대표이사", "대표", "이사", "상무", "전무", "회장", "사장", "원장", "교수", "박사", "매니저",
    "간호사", "의사", "약사", "변호사", "회계사", "세무사", "상담원", "상담사", "주무관",
)
_KR_PREFIX_LABELS = (
    "작성자", "담당자", "신청자", "신청인", "수신인", "수령인", "발신인", "참석자", "검토자", "승인자", "기안자",
    "성명", "이름", "성함", "실명", "고객명", "고객", "회원명", "대표자", "서명자", "보호자", "대상자",
    "받는 사람", "받는 분", "보내는 사람", "담당",
)
_KR_NON_NAMES = frozenset({
    "전화번호", "이메일", "주민번호", "주민등록", "주소", "생년월일", "성명", "이름", "성함",
    "구매", "정기", "홍보", "안전", "노무", "차량", "허가", "성과", "안내", "이용", "이유",
    "서류", "서명", "정보", "문의", "문서", "문제", "양식", "조사", "조건", "조정", "지원",
    "진행", "신규", "신청", "채용", "공지", "공사", "구성", "구역", "방문", "배송", "유지",
    "임대", "임시", "원본", "원가", "현장", "현황", "오류", "백업", "정산", "정책", "장비",
    "전달", "전체", "전자", "전화", "전송", "주문", "주간", "민원", "고객", "최근", "최고",
    "최종", "최대", "최소", "이전", "이후", "이상", "이하", "이번", "오전", "오후", "한국",
    "서울", "수원", "성남", "정밀", "문맥", "공식", "완료", "요청", "대기", "보류", "반려",
    "우리", "신입", "전담", "전문", "공동", "지도", "정규", "주요", "현재", "오늘", "지금",
    "공정", "수율", "설비", "라인", "웨이퍼", "품질", "생산", "반도체",
})
_SURNAME_ALT = "|".join(sorted(_KR_SURNAMES, key=len, reverse=True))
_TITLE_ALT = "|".join(sorted(_KR_TITLES, key=len, reverse=True))
_PREFIX_ALT = "|".join(sorted(_KR_PREFIX_LABELS, key=len, reverse=True))

# Case A: Prefix label + Korean name (supports comma-separated lists like `참석자: 홍길동 수석연구원, 박지훈 책임연구원`)
_KR_LABELED_NAME_RE = regex.compile(
    r"(?<![가-힣])(?P<lbl>" + _PREFIX_ALT + r")(?:은|는|이|가)?[ \t]{0,3}(?:[:=|][ \t]{0,3}|[ \t]{1,3})"
    r"(?P<name>(?:" + _SURNAME_ALT + r")[가-힣]{1,2})(?=(?:님|씨)?(?:[ \t]+(?:" + _TITLE_ALT + r"))?(?:[이가은는을를의에로과와도만,\s()/\r\n]|$))"
)
# Case B: Korean name + Suffix honorific/title (e.g., `홍길동 수석연구원`, `김민수 책임(010-...)`, `이영희 엔지니어(EMP-...)`, `김서준님`)
_KR_TITLED_NAME_RE = regex.compile(
    r"(?<![가-힣])(?P<name>(?:" + _SURNAME_ALT + r")[가-힣]{1,2})"
    r"(?:[ \t]{0,2}(?P<hon>님|씨|귀하)|[ \t]{1,2}(?P<title>" + _TITLE_ALT + r")|[ \t]{0,1}\([ \t]*(?P<ptitle>" + _TITLE_ALT + r"|인|서명|\d{2}세)[ \t]*[,)\/])"
    r"(?![가-힣]{2})"
)
_KR_LIST_NEXT_RE = regex.compile(
    r"\G(?:[ \t]+(?:" + _TITLE_ALT + r"))?(?:님|씨)?[ \t]*[,·/][ \t]*(?P<name>(?:" + _SURNAME_ALT + r")[가-힣]{1,2})"
    r"(?=(?:님|씨)?(?:[ \t]+(?:" + _TITLE_ALT + r"))?(?:[이가은는을를의에로과와도만,\s()/\r\n]|$))"
)

_EN_NAME_LABELED_RE = regex.compile(
    r"(?:(?<![A-Za-z])(?:Full\s*Name|Contact\s*Name|Applicant|Assignee|Prepared\s*by|Author|Attn|Reviewer)"
    r"[ \t]{0,2}[:=][ \t]{0,3}|(?<![A-Za-z])(?:Mr|Ms|Mrs|Dr)\.[ \t]{1,2})"
    r"(?P<name>[A-Z][a-z]{1,18}(?:[ \t]+[A-Z][a-z]{1,18}){1,2})(?![A-Za-z])"
)

# 5. Phones (Mobile, Landline, International) & Email (incl. [at] obfuscation)
_PHONE_SEP = r"[-.\s]{0,3}"
_MOBILE_RE = regex.compile(
    r"(?<!\d)(?:\(\+82\)[-.\s]?1[016789]|\+82[-.\s]?(?:\(0\)\s?|0)?1[016789]|\(01[016789]\)|01[016789]\))"
    + _PHONE_SEP + r"\d{3,4}" + _PHONE_SEP + r"\d{4}(?!\d)"
    + r"|(?<!\d)01[016789]" + _PHONE_SEP + r"\d{3,4}" + _PHONE_SEP + r"\d{4}(?!\d)"
)
_LANDLINE_RE = regex.compile(
    r"(?<!\d)(?:\(0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|50\d?)\)|0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|50\d?)\)?)"
    r"[-.\s]{1,3}\d{3,4}[-.\s]{1,3}\d{4}(?!\d)"
)
_INTL_PHONE_RE = regex.compile(
    r"(?<![\d+])\+(?!82\b)(?:1|44|49|33|81|86|65|852|886|91|61)[-.\s]?\(?\d{1,4}\)?[-.\s]\d{2,4}[-.\s]\d{3,4}(?!\d)"
)

_EMAIL_STANDARD_RE = regex.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}(?![A-Za-z0-9_-])"
)
_EMAIL_OBFUSCATED_RE = regex.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+[ \t]{0,2}(?:\[at\]|\(at\))[ \t]{0,2}"
    r"[A-Za-z0-9.-]+(?:[ \t]{0,2}(?:\.|\[dot\]|\(dot\))[ \t]{0,2}[A-Za-z]{2,24})+"
    r"(?![A-Za-z0-9_-])",
    regex.IGNORECASE,
)

# 6. Korean Road / Jibun / Detail Address & Postal Code
_PROVINCES = (
    "전남광주통합특별시", "세종특별자치시", "강원특별자치도", "전북특별자치도", "제주특별자치도",
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시",
    "경기도", "강원도", "충청북도", "충청남도", "전라북도", "전라남도", "경상북도", "경상남도", "제주도",
)
_PROVINCE_ABBR = ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주", "수원", "성남", "고양", "용인", "청주", "천안", "전주", "창원")
_BUILDING_SUFFIX = r"(?:아파트|빌라|오피스텔|맨션|타워|빌딩|센터|스퀘어|프라자|플라자|파크|캐슬|하이츠|팰리스|레지던스|상가|주택)"
_ADDR_TAIL = (
    r"(?:[ \t]+[가-힣]{1,10}[시군구])?"
    r"[ \t]+(?:[가-힣]{1,10}(?:\d{1,2}(?:동|리|가)|동|읍|면|리)(?:[ \t]+[가-힣][가-힣0-9]{0,9}(?:로|길)(?:[ \t]?\d{1,4}번?길)?)?|[가-힣][가-힣0-9]{0,9}(?:로|길)(?:[ \t]?\d{1,4}번?길)?)"
    r"(?:[ \t]+(?:산[ \t]?)?\d{1,4}(?:-\d{1,4})?(?:번지)?(?![\d-]))?"
    r"(?:[,\s]{1,3}[0-9A-Za-z가-힣]{1,20}" + _BUILDING_SUFFIX + r")?"
    r"(?:[,\s]{1,3}(?:\d{1,4}동|[A-Za-z]동))?"
    r"(?:[,\s]{1,3}(?:지하\s?\d{1,2}층|\d{1,3}층|\d{1,2}F))?"
    r"(?:[,\s]{0,3}[A-Za-z]?\d{1,5}호)?"
    r"(?:[ \t]{0,2}\([가-힣]{1,10}\d{0,2}(?:동|가|리)(?:,\s*[0-9A-Za-z가-힣]{1,20})?\))?"
)
_KR_ADDR_FULL_RE = regex.compile(
    r"(?<![가-힣])(?:" + "|".join(_PROVINCES) + r")[ \t]*[가-힣]{1,10}[시군구]" + _ADDR_TAIL
    + r"|(?<![가-힣])세종특별자치시" + _ADDR_TAIL
    + r"|(?<![가-힣])(?:" + "|".join(_PROVINCE_ABBR) + r")(?!특별|광역)[ \t]+[가-힣]{1,10}[시군구]" + _ADDR_TAIL
    + r"|(?<![가-힣])[가-힣]{2,8}[시군][ \t]+(?:[가-힣]{1,10}구[ \t]+)?(?:[가-힣]{1,10}(?:\d{1,2}동|동|읍|면|리)|[가-힣][가-힣0-9]{1,9}(?:로|길))[ \t]+\d{1,4}(?:-\d{1,4})?(?![\d-])"
    r"(?:[,\s]{1,3}[0-9A-Za-z가-힣]{1,20}" + _BUILDING_SUFFIX + r")?(?:[,\s]{1,3}\d{1,4}동)?(?:[,\s]{1,3}\d{1,5}호)?"
)
_POSTAL_LABELED_RE = regex.compile(
    r"(?:우편번호|우편|ZIP(?:\s*Code)?|Postal\s*Code)[ \t]{0,3}[:=]?[ \t]{0,3}\(?(?P<val>\d{5}|\d{3}-\d{3})\)?(?!\d)",
    regex.IGNORECASE,
)

# 7. Financial: Bank Account, Account Holder, Credit Card, Financial Tx/Amount Labels
_BANK_CUES_NEARBY = ("계좌", "입금", "출금", "이체", "송금", "예금주", "통장", "은행", "뱅크", "신한", "농협", "축협", "수협", "신협", "새마을금고", "카뱅", "케뱅", "SC제일")
_BANK_ADJACENT_RE = regex.compile(
    r"(?:(?<![가-힣])(?:우리|하나|국민|기업|산업|씨티|우체국|토스|카카오|부산|경남|광주|전북|제주|대구)|(?<![A-Za-z0-9])(?:KB|NH|IBK|KDB))[ \t:()/\-]{0,4}\Z"
)
_ACCOUNT_CANDIDATE_RE = regex.compile(
    r"(?<!\d)(?<![A-Za-z0-9]-)(?:\d{2,7}(?:[- ]\d{2,7}){1,2}[- ]\d{1,7}|\d{10,14})(?!\d)(?!-[A-Za-z0-9])"
)
_ACCOUNT_HOLDER_RE = regex.compile(
    r"(?<![가-힣])(?:예금주|입금자명|입금자|송금인|수취인|계좌명의자|Account\s*Holder)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[가-힣]{2,5}|[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){1,2})"
)
_CARD_SHAPES = (
    regex.compile(r"(?<!\d)\d{4}([ .-]{1,3})\d{4}\1\d{4}\1\d{1,4}(?!\d)"),
    regex.compile(r"(?<!\d)\d{4}([ .-]{1,3})\d{6}\1\d{5}(?!\d)"),
    regex.compile(r"(?<!\d)\d{13,19}(?!\d)"),
)
_CARD_LABEL_BEFORE_RE = regex.compile(
    r"(?:신용카드|체크카드|법인카드|카드\s*번호|Card\s*No\.?|Card\s*Number)[ \t]{0,3}[:=]?[ \t]{0,3}(?:\r?\n[ \t]{0,4})?[(]?\Z",
    regex.IGNORECASE,
)
_FINANCE_TX_LABEL_RE = regex.compile(
    r"(?<![A-Za-z가-힣])(?:승인번호|거래고유번호|전자세금계산서\s*승인번호|증권계좌|IBAN|SWIFT(?:\s*Code)?|급여액|연봉|결제금액)"
    r"[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[A-Za-z0-9₩$,.-]{4,36})"
)

# 8. Medical: Patient Name, Patient ID, Diagnosis, Disease Code (KCD/ICD-10), Clinical Note, Prescription
_PATIENT_NAME_RE = regex.compile(
    r"(?<![가-힣])(?:환자명|환자성명|수진자명|피보험자명|Patient\s*Name)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[가-힣]{2,5}|[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){1,2})",
    regex.IGNORECASE,
)
_PATIENT_ID_RE = regex.compile(
    r"(?:(?<![가-힣])(?:환자번호|병록번호|차트번호|등록번호|수진자번호|MRN|Patient\s*ID|Chart\s*No\.?)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[A-Z0-9-]{4,18})|\b(?:PT|MRN|PAT)-\d{4,10}\b)",
    regex.IGNORECASE,
)
_DIAGNOSIS_RE = regex.compile(
    r"(?<![가-힣])(?:진단명|주진단|부진단|상병명|병명|임상적\s*추정|Diagnosis|Primary\s*Dx)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[^\r\n;|]{2,80})",
    regex.IGNORECASE,
)
_ICD_CODE_RE = regex.compile(
    r"(?:(?<![가-힣])(?:질병코드|상병코드|질병분류기호|진단코드|KCD|ICD-?10)[ \t]{0,3}[:=|(][ \t]{0,3}(?P<val>[A-TV-Z]\d{2}(?:\.\d{1,2})?)|(?<=\()[A-TV-Z]\d{2}\.\d{1,2}(?=\)))",
    regex.IGNORECASE,
)
_MEDICAL_RECORD_RE = regex.compile(
    r"(?<![가-힣])(?:진료기록|진료소견|판독소견|현병력|주소증|임상소견|Clinical\s*Note)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[^\r\n]{4,160})",
    regex.IGNORECASE,
)
_PRESCRIPTION_RE = regex.compile(
    r"(?<![가-힣])(?:처방전번호|처방번호|처방내역|처방약|투약내역|용법용량|Prescription|Rx)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[^\r\n]{3,140})",
    regex.IGNORECASE,
)

# 9. Employee & Corporate
_EMPLOYEE_ID_CODE_RE = regex.compile(
    r"\b(?:EMP|EID|STF|SABUN)-[A-Z0-9]{2,8}(?:-[A-Z0-9]{2,8})?\b"
)
_EMPLOYEE_ID_LABELED_RE = regex.compile(
    r"(?<![가-힣A-Za-z])(?:사번|사원번호|직번|행번|Employee\s*ID|Emp\s*No\.?|Staff\s*ID)[ \t]{0,3}[:=|]?[ \t]{0,3}(?P<val>[A-Z0-9-]{4,18})(?![A-Za-z0-9-])",
    regex.IGNORECASE,
)
_ORG_UNIT_RE = regex.compile(
    r"(?<![가-힣])(?:소속부서|부서명|조직명|소속팀)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[가-힣A-Za-z0-9 /&-]{2,30}(?:본부|사업부|센터|연구소|실|팀|부|과))"
)
_JOB_TITLE_RE = regex.compile(
    r"(?<![가-힣])(?:직급|직위|직책)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[가-힣A-Za-z0-9 ]{2,20})"
)
_EXTENSION_RE = regex.compile(
    r"(?<![가-힣A-Za-z])(?:내선번호|내선|구내번호|Ext\.?)[ \t]{0,3}[:=.]?[ \t]{0,3}(?P<val>\d{3,5})(?!\d)",
    regex.IGNORECASE,
)
_BRN_RE = regex.compile(r"(?<!\d)(\d{3})-(\d{2})-(\d{5})(?!\d)")
_BRN_LABEL_BEFORE_RE = regex.compile(r"(?:사업자\s*(?:등록\s*)?번호)[ \t]{0,3}[:=]?[ \t]{0,3}(?:\r?\n)?[ \t]{0,3}[(]?\Z")
_CORP_REG_RE = regex.compile(r"(?<!\d)(\d{6})-(\d{7})(?!\d)")
_CORP_LABEL_BEFORE_RE = regex.compile(r"(?:법인\s*(?:등록\s*)?번호)[ \t]{0,3}[:=]?[ \t]{0,3}(?:\r?\n)?[ \t]{0,3}[(]?\Z")
_CONTRACT_ID_RE = regex.compile(
    r"(?:(?<![가-힣])(?:계약번호|발주번호|구매주문번호|Contract\s*No\.?|PO\s*No\.?)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[A-Z0-9-]{5,24})|\b(?:CNTR|PO|NDA)-[A-Z0-9]{2,10}-[A-Z0-9-]{2,12}\b)",
    regex.IGNORECASE,
)
_PARTNER_LABELED_RE = regex.compile(
    r"(?<![가-힣])(?:거래처명|발주처|납품처|공급업체명|Vendor\s*Name|Client\s*Name)[ \t]{0,3}[:=|][ \t]{0,3}(?P<val>[^\r\n,;|]{2,50})",
    regex.IGNORECASE,
)

# 10. Auth & Infrastructure
_PRIVATE_KEY_RE = regex.compile(
    r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----[\s\S]{16,8192}?-----END (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"
)
_JWT_RE = regex.compile(
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}(?:\.[A-Za-z0-9_-]{6,})?\b"
)
_WELL_KNOWN_API_KEY_RE = regex.compile(
    r"\b(?:sk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,80}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{24,60}|glpat-[A-Za-z0-9_-]{16,60}|xox[baprs]-[A-Za-z0-9-]{16,80})\b"
)
# Careful word boundary `(?<![A-Za-z0-9_'])` avoids matching `'count:', token_count` in code!
_CREDENTIAL_KV_RE = regex.compile(
    r"(?<![A-Za-z0-9_'])(?:password|passwd|pwd|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|auth[_ -]?token|client[_ -]?secret|token|secret|session[_ -]?id|JSESSIONID|connect\.sid)"
    r"[ \t]*[:=][ \t]*[^\s,;]+",
    regex.IGNORECASE,
)
_BEARER_TOKEN_RE = regex.compile(
    r"\bBearer[ \t]+[A-Za-z0-9._~+/=-]{12,512}\b"
)
_CONN_STRING_RE = regex.compile(
    r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|amqp|mssql|jdbc:[a-z0-9]+)://[^\s\"'<>]{8,300}",
    regex.IGNORECASE,
)
_IPV4_RE = regex.compile(r"(?<!\d)(?<!\d\.)(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?!\d)(?!\.\d)")
_IPV4_VERSION_PREFIX_RE = regex.compile(
    r"(?<![A-Za-z0-9])(?:version|ver\.?|release|rel\.?|sdk|oid|mib|v)[ \t:=#-]{0,4}\Z",
    regex.IGNORECASE,
)
_IPV6_RE = regex.compile(
    r"(?<![A-Fa-f0-9:])(?:[A-Fa-f0-9]{1,4}:){3,7}[A-Fa-f0-9]{1,4}(?![A-Fa-f0-9:])"
)
_MAC_RE = regex.compile(
    r"(?<![A-Fa-f0-9:-])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![A-Fa-f0-9:])|(?<![A-Fa-f0-9:-])(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}(?![A-Fa-f0-9-])"
)
_INTERNAL_URL_PATH_RE = regex.compile(
    r"https?://[A-Za-z0-9.-]+\.(?:internal|corp|intra|local|lan|private)\b[^\s\"'<>]*"
    r"|(?<![A-Za-z0-9.-])[a-z0-9][a-z0-9-]{1,30}\.(?:internal|corp|intra|lan)\.[a-z]{2,12}\b"
    r"|(?<![A-Za-z0-9_])(?:/(?:etc|var/log|home|opt/internal|srv)/[A-Za-z0-9._/-]{3,120})"
    r"|(?:\\\\[A-Za-z0-9_.-]{2,32}\\[A-Za-z0-9_.$-]{2,40}(?:\\[A-Za-z0-9_.\s-]{1,60})*)"
)

# Fast C-level pre-check patterns for high-throughput streaming chunks
_NON_DIGIT_RE = re.compile(r"\D+")
_HANGUL_FAST_RE = regex.compile(r"[가-힣]")
_ADDR_HINT_RE = re.compile(r"[시군구][ \t]|세종특별자치시")
_DIGIT3_FAST_RE = regex.compile(r"\d{3}")
_DIGIT4_FAST_RE = regex.compile(r"\d{4}")
_OBF_AT_HINT_RE = regex.compile(r"[\[(]at[\])]", regex.IGNORECASE)
_BANK_CHUNK_GATE_RE = regex.compile(
    r"계좌|입금|출금|이체|송금|예금주|통장|은행|뱅크|신한|농협|축협|수협|신협|새마을금고|카뱅|케뱅|SC제일"
    r"|우리|하나|국민|기업|산업|씨티|우체국|토스|카카오|부산|경남|광주|전북|제주|대구"
    r"|(?<![A-Za-z0-9])(?:KB|NH|IBK|KDB)(?![A-Za-z0-9])"
)


def _emit(
    hits: List[RawCandidateHit],
    norm_view: NormalizedTextView,
    norm_start: int,
    norm_end: int,
    *,
    rule_id: str,
    category: str,
    confidence_type: ConfidenceType,
    confidence_score: float,
    mandatory: bool = False,
    severity: SeverityLevel = "high",
    forbid_partial_or_reversible: bool = False,
) -> None:
    if norm_start >= norm_end:
        return
    orig_s, orig_e = norm_view.to_original_span(norm_start, norm_end)
    if orig_s < orig_e:
        hits.append(
            RawCandidateHit(
                start=orig_s,
                end=orig_e,
                rule_id=rule_id,
                category=category,
                source="pii_recognizer",
                confidence_type=confidence_type,
                confidence_score=confidence_score,
                mandatory=mandatory,
                severity=severity,
                forbid_partial_or_reversible=forbid_partial_or_reversible,
            )
        )


def run_default_pii_recognizers(
    norm_view: NormalizedTextView,
    *,
    disabled_optional_ids: Optional[Set[str]] = None,
    mandatory_only: bool = False,
) -> List[RawCandidateHit]:
    """Run the complete 6-domain built-in PII & Infrastructure recognizer suite.

    Mandatory rules (`mandatory=True`) can NEVER be disabled via `disabled_optional_ids`.
    """
    disabled = (disabled_optional_ids or set()) - MANDATORY_PII_RULE_IDS
    text = norm_view.text
    hyphen_text = norm_view.hyphenated or text
    hits: List[RawCandidateHit] = []

    has_hangul = _HANGUL_FAST_RE.search(text) is not None
    has_digit3 = _DIGIT3_FAST_RE.search(hyphen_text) is not None
    has_digit4 = has_digit3 and (_DIGIT4_FAST_RE.search(hyphen_text) is not None)

    def is_on(rid: str) -> bool:
        if mandatory_only:
            return rid in MANDATORY_PII_RULE_IDS
        return rid not in disabled

    # 1) RRN & FRN (Mandatory)
    rrn_spans_seen: Set[Tuple[int, int]] = set()
    for view_txt in ((text, hyphen_text) if norm_view.hyphenated else (text,)) if has_digit4 else ():
        for m in _RRN_FRN_RE.finditer(view_txt, timeout=current_timeout()):
            if m.span() in rrn_spans_seen:
                continue
            front = m.group("front")
            fdate = m.group("fdate")
            if front is not None:
                if not valid_yymmdd(front):
                    continue
                front6 = front
            else:
                nums = regex.findall(r"\d+", fdate)
                try:
                    date(int(nums[0]), int(nums[1]), int(nums[2]))
                except ValueError:
                    continue
                front6 = nums[0][-2:] + f"{int(nums[1]):02d}{int(nums[2]):02d}"

            back = m.group("back")
            gender_digit = int(back[0])
            is_foreigner = gender_digit in (5, 6, 7, 8)
            has_label = _RRN_LABEL_RE.search(view_txt, max(0, m.start() - 25), m.start()) is not None

            if len(back) == 7 and back.isdigit():
                digits13 = front6 + back
                chk = frn_checksum_ok(digits13) if is_foreigner else rrn_checksum_ok(digits13)
                # Never blindly discard RRN/FRN on checksum failure (post-2020 random RRN or OCR/typo)
                conf_type: ConfidenceType = "verified_checksum" if chk else "deterministic_pattern"
                conf_score = 1.0 if chk else (0.90 if has_label else 0.85)
            else:
                conf_type = "deterministic_pattern"
                conf_score = 0.88 if has_label else 0.85

            rrn_spans_seen.add(m.span())
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.identity.frn" if is_foreigner else "pii.identity.rrn",
                category="foreigner_reg_no" if is_foreigner else "identity_number",
                confidence_type=conf_type,
                confidence_score=conf_score,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )

    # 2) Passport & Driver License (Mandatory)
    if has_digit3:
        for m in _PASSPORT_RE.finditer(text, timeout=current_timeout()):
            has_cue = "여권" in text[max(0, m.start() - 20) : m.start()] or "passport" in text[max(0, m.start() - 20) : m.start()].lower()
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.identity.passport",
                category="passport_number",
                confidence_type="deterministic_pattern",
                confidence_score=0.92 if has_cue else 0.72,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )
        for m in _PASSPORT_LABELED_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.identity.passport",
                category="passport_number",
                confidence_type="contextual_rule",
                confidence_score=0.94,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )

        dl_patterns = (_DL_NUMERIC_RE, _DL_NAMED_RE) if has_hangul else (_DL_NUMERIC_RE,)
        for dl_re in dl_patterns:
            for m in dl_re.finditer(hyphen_text, timeout=current_timeout()):
                _emit(
                    hits,
                    norm_view,
                    m.start(),
                    m.end(),
                    rule_id="pii.identity.driver_license",
                    category="driver_license",
                    confidence_type="deterministic_pattern",
                    confidence_score=0.86,
                    mandatory=True,
                    severity="critical",
                    forbid_partial_or_reversible=True,
                )

    # 3) Birthdate & Personal User ID
    if is_on("pii.personal.birth_date"):
        for m in _BIRTHDATE_LABELED_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.personal.birth_date",
                category="birth_date",
                confidence_type="contextual_rule",
                confidence_score=0.88,
                mandatory=False,
                severity="medium",
            )
    if is_on("pii.personal.user_id"):
        for m in _PERSONAL_ID_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.personal.user_id",
                category="personal_id",
                confidence_type="contextual_rule",
                confidence_score=0.85,
                mandatory=False,
                severity="medium",
            )

    # 4) Korean & English Personal Names
    if has_hangul and is_on("pii.person_name.kr"):
        for m in _KR_LABELED_NAME_RE.finditer(text, timeout=current_timeout()):
            nm = m.group("name")
            if nm not in _KR_NON_NAMES:
                _emit(
                    hits,
                    norm_view,
                    m.start("name"),
                    m.end("name"),
                    rule_id="pii.person_name.kr",
                    category="person_name",
                    confidence_type="contextual_rule",
                    confidence_score=0.88,
                    mandatory=False,
                    severity="high",
                )
                # Follow comma/dot-separated name lists after label (`참석자: 홍길동 수석연구원, 박지훈 책임연구원`)
                cursor = m.end("name")
                while cursor < len(text):
                    nm_next = _KR_LIST_NEXT_RE.match(text, cursor, timeout=current_timeout())
                    if nm_next is None:
                        break
                    cand = nm_next.group("name")
                    if cand not in _KR_NON_NAMES:
                        _emit(
                            hits,
                            norm_view,
                            nm_next.start("name"),
                            nm_next.end("name"),
                            rule_id="pii.person_name.kr",
                            category="person_name",
                            confidence_type="contextual_rule",
                            confidence_score=0.84,
                            mandatory=False,
                            severity="high",
                        )
                    cursor = nm_next.end("name")

        for m in _KR_TITLED_NAME_RE.finditer(text, timeout=current_timeout()):
            nm = m.group("name")
            if nm in _KR_NON_NAMES:
                continue
            # Avoid 2-char common words before short titles unless honorific `님/씨`
            if len(nm) == 2 and not m.group("hon") and nm[1] in "에는를을과와의면며엔":
                continue
            _emit(
                hits,
                norm_view,
                m.start("name"),
                m.end("name"),
                rule_id="pii.person_name.kr",
                category="person_name",
                confidence_type="contextual_rule",
                confidence_score=0.82 if m.group("hon") else 0.78,
                mandatory=False,
                severity="high",
            )

    if is_on("pii.person_name.en"):
        for m in _EN_NAME_LABELED_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("name"),
                m.end("name"),
                rule_id="pii.person_name.en",
                category="person_name",
                confidence_type="contextual_rule",
                confidence_score=0.84,
                mandatory=False,
                severity="high",
            )

    # 5) Phones & Email
    for view_txt in ((text, hyphen_text) if norm_view.hyphenated else (text,)) if has_digit3 else ():
        for m in _MOBILE_RE.finditer(view_txt, timeout=current_timeout()):
            has_sep = any(ch in m.group(0) for ch in ("-", ".", " "))
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.contact.phone_mobile",
                category="phone",
                confidence_type="deterministic_pattern",
                confidence_score=0.98 if has_sep else 0.90,
                mandatory=True,
                severity="high",
            )
        if is_on("pii.contact.phone_landline"):
            for m in _LANDLINE_RE.finditer(view_txt, timeout=current_timeout()):
                _emit(
                    hits,
                    norm_view,
                    m.start(),
                    m.end(),
                    rule_id="pii.contact.phone_landline",
                    category="phone",
                    confidence_type="deterministic_pattern",
                    confidence_score=0.92,
                    mandatory=False,
                    severity="medium",
                )
    if has_digit3 and "+" in text and is_on("pii.contact.phone_intl"):
        for m in _INTL_PHONE_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.contact.phone_intl",
                category="phone",
                confidence_type="deterministic_pattern",
                confidence_score=0.88,
                mandatory=False,
                severity="medium",
            )

    if "@" in text:
        for m in _EMAIL_STANDARD_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.contact.email",
                category="email",
                confidence_type="deterministic_pattern",
                confidence_score=0.99,
                mandatory=True,
                severity="high",
            )
    if _OBF_AT_HINT_RE.search(text) is not None:
        for m in _EMAIL_OBFUSCATED_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.contact.email",
                category="email",
                confidence_type="deterministic_pattern",
                confidence_score=0.92,
                mandatory=True,
                severity="high",
            )

    # 6) Korean Address & Postal Code
    if has_hangul and is_on("pii.address.kr") and _ADDR_HINT_RE.search(text) is not None:
        for m in _KR_ADDR_FULL_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.address.kr",
                category="address",
                confidence_type="contextual_rule",
                confidence_score=0.88,
                mandatory=False,
                severity="high",
            )
    if has_digit3 and is_on("pii.address.postal_code"):
        for m in _POSTAL_LABELED_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.address.postal_code",
                category="postal_code",
                confidence_type="contextual_rule",
                confidence_score=0.82,
                mandatory=False,
                severity="medium",
            )

    # 7) Financial: Bank Account, Account Holder, Credit Card, Financial Tx/Labels
    if has_digit3 and _BANK_CHUNK_GATE_RE.search(hyphen_text) is not None:
        for m in _ACCOUNT_CANDIDATE_RE.finditer(hyphen_text, timeout=current_timeout()):
            raw_acc = m.group(0)
            if len(raw_acc) < 10:
                continue
            digits = _NON_DIGIT_RE.sub("", raw_acc)
            if not (10 <= len(digits) <= 14):
                continue
            # Exclude RRN/FRN shapes (6-7 where front is valid date) so RRN owns them
            parts = raw_acc.replace(" ", "-").split("-")
            if len(parts) == 2 and len(parts[0]) == 6 and len(parts[1]) == 7 and valid_yymmdd(parts[0]):
                continue
            win = hyphen_text[max(0, m.start() - 18) : min(len(hyphen_text), m.end() + 18)]
            has_ctx = any(cue in win for cue in _BANK_CUES_NEARBY) or (
                _BANK_ADJACENT_RE.search(hyphen_text, max(0, m.start() - 10), m.start()) is not None
            )
            if not has_ctx:
                continue
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.finance.bank_account",
                category="bank_account",
                confidence_type="contextual_rule",
                confidence_score=0.86,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )

    if is_on("pii.finance.account_holder"):
        for m in _ACCOUNT_HOLDER_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.finance.account_holder",
                category="account_holder",
                confidence_type="contextual_rule",
                confidence_score=0.88,
                mandatory=False,
                severity="high",
            )

    seen_cards: Set[Tuple[int, int]] = set()
    if has_digit4:
        for c_re in _CARD_SHAPES:
            for m in _search_every_start(c_re, hyphen_text):
                if m.span() in seen_cards:
                    continue
                digits = _NON_DIGIT_RE.sub("", m.group(0))
                if not (13 <= len(digits) <= 19):
                    continue
                if luhn_ok(digits):
                    conf_t: ConfidenceType = "verified_checksum"
                    conf_s = 0.96
                elif _CARD_LABEL_BEFORE_RE.search(hyphen_text, max(0, m.start() - 24), m.start()) is not None:
                    conf_t = "contextual_rule"
                    conf_s = 0.78
                else:
                    continue
                seen_cards.add(m.span())
                _emit(
                    hits,
                    norm_view,
                    m.start(),
                    m.end(),
                    rule_id="pii.finance.card_number",
                    category="card_number",
                    confidence_type=conf_t,
                    confidence_score=conf_s,
                    mandatory=True,
                    severity="critical",
                    forbid_partial_or_reversible=True,
                )

    if is_on("pii.finance.tx_and_label"):
        for m in _FINANCE_TX_LABEL_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.finance.tx_and_label",
                category="financial_info",
                confidence_type="contextual_rule",
                confidence_score=0.84,
                mandatory=False,
                severity="high",
            )

    # 8) Medical: Patient Name, Patient ID, Diagnosis, ICD Code, Clinical Note, Prescription
    for m in _PATIENT_NAME_RE.finditer(text, timeout=current_timeout()):
        _emit(
            hits,
            norm_view,
            m.start("val"),
            m.end("val"),
            rule_id="pii.medical.patient_name",
            category="patient_name",
            confidence_type="contextual_rule",
            confidence_score=0.92,
            mandatory=True,
            severity="critical",
        )
    for m in _PATIENT_ID_RE.finditer(text, timeout=current_timeout()):
        s_i = m.start("val") if m.group("val") else m.start()
        e_i = m.end("val") if m.group("val") else m.end()
        _emit(
            hits,
            norm_view,
            s_i,
            e_i,
            rule_id="pii.medical.patient_id",
            category="patient_id",
            confidence_type="deterministic_pattern",
            confidence_score=0.92,
            mandatory=True,
            severity="critical",
            forbid_partial_or_reversible=True,
        )
    for m in _DIAGNOSIS_RE.finditer(text, timeout=current_timeout()):
        _emit(
            hits,
            norm_view,
            m.start("val"),
            m.end("val"),
            rule_id="pii.medical.diagnosis",
            category="diagnosis",
            confidence_type="contextual_rule",
            confidence_score=0.90,
            mandatory=True,
            severity="critical",
        )
    for m in _ICD_CODE_RE.finditer(text, timeout=current_timeout()):
        s_i = m.start("val") if m.group("val") else m.start()
        e_i = m.end("val") if m.group("val") else m.end()
        _emit(
            hits,
            norm_view,
            s_i,
            e_i,
            rule_id="pii.medical.icd_code",
            category="disease_code",
            confidence_type="deterministic_pattern",
            confidence_score=0.92,
            mandatory=True,
            severity="critical",
        )
    if is_on("pii.medical.clinical_note"):
        for m in _MEDICAL_RECORD_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.medical.clinical_note",
                category="medical_record",
                confidence_type="contextual_rule",
                confidence_score=0.86,
                mandatory=False,
                severity="high",
            )
    if is_on("pii.medical.prescription"):
        for m in _PRESCRIPTION_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.medical.prescription",
                category="prescription",
                confidence_type="contextual_rule",
                confidence_score=0.86,
                mandatory=False,
                severity="high",
            )

    # 9) Employee & Corporate
    for m in _EMPLOYEE_ID_CODE_RE.finditer(text, timeout=current_timeout()):
        _emit(
            hits,
            norm_view,
            m.start(),
            m.end(),
            rule_id="pii.corp.employee_id",
            category="employee_id",
            confidence_type="deterministic_pattern",
            confidence_score=0.95,
            mandatory=True,
            severity="high",
        )
    for m in _EMPLOYEE_ID_LABELED_RE.finditer(text, timeout=current_timeout()):
        _emit(
            hits,
            norm_view,
            m.start("val"),
            m.end("val"),
            rule_id="pii.corp.employee_id",
            category="employee_id",
            confidence_type="contextual_rule",
            confidence_score=0.92,
            mandatory=True,
            severity="high",
        )
    if has_hangul and is_on("pii.corp.org_unit"):
        for m in _ORG_UNIT_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.corp.org_unit",
                category="org_unit",
                confidence_type="contextual_rule",
                confidence_score=0.80,
                mandatory=False,
                severity="medium",
            )
    if has_hangul and is_on("pii.corp.job_title"):
        for m in _JOB_TITLE_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.corp.job_title",
                category="job_title",
                confidence_type="contextual_rule",
                confidence_score=0.78,
                mandatory=False,
                severity="advisory",
            )
    if has_digit3 and is_on("pii.corp.extension"):
        for m in _EXTENSION_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.corp.extension",
                category="extension_number",
                confidence_type="contextual_rule",
                confidence_score=0.82,
                mandatory=False,
                severity="medium",
            )
    if has_digit3 and is_on("pii.corp.business_reg_no"):
        for m in _BRN_RE.finditer(hyphen_text, timeout=current_timeout()):
            digits = m.group(1) + m.group(2) + m.group(3)
            if brn_checksum_ok(digits):
                ct: ConfidenceType = "verified_checksum"
                cs = 0.99
            elif _BRN_LABEL_BEFORE_RE.search(hyphen_text, max(0, m.start() - 24), m.start()) is not None:
                ct = "contextual_rule"
                cs = 0.78
            else:
                continue
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.corp.business_reg_no",
                category="business_reg_no",
                confidence_type=ct,
                confidence_score=cs,
                mandatory=False,
                severity="high",
            )
    if has_digit4 and is_on("pii.corp.corp_reg_no"):
        for m in _CORP_REG_RE.finditer(hyphen_text, timeout=current_timeout()):
            front6, back7 = m.group(1), m.group(2)
            # If front6 is a valid birthdate and back7 starts with 1..8, RRN/FRN already owns it unless explicit 법인번호 label
            has_corp_lbl = _CORP_LABEL_BEFORE_RE.search(hyphen_text, max(0, m.start() - 24), m.start()) is not None
            if valid_yymmdd(front6) and back7[0] in "12345678" and not has_corp_lbl:
                continue
            digits13 = front6 + back7
            if corp_reg_checksum_ok(digits13) and (has_corp_lbl or not valid_yymmdd(front6)):
                ct = "verified_checksum"
                cs = 0.96 if has_corp_lbl else 0.88
            elif has_corp_lbl:
                ct = "contextual_rule"
                cs = 0.78
            else:
                continue
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.corp.corp_reg_no",
                category="corp_reg_no",
                confidence_type=ct,
                confidence_score=cs,
                mandatory=False,
                severity="high",
            )
    if is_on("pii.corp.contract_id"):
        for m in _CONTRACT_ID_RE.finditer(text, timeout=current_timeout()):
            s_i = m.start("val") if m.group("val") else m.start()
            e_i = m.end("val") if m.group("val") else m.end()
            _emit(
                hits,
                norm_view,
                s_i,
                e_i,
                rule_id="pii.corp.contract_id",
                category="contract_id",
                confidence_type="deterministic_pattern",
                confidence_score=0.86,
                mandatory=False,
                severity="high",
            )
    if is_on("pii.corp.partner"):
        for m in _PARTNER_LABELED_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start("val"),
                m.end("val"),
                rule_id="pii.corp.partner",
                category="customer_supplier",
                confidence_type="contextual_rule",
                confidence_score=0.85,
                mandatory=False,
                severity="high",
            )

    # 10) Auth & Infrastructure
    if "-----BEGIN" in text:
        for m in _PRIVATE_KEY_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.private_key",
                category="private_key",
                confidence_type="deterministic_pattern",
                confidence_score=1.0,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )
    if "eyJ" in text:
        for m in _JWT_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.jwt",
                category="credential",
                confidence_type="deterministic_pattern",
                confidence_score=0.98,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )
    for m in _WELL_KNOWN_API_KEY_RE.finditer(text, timeout=current_timeout()):
        _emit(
            hits,
            norm_view,
            m.start(),
            m.end(),
            rule_id="pii.infra.api_key",
            category="credential",
            confidence_type="deterministic_pattern",
            confidence_score=0.99,
            mandatory=True,
            severity="critical",
            forbid_partial_or_reversible=True,
        )
    for cred_re in (_CREDENTIAL_KV_RE, _BEARER_TOKEN_RE):
        for m in cred_re.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.tokens_secrets",
                category="credential",
                confidence_type="deterministic_pattern",
                confidence_score=0.95,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )
    if "://" in text:
        for m in _CONN_STRING_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.connection_string",
                category="connection_string",
                confidence_type="deterministic_pattern",
                confidence_score=0.98,
                mandatory=True,
                severity="critical",
                forbid_partial_or_reversible=True,
            )

    if is_on("pii.infra.ip_address"):
        for m in _IPV4_RE.finditer(text, timeout=current_timeout()):
            octets = [int(m.group(i)) for i in range(1, 5)]
            if any(o > 255 for o in octets):
                continue
            # Disambiguate against software versions (`release version 2.4.10.1`, `v2.4.10.1`) & standard OIDs (`OID 1.3.6.1`)
            if _IPV4_VERSION_PREFIX_RE.search(text, max(0, m.start() - 20), m.start()) is not None:
                continue
            if octets[:3] == [1, 3, 6] and octets[3] == 1:
                continue
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.ip_address",
                category="ip_address",
                confidence_type="deterministic_pattern",
                confidence_score=0.92,
                mandatory=False,
                severity="high",
            )
        for m in _IPV6_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.ip_address",
                category="ip_address",
                confidence_type="deterministic_pattern",
                confidence_score=0.92,
                mandatory=False,
                severity="high",
            )

    if is_on("pii.infra.mac_address"):
        for m in _MAC_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.mac_address",
                category="mac_address",
                confidence_type="deterministic_pattern",
                confidence_score=0.92,
                mandatory=False,
                severity="medium",
            )

    if is_on("pii.infra.internal_url_host"):
        for m in _INTERNAL_URL_PATH_RE.finditer(text, timeout=current_timeout()):
            _emit(
                hits,
                norm_view,
                m.start(),
                m.end(),
                rule_id="pii.infra.internal_url_host",
                category="infra_endpoint",
                confidence_type="deterministic_pattern",
                confidence_score=0.86,
                mandatory=False,
                severity="high",
            )

    return hits
