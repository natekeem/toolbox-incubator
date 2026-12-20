import React, { useEffect, useRef } from 'react';

const edge = 25;
const clamp = value => Math.min(100 - edge, Math.max(edge, value));

export function ComparisonDivider() {
  function setSplit(handle, value) {
    const parent = handle.parentElement;
    const split = clamp(value);
    parent.style.setProperty('--sm-split', split + '%');
    handle.setAttribute('aria-valuenow', String(Math.round(split)));
  }
  function move(event) {
    const handle = event.currentTarget;
    const bounds = handle.parentElement.getBoundingClientRect();
    setSplit(handle, (event.clientX - bounds.left) * 100 / bounds.width);
  }

  return <div className="sm-comparison-divider" role="separator" aria-label="원본과 결과 너비 조절"
    aria-orientation="vertical" aria-valuemin={edge} aria-valuemax={100 - edge} aria-valuenow={50} tabIndex={0}
    onPointerDown={event => { if (event.button === 0) event.currentTarget.setPointerCapture(event.pointerId); }}
    onPointerMove={event => { if (event.currentTarget.hasPointerCapture(event.pointerId)) move(event); }}
    onDoubleClick={event => setSplit(event.currentTarget, 50)}
    onKeyDown={event => {
      const change = { ArrowLeft: -3, ArrowRight: 3 }[event.key];
      if (!change && !['Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const handle = event.currentTarget;
      setSplit(handle, event.key === 'Home' ? edge : event.key === 'End' ? 100 - edge
        : Number(handle.getAttribute('aria-valuenow')) + change);
    }} />;
}

export function WorkspaceGuide({ title, dialogRef, children, testId }) {
  return <dialog ref={dialogRef} className="sm-workspace-guide" aria-label={title} data-testid={testId}>
    <header className="tm-modal-header">
      <h2 className="tm-modal-title">{title}</h2>
      <form method="dialog"><button className="tb-btn">닫기</button></form>
    </header>
    <div className="tm-guide-body">{children}</div>
  </dialog>;
}

export function WorkspaceConfirm({ request, onDismiss }) {
  const dialogRef = useRef(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (request && !dialog.open) {
      dialog.returnValue = '';
      dialog.showModal();
    }
  }, [request]);

  return <dialog ref={dialogRef} className="sm-workspace-guide sm-workspace-confirm"
    aria-label={request?.title} onClose={event => {
      const accepted = event.currentTarget.returnValue === 'confirm';
      onDismiss();
      if (accepted) request?.onConfirm();
    }}>
    {request && <>
      <header className="tm-modal-header"><h2 className="tm-modal-title">{request.title}</h2></header>
      <p>{request.message}</p>
      <form method="dialog" className="sm-confirm-actions">
        <button value="cancel" className="tb-btn" autoFocus>취소</button>
        <button value="confirm" className="tb-btn tb-btn-primary">{request.confirmLabel}</button>
      </form>
    </>}
  </dialog>;
}
