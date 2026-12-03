// DEV HARNESS STUB — 이식 시 실제 ToolLayout으로 교체 (import 경로 동일 유지)
import React from 'react';

export default function ToolLayout({
  title,
  description,
  wide = false,
  superWide = false,
  toolId,
  children,
}) {
  const layoutClass = superWide
    ? 'tool-layout tool-layout-super-wide'
    : wide
    ? 'tool-layout tool-layout-wide'
    : 'tool-layout';

  return (
    <main className={layoutClass} data-tool-id={toolId || ''}>
      {!superWide && (title || description) && (
        <div className="tool-layout-header">
          {title && <h1 className="tool-layout-title">{title}</h1>}
          {description && <p className="tool-layout-desc">{description}</p>}
        </div>
      )}
      <div className="tool-layout-body">{children}</div>
    </main>
  );
}
