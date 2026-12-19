-- Phase 3 Migration: Policy Version History, Adaptive Learning Feedback/Candidates, and Masking Recipes
-- Target: MySQL 8.0+ (mirrored in SQLite DEV HARNESS via core/db.py & masking_policy_service.py)

ALTER TABLE toolbox_masking_policies
  ADD COLUMN scope VARCHAR(32) NOT NULL DEFAULT 'personal',
  ADD COLUMN enabled TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN policy_v2_json JSON NULL;

CREATE TABLE IF NOT EXISTS toolbox_masking_policy_versions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  policy_id VARCHAR(64) NOT NULL,
  version INT NOT NULL,
  owner_id VARCHAR(64) NOT NULL,
  editor_id VARCHAR(64) NOT NULL,
  editor_name VARCHAR(120) NOT NULL,
  scope VARCHAR(32) NOT NULL DEFAULT 'personal',
  title VARCHAR(150) NOT NULL,
  description TEXT NULL,
  preset_ids_json JSON NOT NULL,
  policy_json JSON NOT NULL,
  policy_v2_json JSON NULL,
  change_note VARCHAR(500) NOT NULL DEFAULT '',
  created_at VARCHAR(32) NOT NULL,
  UNIQUE KEY uq_masking_policy_ver (policy_id, version),
  INDEX idx_masking_policy_ver_pid (policy_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS toolbox_masking_feedback (
  id VARCHAR(64) PRIMARY KEY,
  owner_id VARCHAR(64) NOT NULL,
  owner_name VARCHAR(120) NOT NULL,
  owner_dept VARCHAR(120) NOT NULL DEFAULT '',
  scope VARCHAR(32) NOT NULL DEFAULT 'personal',
  feedback_type VARCHAR(48) NOT NULL,
  category VARCHAR(80) NOT NULL,
  related_rule_id VARCHAR(80) NOT NULL DEFAULT '',
  policy_id VARCHAR(64) NOT NULL DEFAULT '',
  policy_version VARCHAR(40) NOT NULL DEFAULT '2.0.0',
  detector_engine VARCHAR(40) NOT NULL DEFAULT 'fast',
  generalized_shape VARCHAR(255) NOT NULL DEFAULT '',
  minimized_context_json JSON NOT NULL,
  encrypted_example_blob TEXT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'recorded',
  candidate_id VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(32) NOT NULL,
  expires_at VARCHAR(32) NULL,
  INDEX idx_masking_feedback_owner (owner_id),
  INDEX idx_masking_feedback_shape (category, generalized_shape)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS toolbox_masking_rule_candidates (
  id VARCHAR(64) PRIMARY KEY,
  owner_id VARCHAR(64) NOT NULL,
  owner_name VARCHAR(120) NOT NULL,
  target_scope VARCHAR(32) NOT NULL DEFAULT 'personal',
  target_policy_id VARCHAR(64) NOT NULL DEFAULT '',
  feedback_id VARCHAR(64) NOT NULL DEFAULT '',
  origin VARCHAR(48) NOT NULL DEFAULT 'pattern_inference',
  rule_v2_json JSON NOT NULL,
  rule_v1_json JSON NULL,
  test_report_json JSON NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'pending',
  applied_policy_version INT NULL,
  pre_apply_policy_version INT NULL,
  reviewer_id VARCHAR(64) NOT NULL DEFAULT '',
  review_note VARCHAR(500) NOT NULL DEFAULT '',
  created_at VARCHAR(32) NOT NULL,
  updated_at VARCHAR(32) NOT NULL,
  INDEX idx_masking_candidates_owner (owner_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS toolbox_masking_recipes (
  id VARCHAR(64) PRIMARY KEY,
  owner_id VARCHAR(64) NOT NULL,
  owner_name VARCHAR(120) NOT NULL,
  owner_dept VARCHAR(120) NOT NULL DEFAULT '',
  visibility VARCHAR(32) NOT NULL DEFAULT 'owner',
  title VARCHAR(150) NOT NULL,
  description TEXT NULL,
  policy_id VARCHAR(64) NOT NULL DEFAULT '',
  policy_version VARCHAR(40) NOT NULL DEFAULT '2.0.0',
  preset_ids_json JSON NOT NULL,
  input_format VARCHAR(32) NOT NULL DEFAULT 'auto',
  output_format VARCHAR(32) NOT NULL DEFAULT 'same',
  processing_mode VARCHAR(32) NOT NULL DEFAULT 'balanced',
  sensitivity INT NOT NULL DEFAULT 65,
  default_operator VARCHAR(32) NOT NULL DEFAULT 'category_label',
  category_operators_json JSON NOT NULL,
  column_mapping_json JSON NOT NULL,
  column_operators_json JSON NOT NULL,
  drop_columns_json JSON NOT NULL,
  pseudonym_scope VARCHAR(32) NOT NULL DEFAULT 'document',
  verify_conditions_json JSON NOT NULL,
  version INT NOT NULL DEFAULT 1,
  created_at VARCHAR(32) NOT NULL,
  updated_at VARCHAR(32) NOT NULL,
  INDEX idx_masking_recipes_owner (owner_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
