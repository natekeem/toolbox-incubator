-- =============================================================================
-- Migration: 20261129_add_floating_drop_tool.sql
-- Purpose: Register `floating-drop` (Floating Drop / PairDrop P2P) in `tool_registry`
-- Standard contract: tool_id, name, description, category, icon, route_path,
--                    status, sort_order, has_run_action
-- =============================================================================

INSERT INTO tool_registry
  (tool_id, name, description, category, icon, route_path, status, sort_order, has_run_action)
VALUES
  (
    'floating-drop',
    'Floating Drop',
    '초대 룸 기반 떠다니는 파일 버블 UI + PairDrop WebRTC P2P 직접 전송 (요청별 승인·서버 파일 저장 없음)',
    'utility',
    '🪐',
    '/tools/floating-drop',
    'active',
    170,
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
WHERE tool_id = 'floating-drop';

-- =============================================================================
-- ROLLBACK PROCEDURE:
-- DELETE FROM tool_registry WHERE tool_id = 'floating-drop';
-- =============================================================================
