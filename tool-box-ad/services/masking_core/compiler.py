"""Policy Compiler (v2 -> frozen v1.0 wire contract & offline Policy Bundle), Diff, and Conflict Checker."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import regex

from services.masking_core.recognizers.pii_recognizers import MANDATORY_PII_RULE_IDS
from services.masking_core.types import OperatorSettings, PolicySpecV2, RuleSpecV2

MAX_V1_RULES = 50
MAX_V1_WIRE_BYTES = 65_536


def _compile_rule_v2_to_v1_dict(rule: RuleSpecV2) -> Optional[Dict[str, Any]]:
    """Compile a single `RuleSpecV2` into a `contracts/policy.schema.json` v1.0 `Rule` dictionary."""
    safe_id = rule.id
    if safe_id.startswith("builtin."):
        safe_id = "custom." + safe_id[len("builtin.") :]

    if rule.type in ("keyword", "context"):
        vals = [v.strip() for v in rule.values if v and v.strip()][:100]
        if not vals:
            return None
        return {
            "id": safe_id[:80],
            "type": rule.type,
            "category": rule.category[:80],
            "values": vals,
            "pattern": "",
            "instruction": "",
            "positive_examples": [],
            "negative_examples": [],
        }

    if rule.type == "regex":
        if not rule.pattern or len(rule.pattern) > 512:
            return None
        return {
            "id": safe_id[:80],
            "type": "regex",
            "category": rule.category[:80],
            "values": [],
            "pattern": rule.pattern,
            "instruction": "",
            "positive_examples": [],
            "negative_examples": [],
        }

    if rule.type == "label_value":
        labels = [v.strip().rstrip(":=") for v in rule.values if v and v.strip()]
        if not labels:
            return None
        lbl_alt = "|".join(regex.escape(lb) for lb in sorted(labels, key=len, reverse=True))
        val_pat = rule.pattern if rule.pattern else r"[^\r\n,;|]{1,80}"
        pat = rf"(?i)(?:{lbl_alt})[ \t]*[:=|][ \t]*{val_pat}"
        if len(pat) > 512:
            # Fallback to context rule if combined label pattern exceeds 512 chars
            return {
                "id": safe_id[:80],
                "type": "context",
                "category": rule.category[:80],
                "values": [f"{lb}:" for lb in labels[:50]],
                "pattern": "",
                "instruction": "",
                "positive_examples": [],
                "negative_examples": [],
            }
        return {
            "id": safe_id[:80],
            "type": "regex",
            "category": rule.category[:80],
            "values": [],
            "pattern": pat,
            "instruction": "",
            "positive_examples": [],
            "negative_examples": [],
        }

    if rule.type == "fuzzy":
        vals = [v.strip() for v in rule.values if v and v.strip()][:100]
        if not vals:
            return None
        return {
            "id": safe_id[:80],
            "type": "keyword",
            "category": rule.category[:80],
            "values": vals,
            "pattern": "",
            "instruction": "",
            "positive_examples": [],
            "negative_examples": [],
        }

    if rule.type == "schema":
        cols = [c.strip() for c in (rule.column_names or rule.values) if c and c.strip()]
        if not cols:
            return None
        col_alt = "|".join(regex.escape(c) for c in cols[:20])
        pat = rf'(?i)"?(?:{col_alt})"?\s*[:=]\s*"?[^",\r\n]{{1,100}}"?'
        if len(pat) <= 512:
            return {
                "id": safe_id[:80],
                "type": "regex",
                "category": rule.category[:80],
                "values": [],
                "pattern": pat,
                "instruction": "",
                "positive_examples": [],
                "negative_examples": [],
            }
        return None

    if rule.type == "semantic":
        if not rule.instruction.strip():
            return None
        return {
            "id": safe_id[:80],
            "type": "semantic",
            "category": rule.category[:80],
            "values": [],
            "pattern": "",
            "instruction": rule.instruction[:2000],
            "positive_examples": [x[:512] for x in rule.positive_examples[:10]],
            "negative_examples": [x[:512] for x in rule.negative_examples[:10]],
        }

    return None


def compile_policy_v2_to_v1_dict(policy_v2: PolicySpecV2, *, allow_compaction: bool = True) -> Dict[str, Any]:
    """Compile `PolicySpecV2` into a strictly valid frozen `contracts/policy.schema.json` v1.0 dict.

    When > 50 rules are present (e.g. combining 15+ domain presets simultaneously in `preset.semi-all-bundle`),
    `allow_compaction=True` packs compatible `keyword` and `context` rules sharing the same `category`
    so the v1.0 wire payload stays `<= 50` rules and `<= 64 KB` without losing detection coverage.
    """
    v1_rules: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    required_rules = {}

    for r in policy_v2.rules:
        d = _compile_rule_v2_to_v1_dict(r)
        if not d:
            raise ValueError("Rule is not representable in v1")
        rid = d["id"]
        if rid in seen_ids:
            suffix = 2
            while f"{rid[:75]}.{suffix}" in seen_ids:
                suffix += 1
            d["id"] = f"{rid[:75]}.{suffix}"
        seen_ids.add(d["id"])
        v1_rules.append(d)
        if r.mandatory:
            required_rules[d["id"]] = d

    if len(v1_rules) > MAX_V1_RULES and allow_compaction:
        compacted: List[Dict[str, Any]] = []
        kw_buckets: Dict[str, Dict[str, Any]] = {}
        ctx_buckets: Dict[str, Dict[str, Any]] = {}
        other_rules: List[Dict[str, Any]] = []

        for d in v1_rules:
            cat = d["category"]
            if d["type"] == "keyword":
                bucket = kw_buckets.get(cat)
                if bucket is None:
                    kw_buckets[cat] = {**d, "values": list(d["values"])}
                    compacted.append(kw_buckets[cat])
                else:
                    existing = set(bucket["values"])
                    for val in d["values"]:
                        if val not in existing:
                            if len(bucket["values"]) >= 100:
                                raise ValueError("Too many v1 keyword or context values")
                            bucket["values"].append(val)
                            existing.add(val)
            elif d["type"] == "context":
                bucket = ctx_buckets.get(cat)
                if bucket is None:
                    ctx_buckets[cat] = {**d, "values": list(d["values"])}
                    compacted.append(ctx_buckets[cat])
                else:
                    existing = set(bucket["values"])
                    for val in d["values"]:
                        if val not in existing:
                            if len(bucket["values"]) >= 100:
                                raise ValueError("Too many v1 keyword or context values")
                            bucket["values"].append(val)
                            existing.add(val)
            else:
                other_rules.append(d)

        # Merge same-category regex rules via alternation if still > 50
        if len(compacted) + len(other_rules) > MAX_V1_RULES:
            rx_buckets: Dict[str, Dict[str, Any]] = {}
            sem_rules: List[Dict[str, Any]] = []
            for d in other_rules:
                if d["type"] == "regex":
                    cat = d["category"]
                    bucket = rx_buckets.get(cat)
                    cand_pat = f"(?:{bucket['pattern']})|(?:{d['pattern']})" if bucket else d["pattern"]
                    if bucket is not None and len(cand_pat) <= 512:
                        bucket["pattern"] = cand_pat
                    elif bucket is None:
                        rx_buckets[cat] = dict(d)
                        compacted.append(rx_buckets[cat])
                    else:
                        sem_rules.append(d)
                else:
                    sem_rules.append(d)
            v1_rules = (compacted + sem_rules)
        else:
            v1_rules = (compacted + other_rules)

    final = {r["id"]: r for r in v1_rules}
    if any(final.get(rule_id) != rule for rule_id, rule in required_rules.items()):
        raise ValueError("Mandatory policy rule would be lost in v1 compaction")
    if len(v1_rules) > MAX_V1_RULES:
        raise ValueError("compiled v1.0 policy exceeds the rule limit")
    out = {
        "version": "1.0",
        "rules": v1_rules,
        "enable_text_llm": bool(policy_v2.enable_text_llm),
        "enable_vision_llm": bool(policy_v2.enable_vision_llm),
        "padding_px": max(0, min(50, int(policy_v2.padding_px))),
    }
    encoded = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_V1_WIRE_BYTES:
        raise ValueError("compiled v1.0 policy exceeds 64KB wire limit")
    return out


def detect_policy_conflicts(rules: Sequence[RuleSpecV2]) -> List[Dict[str, Any]]:
    """Inspect a rule list for ID collisions, cross-category literal overlaps, overly broad regexes, or mandatory weakening."""
    issues: List[Dict[str, Any]] = []
    seen_ids: Dict[str, str] = {}
    literal_to_rule: Dict[str, Tuple[str, str]] = {}

    for r in rules:
        if r.id in seen_ids:
            issues.append(
                {
                    "severity": "error",
                    "kind": "duplicate_rule_id",
                    "rule_id": r.id,
                    "message": f"규칙 ID '{r.id}'가 중복 정의되었습니다.",
                }
            )
        seen_ids[r.id] = r.category

        if r.id in MANDATORY_PII_RULE_IDS and (r.exclude_values or r.exclude_pattern):
            issues.append(
                {
                    "severity": "error",
                    "kind": "mandatory_weakening",
                    "rule_id": r.id,
                    "message": f"필수 보호 규칙 '{r.id}'에는 예외(exclude) 조건을 추가할 수 없습니다.",
                }
            )

        if r.type in ("keyword", "context", "label_value"):
            for v in r.values:
                norm_v = v.strip().lower()
                if not norm_v:
                    continue
                if norm_v in literal_to_rule:
                    prev_id, prev_cat = literal_to_rule[norm_v]
                    if prev_cat != r.category:
                        issues.append(
                            {
                                "severity": "warning",
                                "kind": "category_collision",
                                "rule_id": r.id,
                                "other_rule_id": prev_id,
                                "value": v,
                                "message": f"동일 구문 '{v}'이(가) 서로 다른 카테고리('{prev_cat}' vs '{r.category}')에 중복 등록되어 있습니다.",
                            }
                        )
                else:
                    literal_to_rule[norm_v] = (r.id, r.category)

        if r.type == "regex" and r.pattern:
            # Flag overly broad patterns that match single digits or plain spaces
            try:
                compiled = regex.compile(r.pattern, flags=regex.IGNORECASE)
                for benign_probe in ("a", "1", "the", "테스트"):
                    if compiled.search(benign_probe, timeout=0.02):
                        issues.append(
                            {
                                "severity": "warning",
                                "kind": "overbroad_regex",
                                "rule_id": r.id,
                                "message": f"정규식 '{r.id}'이(가) 짧은 일반 문자열('{benign_probe}')과 일치하여 과다 오탐을 유발할 수 있습니다.",
                            }
                        )
                        break
            except Exception as exc:
                issues.append(
                    {
                        "severity": "error",
                        "kind": "invalid_regex",
                        "rule_id": r.id,
                        "message": f"정규식 구문 또는 실행시간 오류: {exc}",
                    }
                )

    return issues


def diff_policies(before_rules: Sequence[RuleSpecV2], after_rules: Sequence[RuleSpecV2]) -> Dict[str, Any]:
    """Compute structured rule-by-rule diff between two policy versions."""
    before_map = {r.id: r.to_v2_dict() for r in before_rules}
    after_map = {r.id: r.to_v2_dict() for r in after_rules}

    added = [after_map[rid] for rid in after_map if rid not in before_map]
    removed = [before_map[rid] for rid in before_map if rid not in after_map]
    modified = []
    for rid in after_map:
        if rid in before_map and before_map[rid] != after_map[rid]:
            modified.append({"id": rid, "before": before_map[rid], "after": after_map[rid]})

    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "modified_count": len(modified),
        "added": added,
        "removed": removed,
        "modified": modified,
    }


def build_policy_bundle(
    policy_v2: PolicySpecV2,
    *,
    bundle_id: str,
    sources: Sequence[str],
    operator_settings: Optional[OperatorSettings] = None,
    ttl_hours: int = 24,
    signing_secret: Optional[bytes] = None,
    private_key=None,
    issuer: str = "toolbox",
    subject: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a credential-free, integrity-verified `MaskingPolicyBundleV1` for offline Agent CLI execution."""
    now = datetime.now(timezone.utc)
    issued_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    expires_at = (now + timedelta(hours=max(1, ttl_hours))).strftime("%Y-%m-%dT%H:%M:%SZ")
    op_cfg = operator_settings or OperatorSettings()

    v1_dict = compile_policy_v2_to_v1_dict(policy_v2, allow_compaction=True)
    v2_dict = {
        "version": "2.0",
        "policy_version": policy_v2.policy_version,
        "scope": policy_v2.scope,
        "enable_default_pii": policy_v2.enable_default_pii,
        "disabled_optional_pii_ids": list(policy_v2.disabled_optional_pii_ids),
        "enable_text_llm": policy_v2.enable_text_llm,
        "enable_vision_llm": policy_v2.enable_vision_llm,
        "enable_ner": policy_v2.enable_ner,
        "padding_px": policy_v2.padding_px,
        "sensitivity": policy_v2.sensitivity,
        "rules": [r.to_v2_dict() for r in policy_v2.rules],
    }
    mandatory_ids = sorted(
        set(MANDATORY_PII_RULE_IDS).union({r.id for r in policy_v2.rules if r.mandatory})
    )
    op_defaults = {
        "default_operator": op_cfg.default_operator,
        "category_operators": dict(op_cfg.category_operators),
        "date_granularity": op_cfg.date_granularity,
    }
    approval = None
    if private_key:
        approval = {
            "issuer": issuer,
            "subject": subject,
            "policy_sha256": hashlib.sha256(_canonical_json(v2_dict)).hexdigest(),
        }

    canonical_payload = json.dumps(
        {
            "schema_version": "policy-bundle/1.0",
            "bundle_id": bundle_id,
            "policy_version": policy_v2.policy_version,
            "issued_at": issued_at,
            "expires_at": expires_at,
            "mandatory_rule_ids": mandatory_ids,
            "operator_defaults": op_defaults,
            "policy_v1": v1_dict,
            "policy_v2": v2_dict,
            **({"sources": list(sources), "refresh_interval_seconds": 3600, "approval": approval} if private_key else {}),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    payload_sha = hashlib.sha256(canonical_payload).hexdigest()
    integrity: Dict[str, Any] = {
        "algorithm": "hmac-sha256" if signing_secret else "sha256",
        "payload_sha256": payload_sha,
    }
    if private_key:
        integrity.update(algorithm="ed25519", signature=private_key.sign(canonical_payload).hex())
    elif signing_secret:
        integrity["signature"] = hmac.new(signing_secret, canonical_payload, hashlib.sha256).hexdigest()

    return {
        "schema_version": "policy-bundle/1.0",
        "bundle_id": bundle_id,
        "policy_version": policy_v2.policy_version,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "refresh_interval_seconds": 3600,
        "sources": list(sources),
        "mandatory_rule_ids": mandatory_ids,
        "operator_defaults": op_defaults,
        "policy_v1": v1_dict,
        "policy_v2": v2_dict,
        "integrity": integrity,
        **({"approval": approval} if private_key else {}),
    }


def _canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_policy_bundle_integrity(
    bundle: Dict[str, Any],
    *,
    signing_secret: Optional[bytes] = None,
    check_expiry: bool = True,
    public_key=None,
    require_signature: bool = False,
    expected_issuer: str = "toolbox",
    expected_subject: Optional[str] = None,
) -> Tuple[bool, str]:
    """Verify SHA-256 / HMAC-SHA256 integrity and expiry of a `MaskingPolicyBundleV1`."""
    if not isinstance(bundle, dict) or bundle.get("schema_version") != "policy-bundle/1.0":
        return False, "unsupported_bundle_schema"

    integ = bundle.get("integrity")
    if not isinstance(integ, dict):
        return False, "invalid_integrity_metadata"
    signed = integ.get("algorithm") == "ed25519"
    if require_signature and not signed:
        return False, "trusted_signature_required"
    canonical_payload = json.dumps(
        {
            "schema_version": bundle.get("schema_version"),
            "bundle_id": bundle.get("bundle_id"),
            "policy_version": bundle.get("policy_version"),
            "issued_at": bundle.get("issued_at"),
            "expires_at": bundle.get("expires_at"),
            "mandatory_rule_ids": bundle.get("mandatory_rule_ids"),
            "operator_defaults": bundle.get("operator_defaults"),
            "policy_v1": bundle.get("policy_v1"),
            "policy_v2": bundle.get("policy_v2"),
            **({"sources": bundle.get("sources"), "refresh_interval_seconds": bundle.get("refresh_interval_seconds"),
                "approval": bundle.get("approval")} if signed else {}),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    expected_sha = hashlib.sha256(canonical_payload).hexdigest()
    if integ.get("payload_sha256") != expected_sha:
        return False, "bundle_sha256_mismatch"

    if signed:
        from cryptography.exceptions import InvalidSignature
        if public_key is None:
            return False, "trusted_key_required"
        try:
            public_key.verify(bytes.fromhex(integ.get("signature") or ""), canonical_payload)
        except (InvalidSignature, ValueError, TypeError):
            return False, "bundle_signature_invalid"
        approval = bundle.get("approval")
        if not isinstance(approval, dict) or approval.get("issuer") != expected_issuer:
            return False, "bundle_issuer_mismatch"
        if expected_subject is not None and approval.get("subject") != expected_subject:
            return False, "bundle_subject_mismatch"
        policy = bundle.get("policy_v2")
        if (not isinstance(policy, dict) or policy.get("policy_version") != bundle.get("policy_version")
                or approval.get("policy_sha256") != hashlib.sha256(_canonical_json(policy)).hexdigest()):
            return False, "bundle_policy_mismatch"
    elif signing_secret:
        sig = str(integ.get("signature") or "")
        expected_sig = hmac.new(signing_secret, canonical_payload, hashlib.sha256).hexdigest()
        if not sig or not hmac.compare_digest(sig, expected_sig):
            return False, "bundle_hmac_signature_invalid"

    if check_expiry:
        exp_str = str(bundle.get("expires_at") or "")
        try:
            exp_dt = datetime.strptime(exp_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > exp_dt:
                return False, "bundle_expired"
        except Exception:
            return False, "invalid_expires_at"

    return True, "ok"
