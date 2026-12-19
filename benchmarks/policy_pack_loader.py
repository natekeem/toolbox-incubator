"""Policy Pack Loader, Governance Validator, and Frozen `policy.schema.json` v1.0 Compiler.

Loads authoring-time Policy Packs (`policy_packs/<pack_id>/`) containing rich rule metadata
(`purpose`, `sensitivity_tier`, `context_conditions`, `known_exceptions`, `unit_tests`)
and compiles them cleanly into frozen `contracts/policy.schema.json` v1.0 `Policy` payloads
for any evaluation mode (`regex_only`, `regex_keyword`, `regex_keyword_context`, `full_hybrid_semantic`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Literal, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tool-box-ad") not in sys.path:
    sys.path.insert(0, str(ROOT / "tool-box-ad"))

from models.masking_policy import Policy, Rule  # noqa: E402
from services.masking_rules import BUILTINS, spans  # noqa: E402

EvalMode = Literal[
    "regex_only",
    "regex_keyword",
    "regex_keyword_context",
    "full_hybrid_semantic",
]

MODE_ALLOWED_RULE_TYPES: Dict[str, set[str]] = {
    "regex_only": {"regex"},
    "regex_keyword": {"regex", "keyword"},
    "regex_keyword_context": {"regex", "keyword", "context"},
    "full_hybrid_semantic": {"regex", "keyword", "context", "semantic"},
}

DEFAULT_PACK_DIR = ROOT / "policy_packs" / "semi_synthetic_enterprise_v1"

WIRE_RULE_KEYS = (
    "id",
    "type",
    "category",
    "values",
    "pattern",
    "instruction",
    "positive_examples",
    "negative_examples",
)


def load_policy_pack(pack_dir: Path = DEFAULT_PACK_DIR) -> Dict[str, Any]:
    """Load and validate a Policy Pack directory and all its domain rule modules."""
    manifest_path = pack_dir / "pack.manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Policy pack manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("synthetic_only") is not True:
        raise ValueError("Public repository policy packs must declare synthetic_only=true")
    if manifest.get("target_wire_schema_version") != "1.0":
        raise ValueError("Unsupported target_wire_schema_version (expected '1.0')")

    domains: List[Dict[str, Any]] = []
    all_authored_rules: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for rel_domain in manifest.get("domain_files") or []:
        d_path = pack_dir / rel_domain
        if not d_path.is_file():
            raise FileNotFoundError(f"Domain module missing: {d_path}")
        d_data = json.loads(d_path.read_text(encoding="utf-8"))
        if d_data.get("synthetic_only") is not True:
            raise ValueError(f"Domain module {d_path.name} must declare synthetic_only=true")
        domains.append(d_data)

        for raw_rule in d_data.get("rules") or []:
            rid = raw_rule.get("id", "")
            if rid in seen_ids:
                raise ValueError(f"Duplicate rule ID in policy pack: {rid}")
            seen_ids.add(rid)
            for req_meta in ("purpose", "context_conditions", "known_exceptions"):
                if not raw_rule.get(req_meta):
                    raise ValueError(f"Rule {rid} missing required governance metadata '{req_meta}'")
            # Validate wire compatibility of each authored rule immediately
            wire_dict = {k: raw_rule[k] for k in WIRE_RULE_KEYS if k in raw_rule}
            Rule.model_validate(wire_dict)
            all_authored_rules.append(raw_rule)

    max_budget = int(manifest.get("max_compiled_rules", 50))
    if len(all_authored_rules) > min(50, max_budget):
        raise ValueError(f"Pack rule count ({len(all_authored_rules)}) exceeds v1.0 schema limit (50)")

    smoke_path = pack_dir / "tests" / "pack_smoke_cases.json"
    smoke_cases = (
        json.loads(smoke_path.read_text(encoding="utf-8")).get("cases", [])
        if smoke_path.is_file()
        else []
    )

    return {
        "pack_dir": str(pack_dir),
        "manifest": manifest,
        "domains": domains,
        "authored_rules": all_authored_rules,
        "smoke_cases": smoke_cases,
    }


def compile_pack_to_v1_policy(pack: Dict[str, Any], mode: EvalMode = "full_hybrid_semantic") -> Policy:
    """Compile a loaded Policy Pack into a frozen `contracts/policy.schema.json` v1.0 `Policy`."""
    if mode not in MODE_ALLOWED_RULE_TYPES:
        raise ValueError(f"Unknown evaluation mode: {mode}")
    allowed_types = MODE_ALLOWED_RULE_TYPES[mode]

    compiled_rules: List[Rule] = []
    for raw_rule in pack["authored_rules"]:
        if raw_rule["type"] not in allowed_types:
            continue
        wire_dict = {k: raw_rule[k] for k in WIRE_RULE_KEYS if k in raw_rule}
        compiled_rules.append(Rule.model_validate(wire_dict))

    defaults = pack["manifest"].get("defaults") or {}
    enable_text_llm = bool(defaults.get("enable_text_llm", True)) and (mode == "full_hybrid_semantic")

    return Policy(
        version="1.0",
        rules=compiled_rules,
        enable_text_llm=enable_text_llm,
        enable_vision_llm=bool(defaults.get("enable_vision_llm", False)),
        padding_px=int(defaults.get("padding_px", 4)),
    )


def builtins_for_mode(mode: EvalMode) -> List[Rule]:
    """Filter `BUILTINS` according to the evaluation mode so deterministic modes never trigger semantic warnings."""
    allowed_types = MODE_ALLOWED_RULE_TYPES[mode]
    return [r for r in BUILTINS if r.type in allowed_types]


def verify_pack_deterministic_unit_tests(pack: Dict[str, Any]) -> Dict[str, Any]:
    """Run embedded `unit_tests` (`must_detect` / `must_ignore`) for all deterministic rules + pack smoke cases."""
    checked_rules = 0
    passed_assertions = 0
    failures: List[str] = []

    for raw_rule in pack["authored_rules"]:
        if raw_rule["type"] == "semantic":
            continue
        ut = raw_rule.get("unit_tests") or {}
        wire_rule = Rule.model_validate({k: raw_rule[k] for k in WIRE_RULE_KEYS if k in raw_rule})
        checked_rules += 1

        for sample in ut.get("must_detect") or []:
            hits = spans(sample, [wire_rule])
            if not hits:
                failures.append(f"{wire_rule.id} missed must_detect sample: {sample!r}")
            else:
                passed_assertions += 1

        for sample in ut.get("must_ignore") or []:
            hits = spans(sample, [wire_rule])
            if hits:
                failures.append(f"{wire_rule.id} falsely matched must_ignore sample: {sample!r}")
            else:
                passed_assertions += 1

    det_policy = compile_pack_to_v1_policy(pack, mode="regex_keyword_context")
    det_rules: Sequence[Rule] = builtins_for_mode("regex_keyword_context") + list(det_policy.rules)
    for sc in pack.get("smoke_cases") or []:
        hits = spans(sc["text"], det_rules)
        hit_cats = {cat for (_, _, _, cat) in hits}
        if sc["expect_sensitive"] and not hits:
            failures.append(f"Smoke case {sc['id']} expected hits, got none")
        elif not sc["expect_sensitive"] and hits:
            failures.append(f"Smoke case {sc['id']} expected 0 hits, got {hits}")
        else:
            for exp_cat in sc.get("expected_categories") or []:
                if exp_cat not in hit_cats:
                    failures.append(f"Smoke case {sc['id']} missing category {exp_cat} (got {sorted(hit_cats)})")
            passed_assertions += 1

    if failures:
        raise AssertionError("Policy Pack unit verification failed:\n" + "\n".join(failures))

    return {
        "pack_id": pack["manifest"]["pack_id"],
        "checked_deterministic_rules": checked_rules,
        "total_authored_rules": len(pack["authored_rules"]),
        "passed_assertions": passed_assertions,
    }
