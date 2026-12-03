"""Database persistence layer for Tool Box (`tool_registry`, `toolbox_recipes`, `toolbox_recipe_versions`).

Uses SQLite in local verification (`TOOLBOX_SQLITE_PATH`) while preserving full schema
and query parity with MySQL 8.0 (`migrations/001_toolbox_three_tools.sql`).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / ".local-runtime" / "toolbox.sqlite"

_init_lock = threading.Lock()
_initialized_paths: set[str] = set()


def get_db_path() -> Path:
    raw = os.environ.get("TOOLBOX_SQLITE_PATH")
    p = Path(raw) if raw else DEFAULT_DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SEED_TOOLS: List[Dict[str, Any]] = [
    {
        "slug": "pdf-write",
        "name": "PDF Write (Folio)",
        "category": "Document",
        "description": "브라우저 로컬 PDF 편집·주석·서명·페이지 병합/추출·암호화 및 Noto Sans KR 한글 서브셋 저장 도구",
        "route_path": "/tools/pdf-write",
        "static_path": "/tool-integrations/pdf-write/",
        "icon": "📄",
        "upstream_repo": "https://github.com/doktorigi/folio",
        "upstream_sha": "b366581f27953a18b057a15d7c3fb028011e8eb6",
        "license_spdx": "MIT + OFL-1.1",
        "data_boundary": "Browser-only (서버 업로드 없음)",
        "enabled": 1,
        "min_role": "employee",
        "sort_order": 10,
    },
    {
        "slug": "cyberchef",
        "name": "CyberChef Studio + Recipe Publish",
        "category": "Data & Security",
        "description": "GCHQ CyberChef 원본 데이터 변환 스튜디오 및 입력 원문을 제외한 사내 안전 레시피 공유·실행 플랫폼",
        "route_path": "/tools/cyberchef",
        "static_path": "/tool-integrations/cyberchef/",
        "icon": "👨‍🍳",
        "upstream_repo": "https://github.com/gchq/CyberChef",
        "upstream_sha": "f464d62c7c943cda9749a765932a7548ba9bfb16",
        "license_spdx": "Apache-2.0",
        "data_boundary": "Browser-local bake / 서버에는 레시피 JSON만 저장",
        "enabled": 1,
        "min_role": "employee",
        "sort_order": 20,
    },
    {
        "slug": "floating-drop",
        "name": "Floating Drop",
        "category": "Collaboration",
        "description": "초대 룸 기반 떠다니는 파일 버블 UI + PairDrop WebRTC P2P 직접 전송 (요청별 승인·서버 파일 저장 없음)",
        "route_path": "/tools/floating-drop",
        "static_path": "/pairdrop/",
        "icon": "🪐",
        "upstream_repo": "https://github.com/schlagmichdoch/PairDrop",
        "upstream_sha": "372814cf19d13dcc77300b23f4ff9f638458bb42",
        "license_spdx": "GPL-3.0-only",
        "data_boundary": "WebRTC P2P 기본 (WS_FALLBACK 기본 OFF)",
        "enabled": 1,
        "min_role": "employee",
        "sort_order": 30,
    },
]

SEED_RECIPES: List[Dict[str, Any]] = [
    {
        "id": "rec-demo-b64-json",
        "title": "Base64 디코딩 → JSON 정렬 (표준 로그 분석용)",
        "description": "사내 API 게이트웨이의 Base64 인코딩 JSON 페이로드를 복원하고 들여쓰기 정렬합니다. 입력 데이터는 브라우저에서만 처리됩니다.",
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
    db_path = str(get_db_path())
    if db_path in _initialized_paths:
        return
    with _init_lock:
        if db_path in _initialized_paths:
            return
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tool_registry (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  slug TEXT NOT NULL UNIQUE,
                  name TEXT NOT NULL,
                  category TEXT NOT NULL,
                  description TEXT NOT NULL,
                  route_path TEXT NOT NULL,
                  static_path TEXT NULL,
                  icon TEXT NOT NULL DEFAULT '🔧',
                  upstream_repo TEXT NOT NULL,
                  upstream_sha TEXT NOT NULL,
                  license_spdx TEXT NOT NULL,
                  data_boundary TEXT NOT NULL,
                  enabled INTEGER NOT NULL DEFAULT 1,
                  min_role TEXT NOT NULL DEFAULT 'employee',
                  sort_order INTEGER NOT NULL DEFAULT 100,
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
                """
            )
            now = utc_now_iso()
            for tool in SEED_TOOLS:
                conn.execute(
                    """
                    INSERT INTO tool_registry (
                      slug, name, category, description, route_path, static_path, icon,
                      upstream_repo, upstream_sha, license_spdx, data_boundary,
                      enabled, min_role, sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(slug) DO UPDATE SET
                      icon = excluded.icon,
                      upstream_sha = excluded.upstream_sha,
                      license_spdx = excluded.license_spdx,
                      data_boundary = excluded.data_boundary
                    """,
                    (
                        tool["slug"],
                        tool["name"],
                        tool["category"],
                        tool["description"],
                        tool["route_path"],
                        tool["static_path"],
                        tool["icon"],
                        tool["upstream_repo"],
                        tool["upstream_sha"],
                        tool["license_spdx"],
                        tool["data_boundary"],
                        tool["enabled"],
                        tool["min_role"],
                        tool["sort_order"],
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
def get_db() -> Iterator[sqlite3.Connection]:
    ensure_db_initialized()
    conn = sqlite3.connect(str(get_db_path()))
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
