import React, { useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

const sources = {
  pii_recognizer: '개인정보 인식', rule: '규칙', layout: '문서 배치',
  text_llm: '문자 AI', vision_llm: '이미지 AI', code: '코드 인식', ner: '개체명 인식',
};

export default function ImageRegionTooltip({ region, anchor, name, policyNames, groupNames }) {
  const panel = useRef(null);
  const [position, setPosition] = useState(null);
  useLayoutEffect(() => {
    function place() {
      const box = panel.current.getBoundingClientRect();
      const edge = 8;
      const left = Math.max(edge, Math.min(anchor.left, window.innerWidth - box.width - edge));
      const above = anchor.top - box.height - edge;
      setPosition({ left, top: Math.max(edge, above) });
    }
    place();
    window.addEventListener('resize', place);
    return () => window.removeEventListener('resize', place);
  }, [anchor]);

  const isOcr = region.confidence != null;
  return createPortal(<div ref={panel} role="tooltip" className="im-region-tip"
    style={position || { visibility: 'hidden' }}>
    <header>
      <strong>{name}</strong>
      {!isOcr && <span>{region.mandatory ? '필수 마스킹' : region.applied === false ? '적용 해제' : '마스킹'}</span>}
    </header>
    <dl>
      {isOcr ? <>
        {region.text && <><dt>OCR 인식값</dt><dd>{region.text}</dd></>}
        <dt>OCR 인식 점수</dt><dd>{Math.round(region.confidence * 100)}%</dd>
      </> : <>
        {!!policyNames.length && <><dt>탐지 정책</dt><dd>{policyNames.join(' · ')}</dd></>}
        <dt>탐지 방식</dt><dd>{region.sources?.map(source => sources[source] || source).join(' · ') || '수동 지정'}</dd>
        {region.confidence_score != null && <><dt>탐지 점수</dt><dd>{Math.round(region.confidence_score * 100)}%</dd></>}
      </>}
      {!!groupNames.length && <><dt>탐지 정책 그룹</dt><dd>{groupNames.join(' · ')}</dd></>}
      <dt>이미지 좌표</dt><dd>{region.bbox.join(', ')}</dd>
    </dl>
  </div>, document.body);
}
