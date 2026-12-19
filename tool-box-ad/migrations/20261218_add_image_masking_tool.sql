INSERT INTO tool_registry
  (tool_id, name, description, category, icon, route_path, status, sort_order, has_run_action)
VALUES
  ('image-masking', 'AI Image Masking', '이미지 민감 영역 검토 및 마스킹', 'security', '🛡️', '/tools/image-masking', 'active', 180, 1)
ON DUPLICATE KEY UPDATE
  name = VALUES(name), description = VALUES(description), category = VALUES(category),
  icon = VALUES(icon), route_path = VALUES(route_path),
  sort_order = VALUES(sort_order), has_run_action = VALUES(has_run_action);
