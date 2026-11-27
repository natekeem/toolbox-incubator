-- =============================================================================
-- Tool Box — 3 New Tools Integration Migration (MySQL 8.0+)
-- Targets: tool_registry, toolbox_recipes, toolbox_recipe_versions
-- Note: SafeShare is intentionally excluded per 2026-11 final specification.
-- =============================================================================

CREATE TABLE IF NOT EXISTS tool_registry (
  id INT AUTO_INCREMENT PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE,
  name VARCHAR(120) NOT NULL,
  category VARCHAR(64) NOT NULL,
  description VARCHAR(500) NOT NULL,
  route_path VARCHAR(160) NOT NULL,
  static_path VARCHAR(200) NULL,
  icon VARCHAR(32) NOT NULL DEFAULT '🔧',
  upstream_repo VARCHAR(255) NOT NULL,
  upstream_sha VARCHAR(64) NOT NULL,
  license_spdx VARCHAR(64) NOT NULL,
  data_boundary VARCHAR(120) NOT NULL,
  enabled TINYINT(1) NOT NULL DEFAULT 1,
  min_role VARCHAR(32) NOT NULL DEFAULT 'employee',
  sort_order INT NOT NULL DEFAULT 100,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT INTO tool_registry (
  slug, name, category, description, route_path, static_path, icon,
  upstream_repo, upstream_sha, license_spdx, data_boundary, enabled, min_role, sort_order
) VALUES
  (
    'pdf-write',
    'PDF Write (Folio)',
    'Document',
    '브라우저 로컬 PDF 편집·주석·서명·페이지 병합/추출·암호화 및 Noto Sans KR 한글 서브셋 저장 도구',
    '/tools/pdf-write',
    '/tool-integrations/pdf-write/',
    '📄',
    'https://github.com/doktorigi/folio',
    'b366581f27953a18b057a15d7c3fb028011e8eb6',
    'MIT + OFL-1.1',
    'Browser-only (서버 업로드 없음)',
    1,
    'employee',
    10
  ),
  (
    'cyberchef',
    'CyberChef Studio + Recipe Publish',
    'Data & Security',
    'GCHQ CyberChef 원본 데이터 변환 스튜디오 및 입력 원문을 제외한 사내 안전 레시피 공유·실행 플랫폼',
    '/tools/cyberchef',
    '/tool-integrations/cyberchef/',
    '🧪',
    'https://github.com/gchq/CyberChef',
    'f464d62c7c943cda9749a765932a7548ba9bfb16',
    'Apache-2.0',
    'Browser-local bake / 서버에는 레시피 JSON만 저장',
    1,
    'employee',
    20
  ),
  (
    'floating-drop',
    'Floating Drop',
    'Collaboration',
    '초대 룸 기반 떠다니는 파일 버블 UI + PairDrop WebRTC P2P 직접 전송 (요청별 승인·서버 파일 저장 없음)',
    '/tools/floating-drop',
    '/pairdrop/',
    '🪐',
    'https://github.com/schlagmichdoch/PairDrop',
    '372814cf19d13dcc77300b23f4ff9f638458bb42',
    'GPL-3.0-only',
    'WebRTC P2P 기본 (WS_FALLBACK 기본 OFF)',
    1,
    'employee',
    30
  )
ON DUPLICATE KEY UPDATE
  name = VALUES(name),
  description = VALUES(description),
  upstream_sha = VALUES(upstream_sha),
  license_spdx = VALUES(license_spdx),
  data_boundary = VALUES(data_boundary);

CREATE TABLE IF NOT EXISTS toolbox_recipes (
  id VARCHAR(36) PRIMARY KEY,
  title VARCHAR(150) NOT NULL,
  description TEXT NULL,
  category VARCHAR(64) NOT NULL DEFAULT 'General',
  author_id VARCHAR(128) NOT NULL,
  author_name VARCHAR(120) NOT NULL,
  author_dept VARCHAR(120) NOT NULL DEFAULT '',
  recipe_json JSON NOT NULL,
  status ENUM('draft', 'published', 'disabled') NOT NULL DEFAULT 'draft',
  visibility ENUM('owner', 'authenticated') NOT NULL DEFAULT 'authenticated',
  version INT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_recipes_status_vis (status, visibility),
  INDEX idx_recipes_author (author_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS toolbox_recipe_versions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  recipe_id VARCHAR(36) NOT NULL,
  version INT NOT NULL,
  title VARCHAR(150) NOT NULL,
  description TEXT NULL,
  category VARCHAR(64) NOT NULL DEFAULT 'General',
  recipe_json JSON NOT NULL,
  editor_id VARCHAR(128) NOT NULL,
  editor_name VARCHAR(120) NOT NULL,
  change_note VARCHAR(255) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_recipe_version (recipe_id, version),
  CONSTRAINT fk_recipe_versions_recipe FOREIGN KEY (recipe_id) REFERENCES toolbox_recipes(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- ROLLBACK PROCEDURE (run manually in reverse order if rolling back):
-- DROP TABLE IF EXISTS toolbox_recipe_versions;
-- DROP TABLE IF EXISTS toolbox_recipes;
-- DELETE FROM tool_registry WHERE slug IN ('pdf-write', 'cyberchef', 'floating-drop');
-- =============================================================================
