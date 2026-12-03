-- =============================================================================
-- Migration: 20261129_add_cyberchef_tool.sql
-- Purpose: Register `cyberchef` (CyberChef Studio + Recipe Publish) in `tool_registry`
-- Standard contract: tool_id, name, description, category, icon, route_path,
--                    status, sort_order, has_run_action
-- =============================================================================

INSERT INTO tool_registry
  (tool_id, name, description, category, icon, route_path, status, sort_order, has_run_action)
VALUES
  (
    'cyberchef',
    'CyberChef Studio + Recipe Publish',
    'GCHQ CyberChef 원본 데이터 변환 스튜디오 및 입력 원문을 제외한 안전 레시피 공유·실행 플랫폼',
    'encoding',
    '👨‍🍳',
    '/tools/cyberchef',
    'active',
    160,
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
WHERE tool_id = 'cyberchef';

-- =============================================================================
-- ROLLBACK PROCEDURE:
-- DELETE FROM tool_registry WHERE tool_id = 'cyberchef';
-- =============================================================================
