-- Apply after 20261220_add_phase3_policy_learning_recipes.sql.
CREATE TABLE IF NOT EXISTS toolbox_masking_share_requests (
  id VARCHAR(64) PRIMARY KEY,
  owner_id VARCHAR(128) NOT NULL,
  source_id VARCHAR(64) NOT NULL,
  source_version INT NOT NULL,
  title VARCHAR(150) NOT NULL,
  status VARCHAR(24) NOT NULL DEFAULT 'pending',
  published_id VARCHAR(64) NULL,
  reviewer_id VARCHAR(128) NULL,
  created_at VARCHAR(40) NOT NULL,
  reviewed_at VARCHAR(40) NULL,
  UNIQUE KEY uq_masking_share_source_version (source_id, source_version),
  INDEX idx_masking_share_owner (owner_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
