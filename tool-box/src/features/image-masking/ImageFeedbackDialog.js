import React, { useEffect, useId, useRef, useState } from 'react';
import { WorkspaceDialog } from '../masking-policy/WorkspaceControls';

const reasonLabels = {
  missed: '마스킹 누락', false_positive: '잘못 가린 영역', resized: '영역 크기 오류',
  layout: '영역 위치 오류', ocr_error: '글자 인식 오류',
};

export default function ImageFeedbackDialog({ target, send, onDismiss }) {
  const dialog = useRef(null);
  const formId = useId();
  const reasons = target.kind === 'ocr' ? ['missed', 'ocr_error', 'layout']
    : ['false_positive', 'resized', 'layout', 'ocr_error', 'missed'];
  const [reason, setReason] = useState(target.kind === 'manual' ? 'missed' : reasons[0]);
  const [pattern, setPattern] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const modal = dialog.current;
    modal.addEventListener('close', onDismiss);
    if (!modal.open) modal.showModal();
    return () => modal.removeEventListener('close', onDismiss);
  }, [onDismiss]);

  async function submit(event) {
    event.preventDefault();
    setSending(true);
    setError('');
    try {
      await send(reason, pattern);
      dialog.current?.close();
    } catch (issue) {
      setError(issue.message || '피드백을 보내지 못했습니다.');
      setSending(false);
    }
  }

  return <WorkspaceDialog title="영역 피드백" dialogRef={dialog}
    footer={<button className="tb-btn tb-btn-primary" type="submit" form={formId} disabled={sending}>
      {sending ? '보내는 중…' : '피드백 보내기'}
    </button>}>
    <p className="im-feedback-target">{target.name}</p>
    <form id={formId} className="im-feedback-form" onSubmit={submit}>
      <label>문제 유형
        <select className="tm-full-select" value={reason} onChange={event => setReason(event.target.value)} disabled={sending}>
          {reasons.map(id => <option value={id} key={id}>{reasonLabels[id]}</option>)}
        </select>
      </label>
      <label>값의 형식 (선택)
        <select className="tm-full-select" value={pattern} onChange={event => setPattern(event.target.value)} disabled={sending}>
          <option value="">지정 안 함</option>
          <option value="reference_code">영문 코드와 번호</option>
          <option value="account">계좌번호 형식</option>
        </select>
      </label>
      <small>선택한 위치와 문제 유형을 보냅니다. 이미지와 인식된 글자는 저장하지 않습니다.</small>
      {error && <p role="alert">{error}</p>}
    </form>
  </WorkspaceDialog>;
}
