import React, { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../auth/AuthContext';

export default function PdfWriteFeature() {
  const { theme } = useAuth();
  const iframeRef = useRef(null);
  const [loaded, setLoaded] = useState(false);

  // Sync Tool Box light/dark theme to embedded Folio editor without reloading the PDF document
  useEffect(() => {
    const win = iframeRef.current?.contentWindow;
    if (win && loaded) {
      win.postMessage({ type: 'toolbox:theme', theme }, window.location.origin);
    }
  }, [theme, loaded]);

  // Freeze initial iframe URL so toggling Dark/Light theme updates via postMessage without reloading open PDFs
  const initialSrcRef = useRef(`/tool-integrations/pdf-write/index.html?v=20261128b&embed=1&theme=${encodeURIComponent(theme)}`);

  return (
    <div className="tb-main-full">
      <div className="tb-subbar" role="region" aria-label="PDF Write 안내 및 보안 경계">
        <div className="tb-subbar-info">
          <span className="tb-badge ok">로컬 브라우저 전용 (서버 업로드 0)</span>
          <span>
            <strong>PDF Write (Folio)</strong> · 한글 추가/편집 시 <strong>Noto Sans KR (SIL OFL 1.1)</strong> 서브셋이 자동 임베딩됩니다.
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
        src={initialSrcRef.current}
        className="tb-iframe-stage"
        onLoad={() => {
          setLoaded(true);
          iframeRef.current?.contentWindow?.postMessage(
            { type: 'toolbox:theme', theme },
            window.location.origin
          );
        }}
      />
    </div>
  );
}
