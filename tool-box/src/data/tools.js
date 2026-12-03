// Target ToolBox fixed category registry (9 fixed categories — do not add custom categories)
// Tool list itself is loaded dynamically from `GET /api/tools` (tool_registry DB).

export const TOOL_CATEGORIES = [
  { id: 'text', label: 'Text' },
  { id: 'data', label: 'Data' },
  { id: 'encoding', label: 'Encoding' },
  { id: 'security', label: 'Security' },
  { id: 'image', label: 'Image' },
  { id: 'utility', label: 'Utility' },
  { id: 'focus', label: 'Focus' },
  { id: 'developer', label: 'Developer' },
  { id: 'integration', label: 'Integration' },
];

export const TOOL_CATEGORY_MAP = Object.fromEntries(
  TOOL_CATEGORIES.map((c) => [c.id, c.label])
);

export default TOOL_CATEGORIES;
