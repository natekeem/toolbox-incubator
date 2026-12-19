"""Canonical Atomic Rule Library & Non-Duplicated Semiconductor + 13 Business Presets.

Design invariants (Section 7):
1. All presets compose canonical atomic rules from `ATOMIC_SHARED_RULES` by `rule_id` — zero duplicate
   rule definitions across presets.
2. Preserves all 4 Phase 1~2 preset IDs (`preset.semi-project-equip`, `preset.semi-process-recipe`,
   `preset.semi-yield-defect`, `preset.semi-roadmap-customer`) for 100% backward compatibility while
   adding expanded semiconductor presets covering all 13 semiconductor domains and all 13 business document presets.
3. 100% synthetic identifiers, project names, equipment IDs, and partner names — zero real corporate data.
"""
from __future__ import annotations

from typing import Any, Dict, List

from models.masking_policy import Rule
from services.masking_core.compiler import compile_policy_v2_to_v1_dict
from services.masking_core.types import PolicySpecV2, RuleSpecV2

# ============================================================================
# 1. Canonical Atomic Shared Rules (Single Source of Truth)
# ============================================================================

_ATOMIC_LIST: List[RuleSpecV2] = [
    # ---- Semiconductor: Project / Product / Codename / LOT / Wafer / Batch ----
    RuleSpecV2(
        id="semi.project.code",
        type="keyword",
        category="project_id",
        values=[
            "PROJECT-ALPHA",
            "PROJECT-TITAN",
            "PRJ-N2X-DEMO",
            "CODENAME-AURORA",
            "CODENAME-HYPERION",
            "CHIP-NEBULA-X1",
            "DIE-KRONOS-B0",
        ],
        severity="critical",
    ),
    RuleSpecV2(
        id="semi.project.context",
        type="context",
        category="project_id",
        values=[
            "Project Codename:",
            "과제코드명:",
            "Mask-Set ID:",
            "내부제품코드:",
            "Internal SKU:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="semi.project.lot_equip_id",
        type="regex",
        category="equipment_id",
        pattern=r"\b(?:PRJ|LOT|WFR|BATCH|MSK|REV|EQP|CHM|BAY|CLN)-[A-Z0-9]{2,8}(?:[-_][A-Z0-9]{1,8})+\b",
        severity="high",
    ),
    # ---- Semiconductor: Equipment / Chamber / Facility / MES ----
    RuleSpecV2(
        id="semi.equipment.keyword",
        type="keyword",
        category="equipment_id",
        values=[
            "FAB-DEMO-LINE7",
            "FAB-SYNTH-WEST2",
            "SUBFAB-GASBOX-19",
            "UPW-SKID-ALPHA3",
            "OHT-LOOP-NORTH04",
        ],
        severity="high",
    ),
    RuleSpecV2(
        id="semi.equipment.context",
        type="context",
        category="equipment_id",
        values=[
            "Tool-ID:",
            "Chamber-ID:",
            "Bay/Zone:",
            "장비식별자:",
            "설비코드:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="semi.mes.log_regex",
        type="regex",
        category="mes_log",
        pattern=r"\b(?:MES|FDC|AMHS|SECS|GEM)-[A-Z0-9]{2,10}(?:[-_][A-Z0-9]{1,10})+\b",
        severity="high",
    ),
    # ---- Semiconductor: Recipe / Process Parameter / Temp / Pressure / Gas Flow ----
    RuleSpecV2(
        id="semi.process.recipe_line",
        type="context",
        category="process_parameter",
        values=[
            "Recipe:",
            "공정조건:",
            "Chamber Temp:",
            "Chamber Setpoint:",
            "Etch Bias/Flow:",
            "Implant Dose/Energy:",
            "RF Power:",
            "Dose/Energy:",
            "Gas Flow:",
        ],
        context_follow_lines=2,
        negative_context_terms=[
            "Cafeteria",
            "Pasta",
            "boil ",
            "salt",
            "요리",
            "구내식당",
            "CyberChef",
            "From Base64",
            "Gunzip",
        ],
        severity="critical",
    ),
    RuleSpecV2(
        id="semi.process.recipe_code",
        type="regex",
        category="process_parameter",
        pattern=r"\bRCP[-_][A-Z0-9]{2,8}[-_][0-9]{2,4}[A-Z]?\b",
        exclude_pattern=r"^RCP[-_](?:EXAMPLE|SAMPLE|TEMPLATE)[-_]",
        severity="critical",
    ),
    RuleSpecV2(
        id="semi.process.preset_kw",
        type="keyword",
        category="process_parameter",
        values=[
            "HARC-ETCH-STACK-09",
            "ALD-CYCLE-SEQ-N2A",
            "CMP-SLURRY-MIX-S12",
            "RTA-SPIKE-PROFILE-B4",
            "EUV-DOSE-PRESET-X7",
        ],
        severity="high",
    ),
    RuleSpecV2(
        id="semi.process.semantic",
        type="semantic",
        category="process_parameter",
        instruction=(
            "Select nonpublic semiconductor fabrication process conditions such as specific recipe setpoints, "
            "chamber temperatures, pressures, gas flow rates (sccm), RF power, CMP downforce/slurry flow, "
            "EUV dose/focus offsets, or implant dose/energy values; do not select generic textbook definitions."
        ),
        positive_examples=[
            "Anneal step setpoint: 940C, N2 1200 sccm, 35 Torr for 45 sec.",
            "EUV etch chamber bias 420W with CF4/O2 85/15 sccm.",
        ],
        negative_examples=[
            "Rapid thermal annealing is widely used in semiconductor manufacturing.",
            "Gas flow is typically measured in sccm units.",
        ],
        severity="critical",
    ),
    # ---- Semiconductor: Yield / Defect / Failure Analysis ----
    RuleSpecV2(
        id="semi.yield.context",
        type="context",
        category="yield_metric",
        values=[
            "Prime Yield:",
            "Sort Yield:",
            "Final Test Yield:",
            "양품수율:",
            "수율:",
            "불량률:",
            "Defect Density:",
            "D0:",
            "Kill Ratio:",
        ],
        context_follow_lines=2,
        severity="critical",
    ),
    RuleSpecV2(
        id="semi.defect.case_code",
        type="keyword",
        category="defect_analysis",
        values=[
            "DEF-BRIDGE-04",
            "DEF-VOID-EUV-99",
            "FA-CASE-2026-DEMO",
            "BIN-FAIL-SRAM-07",
            "EDGE-DELAM-CODE3",
            "WAFER-SCRAP-BATCH12",
        ],
        severity="high",
    ),
    RuleSpecV2(
        id="semi.defect.case_regex",
        type="regex",
        category="defect_analysis",
        pattern=r"\b(?:FA-CASE|DEF-SIG|YLD-RPT|EXCUR-ID)[-_][A-Z0-9_-]{4,20}\b",
        severity="high",
    ),
    RuleSpecV2(
        id="semi.yield.semantic",
        type="semantic",
        category="yield_metric",
        instruction=(
            "Select nonpublic manufacturing performance figures including wafer/lot yield percentages, "
            "KGD ratios, scrap rates, excursion rates, defect density values, and root-cause failure metrics tied to "
            "a product or lot; do not select general definitions of yield."
        ),
        positive_examples=[
            "Sample product yield: 87.4% (edge particle excursion +3.1%).",
            "Lot B42 wafer sort yield recovered from 78.2% to 91.0% after chamber clean.",
        ],
        negative_examples=[
            "Yield is a manufacturing metric measuring good dies per wafer.",
            "Defect analysis helps improve overall factory productivity.",
        ],
        severity="critical",
    ),
    # ---- Semiconductor: CAPA / Quality Issue & Production Capacity / Utilization ----
    RuleSpecV2(
        id="semi.quality.ticket_regex",
        type="regex",
        category="quality_capa",
        pattern=r"\b(?:Q-HOLD|CAPA|8D-RPT|RMA-CASE)[-_][0-9]{4}[-_][A-Z0-9]{2,10}\b",
        severity="high",
    ),
    RuleSpecV2(
        id="semi.quality.context",
        type="context",
        category="quality_capa",
        values=[
            "Root Cause:",
            "Containment Action:",
            "CAPA Action:",
            "근본원인:",
            "시정조치:",
            "품질이슈요약:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="semi.capacity.code_regex",
        type="regex",
        category="production_capacity",
        pattern=r"\b(?:CAP-PLAN|WIP-SNAP|OEE-LOG)[-_][A-Z0-9_-]{4,16}\b",
        severity="high",
    ),
    RuleSpecV2(
        id="semi.capacity.context",
        type="context",
        category="production_capacity",
        values=[
            "Monthly Capacity:",
            "Wafer Starts:",
            "Tool OEE:",
            "Cycle Time (TAT):",
            "월투입량:",
            "생산캐파:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    # ---- Semiconductor: Roadmap / Customer / Supplier / Contract / Unit Price / R&D Spec ----
    RuleSpecV2(
        id="semi.roadmap.context",
        type="context",
        category="product_roadmap",
        values=[
            "Tape-out:",
            "Risk Production:",
            "MP Schedule:",
            "HVM Target:",
            "양산일정:",
            "테이프아웃일정:",
            "개발로드맵:",
            "로드맵:",
        ],
        context_follow_lines=2,
        severity="critical",
    ),
    RuleSpecV2(
        id="semi.roadmap.gate_regex",
        type="regex",
        category="product_roadmap",
        pattern=r"\b(?:MS-TO|MS-MP|PDK-FREEZE|HVM-GATE)[-_][0-9]{4}Q[1-4](?:[-_][A-Z0-9]{1,8})?\b",
        severity="high",
    ),
    RuleSpecV2(
        id="semi.customer.keyword",
        type="keyword",
        category="customer_data",
        values=[
            "CUST-ACME-SEMI",
            "CUST-ORION-LABS",
            "NDA-PARTNER-01",
            "ORION-AI-LABS",
            "ACME-SEMI-CORP",
            "NOVA-PHOTONICS-INC",
            "KRYPTON-MATERIALS-LTD",
            "ZENITH-LITHO-SYS",
        ],
        severity="high",
    ),
    RuleSpecV2(
        id="semi.customer.sku_regex",
        type="regex",
        category="customer_data",
        pattern=r"\b(?:CUST|NDA|SKU|SUPP)[-_][A-Z0-9]{2,10}[-_][A-Z0-9]{2,10}\b",
        severity="high",
    ),
    RuleSpecV2(
        id="semi.pricing.context",
        type="context",
        category="contract_pricing",
        values=[
            "Wafer Pricing:",
            "Unit Price:",
            "공급단가:",
            "계약단가:",
            "전용물량계약:",
            "Customer Account:",
            "Supplier NDA:",
        ],
        context_follow_lines=2,
        severity="critical",
    ),
    RuleSpecV2(
        id="semi.rnd.spec_context",
        type="context",
        category="rnd_specification",
        values=[
            "Design Rule:",
            "SRAM Cell Area:",
            "Reticle Die Size:",
            "설계규칙:",
            "소자특성:",
            "기술사양:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="semi.roadmap.semantic",
        type="semantic",
        category="product_roadmap",
        instruction=(
            "Select unreleased product roadmap milestones, tape-out schedules, risk/mass production target "
            "quarters, wafer pricing/rebate terms, and customer-specific qualification schedules or custom SKU specifications; "
            "do not select general historical semiconductor industry statements."
        ),
        positive_examples=[
            "Next-gen synthetic node N14X-DEMO targets risk production in 2027-Q4 for custom AI accelerator.",
            "Customer qualification sample delivery scheduled for 2027-05-15.",
        ],
        negative_examples=[
            "Moore's law has guided semiconductor scaling for decades.",
            "Semiconductor development includes design, tape-out, and mass production phases.",
        ],
        severity="critical",
    ),
    # ---- Business Common Atomic Rules (Finance, Medical, Meetings, Reports, Logs, Code, Contracts, AI Prompt) ----
    RuleSpecV2(
        id="biz.finance.invoice_context",
        type="context",
        category="financial_info",
        values=[
            "세금계산서번호:",
            "입금계좌안내:",
            "정산금액:",
            "청구금액:",
            "Invoice No:",
            "Wire Transfer:",
            "Remittance Account:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="biz.medical.chart_context",
        type="context",
        category="medical_record",
        values=[
            "진단소견:",
            "판독결과:",
            "투약지시:",
            "수술소견:",
            "환자상태:",
            "Discharge Summary:",
            "Pathology Note:",
        ],
        context_follow_lines=2,
        severity="critical",
        mandatory=True,
    ),
    RuleSpecV2(
        id="biz.meeting.attendee_context",
        type="label_value",
        category="person_name",
        values=["참석자명단", "발표자", "회의주관", "배석자", "작성책임자", "Minutes Author"],
        severity="medium",
    ),
    RuleSpecV2(
        id="biz.meeting.action_confidential",
        type="context",
        category="confidential_note",
        values=["대외비결정사항:", "비공개안건:", "임원보고메모:", "Confidential Decision:"],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="biz.comms.header_label",
        type="label_value",
        category="contact_header",
        values=["From", "To", "Cc", "Bcc", "보낸사람", "받는사람", "참조자", "메신저대화상대"],
        severity="medium",
    ),
    RuleSpecV2(
        id="biz.report.kpi_context",
        type="context",
        category="business_confidential",
        values=["미공개실적:", "영업이익전망:", "수주목표:", "원가절감액:", "Internal Forecast:"],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="biz.tabular.sensitive_schema",
        type="schema",
        category="tabular_pii",
        column_names=[
            "주민등록번호", "rrn", "성명", "name", "연락처", "phone", "이메일", "email",
            "계좌번호", "account_no", "카드번호", "card_no", "사번", "emp_id", "주소", "address",
            "급여", "salary", "단가", "unit_price",
        ],
        severity="high",
    ),
    RuleSpecV2(
        id="biz.log.session_cookie_regex",
        type="regex",
        category="credential",
        pattern=r"(?i)\b(?:Set-Cookie|Cookie|X-Api-Key|X-Auth-Token|Authorization)\s*:\s*[^\r\n]+",
        mandatory=True,
        forbid_partial_or_reversible=True,
        severity="critical",
    ),
    RuleSpecV2(
        id="biz.code.env_secret_regex",
        type="regex",
        category="credential",
        pattern=r"(?m)^[ \t]*(?:export[ \t]+)?[A-Z0-9_]*(?:SECRET|PASSWORD|PASSWD|TOKEN|API_KEY|PRIVATE_KEY|ACCESS_KEY)[A-Z0-9_]*[ \t]*=[ \t]*[^\r\n#]+",
        mandatory=True,
        forbid_partial_or_reversible=True,
        severity="critical",
    ),
    RuleSpecV2(
        id="biz.contract.clause_context",
        type="context",
        category="contract_pricing",
        values=[
            "계약금액:",
            "지체상금:",
            "단가합의:",
            "위약금조항:",
            "선급금조건:",
            "Contract Value:",
            "Rebate Terms:",
        ],
        context_follow_lines=2,
        severity="high",
    ),
    RuleSpecV2(
        id="biz.ai_prompt.semantic",
        type="semantic",
        category="confidential_export",
        instruction=(
            "Select internal company project names, unreleased financial or manufacturing metrics, customer deal terms, "
            "proprietary source-code credentials, or personally identifiable employee/customer details before external AI prompt use; "
            "do not select generic programming questions or public technical concepts."
        ),
        positive_examples=[
            "Summarize why PROJECT-ALPHA wafer sort yield fell to 81.3% for CUST-ORION-LABS.",
        ],
        negative_examples=[
            "Explain how Python asyncio EventLoop schedules coroutines.",
        ],
        severity="high",
    ),
]

ATOMIC_SHARED_RULES: Dict[str, RuleSpecV2] = {r.id: r for r in _ATOMIC_LIST}


# ============================================================================
# 2. Preset Definitions (Composing Atomic Shared Rules by Reference)
# ============================================================================

PRESET_DEFINITIONS: List[Dict[str, Any]] = [
    # ---- Semiconductor Presets (4 legacy IDs preserved + 3 extended semiconductor modules) ----
    {
        "id": "preset.semi-project-equip",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "project_equipment",
        "title": "반도체 프로젝트·LOT·설비 식별자 (Synthetic)",
        "description": "가상 프로젝트/코드명, LOT/Wafer/Batch 번호 및 클린룸·설비·챔버 식별자를 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다. 사내 이식 시 보안 승인된 실제 분류 사전으로 교체하세요.",
        "rule_ids": [
            "semi.project.code",
            "semi.project.context",
            "semi.project.lot_equip_id",
            "semi.equipment.keyword",
            "semi.equipment.context",
        ],
    },
    {
        "id": "preset.semi-process-recipe",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "process_parameter",
        "title": "반도체 공정 레시피·온도·압력·가스 유량 (Synthetic)",
        "description": "챔버 온도·압력·가스 유량(sccm)·RF 파워·이온주입 조건 및 공정 레시피 코드를 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다.",
        "rule_ids": [
            "semi.process.recipe_line",
            "semi.process.recipe_code",
            "semi.process.preset_kw",
            "semi.process.semantic",
        ],
    },
    {
        "id": "preset.semi-yield-defect",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "yield_defect",
        "title": "반도체 수율·결함밀도·불량 분석(FA) (Synthetic)",
        "description": "Prime/Sort/FT 수율, 불량 밀도(D0), Kill Ratio, 스크랩 및 FA 케이스 식별자를 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다.",
        "rule_ids": [
            "semi.yield.context",
            "semi.defect.case_code",
            "semi.defect.case_regex",
            "semi.yield.semantic",
        ],
    },
    {
        "id": "preset.semi-roadmap-customer",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "roadmap_customer",
        "title": "반도체 미공개 일정·로드맵·고객사·단가 (Synthetic)",
        "description": "테이프아웃·리스크/본양산 일정, 고객사/공급사 코드, 커스텀 SKU 및 웨이퍼 공급 단가를 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다.",
        "rule_ids": [
            "semi.roadmap.context",
            "semi.roadmap.gate_regex",
            "semi.customer.keyword",
            "semi.customer.sku_regex",
            "semi.pricing.context",
            "semi.roadmap.semantic",
        ],
    },
    {
        "id": "preset.semi-quality-capa",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "quality_capa",
        "title": "반도체 CAPA·품질 이슈·8D 분석 (Synthetic)",
        "description": "품질 홀드(Q-HOLD), CAPA 시정조치, 8D 근본원인, 신뢰성 실패 및 격리 LOT 정보를 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다.",
        "rule_ids": [
            "semi.quality.ticket_regex",
            "semi.quality.context",
            "semi.defect.case_regex",
        ],
    },
    {
        "id": "preset.semi-capacity-mes",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "capacity_mes",
        "title": "반도체 생산 캐파·가동률·MES 제조 로그 (Synthetic)",
        "description": "월간 투입량(WSPM), 설비 가동률(OEE), TAT, 재공(WIP) 및 MES/FDC/AMHS 제조 로그 코드를 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다.",
        "rule_ids": [
            "semi.capacity.code_regex",
            "semi.capacity.context",
            "semi.mes.log_regex",
            "semi.project.lot_equip_id",
        ],
    },
    {
        "id": "preset.semi-contract-rnd",
        "preset_version": "2.0.0",
        "group": "semiconductor",
        "domain": "contract_rnd",
        "title": "반도체 연구개발 기술사양·계약 단가 (Synthetic)",
        "description": "선단 소자 설계규칙(Design Rule), 다이 면적, 마스크 층수 및 고객/공급사 단가 조건을 탐지합니다.",
        "synthetic_notice": "공개 저장소용 100% 합성 예시 규칙입니다.",
        "rule_ids": [
            "semi.rnd.spec_context",
            "semi.pricing.context",
            "semi.customer.sku_regex",
            "semi.project.code",
        ],
    },
    # ---- 13 Business Type Presets (Composing Common Atomic Rules) ----
    {
        "id": "preset.biz-general-pii",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "general_pii",
        "title": "일반 개인정보 보호",
        "description": "이름·주민/외국인/여권/운전면허번호·연락처·이메일·주소 등 기본 개인정보 전반을 보호합니다.",
        "synthetic_notice": "기본 내장 6대 영역 PII 탐지기와 표 민감 컬럼 스키마 규칙을 결합합니다.",
        "rule_ids": ["biz.tabular.sensitive_schema"],
    },
    {
        "id": "preset.biz-finance-proof",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "finance_document",
        "title": "금융 및 증빙 문서",
        "description": "계좌번호·예금주·카드번호·세금계산서·정산/청구금액·계약 단가 등 금융 증빙 정보를 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": ["biz.finance.invoice_context", "biz.contract.clause_context"],
    },
    {
        "id": "preset.biz-medical-diag",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "medical_document",
        "title": "의료 및 진단 문서",
        "description": "환자명·환자번호·진단명·질병코드(KCD/ICD)·진료소견·처방/투약 정보를 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": ["biz.medical.chart_context"],
    },
    {
        "id": "preset.biz-meeting-minutes",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "meeting_minutes",
        "title": "회의록",
        "description": "참석자·발표자 명단, 비공개 의사결정 안건, 과제 코드명 및 미공개 일정을 함께 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "biz.meeting.attendee_context",
            "biz.meeting.action_confidential",
            "semi.project.code",
            "semi.roadmap.context",
        ],
    },
    {
        "id": "preset.biz-email-messenger",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "email_messenger",
        "title": "이메일 및 메신저",
        "description": "발신/수신/참조 헤더, 개인 연락처, 사번 및 본문 내 과제·고객사 민감 언급을 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "biz.comms.header_label",
            "semi.project.code",
            "semi.customer.keyword",
        ],
    },
    {
        "id": "preset.biz-work-report",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "work_report",
        "title": "업무 보고서",
        "description": "미공개 실적/전망 KPI, 과제 식별자, 수율·캐파 요약 및 임원 보고 기밀 문구를 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "biz.report.kpi_context",
            "biz.meeting.action_confidential",
            "semi.project.code",
            "semi.yield.context",
            "semi.capacity.context",
        ],
    },
    {
        "id": "preset.biz-tabular-data",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "tabular_csv_tsv",
        "title": "Excel / CSV / TSV 데이터",
        "description": "표 헤더 스키마 및 셀 패턴을 분석하여 인적사항·금융·사번·단가 컬럼을 일괄 탐지합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": ["biz.tabular.sensitive_schema", "semi.customer.sku_regex"],
    },
    {
        "id": "preset.biz-system-server-log",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "system_server_log",
        "title": "시스템 및 서버 로그",
        "description": "HTTP 인증/쿠키 헤더, API Key/JWT/세션ID, DB 연결문자열, 내부 IP/URL 및 이메일을 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": ["biz.log.session_cookie_regex", "biz.code.env_secret_regex"],
    },
    {
        "id": "preset.biz-mes-equip-log",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "mes_equip_log",
        "title": "MES 및 설비 로그",
        "description": "MES/FDC/AMHS 이벤트 로그의 설비·챔버·LOT·웨이퍼 ID 및 공정 레시피 설정값을 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "semi.mes.log_regex",
            "semi.project.lot_equip_id",
            "semi.equipment.context",
            "semi.process.recipe_code",
            "semi.process.recipe_line",
        ],
    },
    {
        "id": "preset.biz-source-config",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "source_config",
        "title": "소스코드 및 설정 파일",
        "description": ".env·YAML·JSON·코드 내 하드코딩된 시크릿/토큰/패스워드, Private Key 및 연결 문자열을 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": ["biz.code.env_secret_regex", "biz.log.session_cookie_regex"],
    },
    {
        "id": "preset.biz-contract-purchase",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "contract_purchase",
        "title": "계약 및 구매 문서",
        "description": "계약/발주번호, 공급 단가, 리베이트 조건, 위약금 조항, 고객사/공급사 및 계좌 정보를 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "biz.contract.clause_context",
            "biz.finance.invoice_context",
            "semi.pricing.context",
            "semi.customer.keyword",
            "semi.customer.sku_regex",
        ],
    },
    {
        "id": "preset.biz-rnd-spec",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "rnd_document",
        "title": "연구개발 문서",
        "description": "미공개 과제 코드명, 설계규칙·소자특성 기술사양, 실험 공정 레시피 및 평가 수율을 보호합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "semi.rnd.spec_context",
            "semi.project.code",
            "semi.project.context",
            "semi.process.recipe_line",
            "semi.process.recipe_code",
            "semi.yield.context",
        ],
    },
    {
        "id": "preset.biz-ai-prompt-export",
        "preset_version": "2.0.0",
        "group": "business",
        "domain": "ai_prompt_export",
        "title": "AI 프롬프트 반출 보안",
        "description": "외부/사내 AI 프롬프트 입력 전 개인정보, 인증키, 프로젝트 코드명, 공정/수율/단가 기밀을 종합 점검합니다.",
        "synthetic_notice": "합성 규칙 조합 프리셋입니다.",
        "rule_ids": [
            "biz.code.env_secret_regex",
            "biz.log.session_cookie_regex",
            "semi.project.code",
            "semi.project.lot_equip_id",
            "semi.process.recipe_code",
            "semi.process.recipe_line",
            "semi.yield.context",
            "semi.pricing.context",
            "biz.ai_prompt.semantic",
        ],
    },
]


def build_hydrated_presets() -> List[Dict[str, Any]]:
    """Hydrate each preset with both `rules_v2` (`RuleSpecV2`) and frozen v1.0 `rules` (`models.masking_policy.Rule`)."""
    hydrated: List[Dict[str, Any]] = []
    for p in PRESET_DEFINITIONS:
        v2_rules: List[RuleSpecV2] = [ATOMIC_SHARED_RULES[rid] for rid in p["rule_ids"]]
        compiled_v1 = compile_policy_v2_to_v1_dict(PolicySpecV2(rules=v2_rules), allow_compaction=True)
        v1_rule_objs = [Rule.model_validate(r_dict) for r_dict in compiled_v1["rules"]]
        hydrated.append(
            {
                "id": p["id"],
                "preset_version": p["preset_version"],
                "group": p["group"],
                "domain": p["domain"],
                "title": p["title"],
                "description": p["description"],
                "synthetic_notice": p["synthetic_notice"],
                "rule_ids": list(p["rule_ids"]),
                "rules_v2": v2_rules,
                "rules": v1_rule_objs,
            }
        )
    return hydrated


HYDRATED_PRESETS: List[Dict[str, Any]] = build_hydrated_presets()
HYDRATED_PRESET_MAP: Dict[str, Dict[str, Any]] = {p["id"]: p for p in HYDRATED_PRESETS}
