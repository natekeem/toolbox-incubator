import React from 'react';

export default function MaskingSidebar({ collapsed, onToggle, children, footer, toggleTestId, className = '' }) {
  const label = collapsed ? '설정 패널 펼치기' : '설정 패널 접기';
  return <aside className={'tm-sidebar' + (collapsed ? ' tm-sidebar-collapsed' : '') + ' ' + className} aria-label="정책 및 실행 설정">
    <div className="tm-sidebar-top">
      {!collapsed && <strong>정책 · 탐지 설정</strong>}
      <button type="button" className="tb-btn tm-collapse-btn" data-testid={toggleTestId}
        aria-label={label} title={label} aria-expanded={!collapsed} onClick={onToggle}>
        {collapsed ? '▶' : '◀'}
      </button>
    </div>
    {!collapsed && <>
      <div className="tm-sidebar-scroll">{children}</div>
      <div className="tm-sidebar-footer">{footer}</div>
    </>}
  </aside>;
}
