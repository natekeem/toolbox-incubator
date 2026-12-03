import React, { useRef } from 'react';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import './PdfWrite.css';

const TOOL_ID = 'pdf-write';
const FOLIO_IFRAME_SRC = '/tool-integrations/pdf-write/index.html?v=20261129&embed=1&theme=light';

export default function PdfWrite() {
  useToolEvent(TOOL_ID);
  const iframeRef = useRef(null);

  return (
    <ToolLayout
      title="PDF Write"
      description="브라우저 로컬 PDF 편집·주석·서명 및 Noto Sans KR 한글 서브셋 저장 도구"
      toolId={TOOL_ID}
      superWide
    >
      <div className="tool-pdf-write-root">
        <div className="tb-subbar" role="region" aria-label="PDF Write 안내 및 보안 경계">
          <div className="tb-subbar-info">
            <span className="tb-badge ok">로컬 브라우저 전용 (서버 업로드 0)</span>
            <span>
              <strong>PDF Write (Folio)</strong> · 문구 수정 시 PDF에 포함된 서체를 우선 사용하고, 빠진 글자는 대체 서체로 채웁니다.
            </span>
          </div>
          <div className="tb-subbar-info">
            <span className="tb-badge warn" title="시각적 덮어쓰기와 실제 데이터 삭제 구분 안내">
              ⚠️ 보안 유의: Whiteout(흰색 가림) 및 Edit text 덮어쓰기는 원본 문자열을 삭제하지 않습니다. 기밀 제거는 반드시 Redact(영구 마스킹)를 사용하세요.
            </span>
          </div>
        </div>

        <iframe
          ref={iframeRef}
          title="PDF Write (Folio Editor)"
          src={FOLIO_IFRAME_SRC}
          className="tb-iframe-stage tool-pdf-write-frame"
          onLoad={() => {
            iframeRef.current?.contentWindow?.postMessage(
              { type: 'toolbox:theme', theme: 'light' },
              window.location.origin
            );
          }}
        />
      </div>
    </ToolLayout>
  );
}
