-- =============================================================================
-- Migration: 20261129_add_pdf_write_tool.sql
-- Purpose: Register `pdf-write` (PDF Write / Folio) in `tool_registry`
-- Standard contract: tool_id, name, description, category, icon, route_path,
--                    status, sort_order, has_run_action
-- =============================================================================

INSERT INTO tool_registry
  (tool_id, name, description, category, icon, route_path, status, sort_order, has_run_action)
VALUES
  (
    'pdf-write',
    'PDF Write (Folio)',
    '브라우저 로컬 PDF 편집·주석·서명·페이지 병합/추출·암호화 및 Noto Sans KR 한글 서브셋 저장 도구',
    'utility',
    '📄',
    '/tools/pdf-write',
    'active',
    150,
    0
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
WHERE tool_id = 'pdf-write';

-- =============================================================================
-- ROLLBACK PROCEDURE:
-- DELETE FROM tool_registry WHERE tool_id = 'pdf-write';
-- =============================================================================
