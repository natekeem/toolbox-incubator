-- =============================================================================
-- Migration: 20261129_add_recipe_publish.sql
-- Purpose: Create `toolbox_recipes` and `toolbox_recipe_versions` tables
--          for CyberChef Recipe Publish (stores recipe JSON only, never raw input)
-- =============================================================================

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
-- OPTIONAL SEED SECTION (Sample Recipe — sanitized placeholder persona)
-- =============================================================================
INSERT IGNORE INTO toolbox_recipes (
  id, title, description, category, author_id, author_name, author_dept,
  recipe_json, status, visibility, version
) VALUES (
  'rec-demo-b64-json',
  'Base64 디코딩 → JSON 정렬 (표준 로그 분석용)',
  'Base64 인코딩 JSON 페이로드를 복원하고 들여쓰기 정렬합니다. 입력 데이터는 브라우저에서만 처리됩니다.',
  'Log & Payload',
  'admin',
  'Admin User',
  'Platform Ops',
  '[{"op":"From Base64","args":["A-Za-z0-9+/=",true,false]},{"op":"JSON Beautify","args":["    ",false,true]}]',
  'published',
  'authenticated',
  1
);

INSERT IGNORE INTO toolbox_recipe_versions (
  recipe_id, version, title, description, category, recipe_json,
  editor_id, editor_name, change_note
) VALUES (
  'rec-demo-b64-json',
  1,
  'Base64 디코딩 → JSON 정렬 (표준 로그 분석용)',
  'Base64 인코딩 JSON 페이로드를 복원하고 들여쓰기 정렬합니다. 입력 데이터는 브라우저에서만 처리됩니다.',
  'Log & Payload',
  '[{"op":"From Base64","args":["A-Za-z0-9+/=",true,false]},{"op":"JSON Beautify","args":["    ",false,true]}]',
  'admin',
  'Admin User',
  '초기 표준 예제 레시피 등록'
);

-- 적용 확인 SELECT
SELECT COUNT(*) AS recipe_count FROM toolbox_recipes;
SELECT id, title, status, visibility, version FROM toolbox_recipes WHERE id = 'rec-demo-b64-json';

-- =============================================================================
-- ROLLBACK PROCEDURE (run in reverse dependency order):
-- DROP TABLE IF EXISTS toolbox_recipe_versions;
-- DROP TABLE IF EXISTS toolbox_recipes;
-- =============================================================================
