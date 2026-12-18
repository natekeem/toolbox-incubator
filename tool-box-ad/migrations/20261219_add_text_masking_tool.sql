-- =============================================================================
-- Migration: 20261219_add_text_masking_tool.sql
-- Purpose: Register `text-masking` (AI Text Masking) in `tool_registry`
-- Standard contract: tool_id, name, description, category, icon, route_path,
--                    status, sort_order, has_run_action (NO is_active column)
-- =============================================================================

INSERT INTO tool_registry
  (tool_id, name, description, category, icon, route_path, status, sort_order, has_run_action)
VALUES
  (
    'text-masking',
    'AI Text Masking',
    'Regex·Keyword·Context·Semantic 하이브리드 보안 정책 기반 개인정보 및 기술정보 텍스트 마스킹·검토 도구',
    'security',
    '🔏',
    '/tools/text-masking',
    'active',
    190,
    1
  )
ON DUPLICATE KEY UPDATE
  name = VALUES(name),
  description = VALUES(description),
  category = VALUES(category),
  icon = VALUES(icon),
  route_path = VALUES(route_path),
  status = VALUES(status),
  sort_order = VALUES(sort_order),
  has_run_action = VALUES(has_run_action);

-- 적용 확인 SELECT
SELECT tool_id, name, category, icon, route_path, status, sort_order, has_run_action
FROM tool_registry
WHERE tool_id = 'text-masking';

-- =============================================================================
-- ROLLBACK PROCEDURE:
-- DELETE FROM tool_registry WHERE tool_id = 'text-masking';
-- =============================================================================
