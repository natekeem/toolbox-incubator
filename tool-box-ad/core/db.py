"""Raw SQL database helpers (`execute_query`, `execute_insert`, `execute_update`).

DEV HARNESS NOTE:
- Local development uses SQLite (`TOOLBOX_SQLITE_PATH`) while mirroring the target
  ToolBox MySQL schema (`migrations/20261129_add_*.sql`).
- On porting to the target ToolBox, replace imports of `core.db` with the target
  ToolBox's MySQL `execute_query` / `execute_insert` / `execute_update` helpers.
- `tool_registry` strictly uses `tool_id`, `status` (`active`/`maintenance`/`inactive`),
  `has_run_action`, and NEVER uses `is_active`.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional, Sequence

from core.config import get_sqlite_path

_init_lock = threading.Lock()
_initialized_paths: set[str] = set()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SEED_TOOLS: List[Dict[str, Any]] = [
    {
        "tool_id": "image-masking",
        "name": "AI Image Masking",
        "description": "이미지의 민감 영역을 탐지하고 검토한 뒤 PNG로 저장합니다.",
        "category": "security",
        "icon": "🛡️",
        "route_path": "/tools/image-masking",
        "status": "active",
        "sort_order": 180,
        "has_run_action": 1,
    },
    {
        "tool_id": "pdf-write",
        "name": "PDF Write (Folio)",
        "description": "브라우저 로컬 PDF 편집·주석·서명·페이지 병합/추출·암호화 및 Noto Sans KR 한글 서브셋 저장 도구",
        "category": "utility",
        "icon": "📄",
        "route_path": "/tools/pdf-write",
        "status": "active",
        "sort_order": 150,
        "has_run_action": 0,
    },
    {
        "tool_id": "cyberchef",
        "name": "CyberChef Studio + Recipe Publish",
        "description": "GCHQ CyberChef 원본 데이터 변환 스튜디오 및 입력 원문을 제외한 안전 레시피 공유·실행 플랫폼",
        "category": "encoding",
        "icon": "👨‍🍳",
        "route_path": "/tools/cyberchef",
        "status": "active",
        "sort_order": 160,
        "has_run_action": 1,
    },
    {
        "tool_id": "floating-drop",
        "name": "Floating Drop",
        "description": "초대 룸 기반 떠다니는 파일 버블 UI + PairDrop WebRTC P2P 직접 전송 (요청별 승인·서버 파일 저장 없음)",
        "category": "utility",
        "icon": "🪐",
        "route_path": "/tools/floating-drop",
        "status": "active",
        "sort_order": 170,
        "has_run_action": 1,
    },
    {
        "tool_id": "text-masking",
        "name": "AI Text Masking",
        "description": "Regex·Keyword·Context·Semantic 하이브리드 보안 정책 기반 개인정보 및 기술정보 텍스트 마스킹·검토 도구",
        "category": "security",
        "icon": "🔏",
        "route_path": "/tools/text-masking",
        "status": "active",
        "sort_order": 190,
        "has_run_action": 1,
    },
]

SEED_RECIPES: List[Dict[str, Any]] = [
    {
        "id": "rec-demo-b64-json",
        "title": "Base64 디코딩 → JSON 정렬 (표준 로그 분석용)",
        "description": "Base64 인코딩 JSON 페이로드를 복원하고 들여쓰기 정렬합니다. 입력 데이터는 브라우저에서만 처리됩니다.",
        "category": "Log & Payload",
        "author_id": "admin",
        "author_name": "Admin User",
        "author_dept": "Platform Ops",
        "recipe_json": [
            {"op": "From Base64", "args": ["A-Za-z0-9+/=", True, False]},
            {"op": "JSON Beautify", "args": ["    ", False, True]},
        ],
        "status": "published",
        "visibility": "authenticated",
        "version": 1,
    }
]


def ensure_db_initialized() -> None:
    db_path = str(get_sqlite_path())
    if db_path in _initialized_paths:
        return
    with _init_lock:
        if db_path in _initialized_paths:
            return
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            reg_cols = {r[1] for r in conn.execute("PRAGMA table_info(tool_registry)").fetchall()}
            if reg_cols and "tool_id" not in reg_cols:
                conn.execute("DROP TABLE tool_registry;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tool_registry (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  tool_id TEXT NOT NULL UNIQUE,
                  name TEXT NOT NULL,
                  description TEXT NOT NULL,
                  category TEXT NOT NULL,
                  icon TEXT NOT NULL DEFAULT '🔧',
                  route_path TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','maintenance','inactive')),
                  sort_order INTEGER NOT NULL DEFAULT 100,
                  has_run_action INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS toolbox_recipes (
                  id TEXT PRIMARY KEY,
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  category TEXT NOT NULL DEFAULT 'General',
                  author_id TEXT NOT NULL,
                  author_name TEXT NOT NULL,
                  author_dept TEXT NOT NULL DEFAULT '',
                  recipe_json TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published','disabled')),
                  visibility TEXT NOT NULL DEFAULT 'authenticated' CHECK(visibility IN ('owner','authenticated')),
                  version INTEGER NOT NULL DEFAULT 1,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS toolbox_recipe_versions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  recipe_id TEXT NOT NULL,
                  version INTEGER NOT NULL,
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  category TEXT NOT NULL DEFAULT 'General',
                  recipe_json TEXT NOT NULL,
                  editor_id TEXT NOT NULL,
                  editor_name TEXT NOT NULL,
                  change_note TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  UNIQUE(recipe_id, version),
                  FOREIGN KEY(recipe_id) REFERENCES toolbox_recipes(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS toolbox_masking_policies (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  owner_dept TEXT NOT NULL DEFAULT '',
                  scope TEXT NOT NULL DEFAULT 'personal',
                  enabled INTEGER NOT NULL DEFAULT 1,
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  preset_ids_json TEXT NOT NULL DEFAULT '[]',
                  policy_json TEXT NOT NULL,
                  policy_v2_json TEXT NULL,
                  is_default INTEGER NOT NULL DEFAULT 0,
                  version INTEGER NOT NULL DEFAULT 1,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_masking_policies_owner ON toolbox_masking_policies(owner_id);

                CREATE TABLE IF NOT EXISTS toolbox_masking_policy_versions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  policy_id TEXT NOT NULL,
                  version INTEGER NOT NULL,
                  owner_id TEXT NOT NULL,
                  editor_id TEXT NOT NULL,
                  editor_name TEXT NOT NULL,
                  scope TEXT NOT NULL DEFAULT 'personal',
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  preset_ids_json TEXT NOT NULL DEFAULT '[]',
                  policy_json TEXT NOT NULL,
                  policy_v2_json TEXT NULL,
                  change_note TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  UNIQUE(policy_id, version)
                );

                CREATE TABLE IF NOT EXISTS toolbox_masking_feedback (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  owner_dept TEXT NOT NULL DEFAULT '',
                  scope TEXT NOT NULL DEFAULT 'personal',
                  feedback_type TEXT NOT NULL,
                  category TEXT NOT NULL,
                  related_rule_id TEXT NOT NULL DEFAULT '',
                  policy_id TEXT NOT NULL DEFAULT '',
                  policy_version TEXT NOT NULL DEFAULT '2.0.0',
                  detector_engine TEXT NOT NULL DEFAULT 'balanced',
                  generalized_shape TEXT NOT NULL DEFAULT '',
                  minimized_context_json TEXT NOT NULL DEFAULT '{}',
                  encrypted_example_blob TEXT NULL,
                  status TEXT NOT NULL DEFAULT 'recorded',
                  candidate_id TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  expires_at TEXT NULL
                );

                CREATE TABLE IF NOT EXISTS toolbox_masking_rule_candidates (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  target_scope TEXT NOT NULL DEFAULT 'personal',
                  target_policy_id TEXT NOT NULL DEFAULT '',
                  feedback_id TEXT NOT NULL DEFAULT '',
                  origin TEXT NOT NULL DEFAULT 'pattern_inference',
                  rule_v2_json TEXT NOT NULL,
                  rule_v1_json TEXT NULL,
                  test_report_json TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'pending',
                  applied_policy_version INTEGER NULL,
                  pre_apply_policy_version INTEGER NULL,
                  reviewer_id TEXT NOT NULL DEFAULT '',
                  review_note TEXT NOT NULL DEFAULT '',
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS toolbox_masking_recipes (
                  id TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  owner_name TEXT NOT NULL,
                  owner_dept TEXT NOT NULL DEFAULT '',
                  visibility TEXT NOT NULL DEFAULT 'owner',
                  title TEXT NOT NULL,
                  description TEXT NULL,
                  policy_id TEXT NOT NULL DEFAULT '',
                  policy_version TEXT NOT NULL DEFAULT '2.0.0',
                  preset_ids_json TEXT NOT NULL DEFAULT '[]',
                  input_format TEXT NOT NULL DEFAULT 'auto',
                  output_format TEXT NOT NULL DEFAULT 'same',
                  processing_mode TEXT NOT NULL DEFAULT 'balanced',
                  sensitivity INTEGER NOT NULL DEFAULT 65,
                  default_operator TEXT NOT NULL DEFAULT 'category_label',
                  category_operators_json TEXT NOT NULL DEFAULT '{}',
                  column_mapping_json TEXT NOT NULL DEFAULT '{}',
                  column_operators_json TEXT NOT NULL DEFAULT '{}',
                  drop_columns_json TEXT NOT NULL DEFAULT '[]',
                  pseudonym_scope TEXT NOT NULL DEFAULT 'document',
                  verify_conditions_json TEXT NOT NULL DEFAULT '{}',
                  version INTEGER NOT NULL DEFAULT 1,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                """
            )
            now = utc_now_iso()
            for tool in SEED_TOOLS:
                conn.execute(
                    """
                    INSERT INTO tool_registry (
                      tool_id, name, description, category, icon, route_path,
                      status, sort_order, has_run_action, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(tool_id) DO UPDATE SET
                      name = excluded.name,
                      description = excluded.description,
                      category = excluded.category,
                      icon = excluded.icon,
                      route_path = excluded.route_path,
                      sort_order = excluded.sort_order,
                      has_run_action = excluded.has_run_action
                    """,
                    (
                        tool["tool_id"],
                        tool["name"],
                        tool["description"],
                        tool["category"],
                        tool["icon"],
                        tool["route_path"],
                        tool["status"],
                        tool["sort_order"],
                        tool["has_run_action"],
                        now,
                        now,
                    ),
                )
            for rec in SEED_RECIPES:
                cur = conn.execute("SELECT 1 FROM toolbox_recipes WHERE id = ?", (rec["id"],)).fetchone()
                if not cur:
                    raw_json = json.dumps(rec["recipe_json"], ensure_ascii=False)
                    conn.execute(
                        """
                        INSERT INTO toolbox_recipes (
                          id, title, description, category, author_id, author_name, author_dept,
                          recipe_json, status, visibility, version, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rec["id"],
                            rec["title"],
                            rec["description"],
                            rec["category"],
                            rec["author_id"],
                            rec["author_name"],
                            rec["author_dept"],
                            raw_json,
                            rec["status"],
                            rec["visibility"],
                            rec["version"],
                            now,
                            now,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO toolbox_recipe_versions (
                          recipe_id, version, title, description, category, recipe_json,
                          editor_id, editor_name, change_note, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rec["id"],
                            rec["version"],
                            rec["title"],
                            rec["description"],
                            rec["category"],
                            raw_json,
                            rec["author_id"],
                            rec["author_name"],
                            "초기 표준 예제 레시피 등록",
                            now,
                        ),
                    )
            conn.commit()
            _initialized_paths.add(db_path)
        finally:
            conn.close()


@contextmanager
def _get_connection() -> Iterator[sqlite3.Connection]:
    ensure_db_initialized()
    conn = sqlite3.connect(str(get_sqlite_path()))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def execute_query(sql: str, params: Optional[Sequence[Any]] = None) -> List[Dict[str, Any]]:
    """Run a SELECT statement and return rows as dicts."""
    with _get_connection() as conn:
        rows = conn.execute(sql, tuple(params or ())).fetchall()
    return [dict(r) for r in rows]


def execute_insert(sql: str, params: Optional[Sequence[Any]] = None) -> int:
    """Run an INSERT statement and return lastrowid."""
    with _get_connection() as conn:
        cur = conn.execute(sql, tuple(params or ()))
        return int(cur.lastrowid or 0)


def execute_update(sql: str, params: Optional[Sequence[Any]] = None) -> int:
    """Run an UPDATE or DELETE statement and return affected row count."""
    with _get_connection() as conn:
        cur = conn.execute(sql, tuple(params or ()))
        return int(cur.rowcount or 0)
