-- =============================================================================
-- Migration: 20261219_add_masking_policies.sql
-- Purpose: Create `toolbox_masking_policies` table for Shared Security Policy
--          (used by both Text Masking and Image Masking).
-- Security invariant: Stores policy rule definitions ONLY (conforming to
--                     policy.schema.json v1.0). Never stores user input text,
--                     OCR output, files, or masked artifacts.
-- =============================================================================

CREATE TABLE IF NOT EXISTS toolbox_masking_policies (
  id VARCHAR(40) PRIMARY KEY,
  owner_id VARCHAR(128) NOT NULL,
  owner_name VARCHAR(120) NOT NULL,
  owner_dept VARCHAR(120) NOT NULL DEFAULT '',
  title VARCHAR(150) NOT NULL,
  description TEXT NULL,
  preset_ids_json JSON NOT NULL,
  policy_json JSON NOT NULL,
  is_default TINYINT(1) NOT NULL DEFAULT 0,
  version INT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_masking_policies_owner (owner_id),
  INDEX idx_masking_policies_owner_default (owner_id, is_default)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 적용 확인 SELECT
SELECT COUNT(*) AS masking_policy_count FROM toolbox_masking_policies;

-- =============================================================================
-- ROLLBACK PROCEDURE:
-- DROP TABLE IF EXISTS toolbox_masking_policies;
-- =============================================================================
