import React, { useRef } from 'react';

export default function PolicyDetails({ policy, rules, catalog, mandatory }) {
  const dialog = useRef(null);
  const name = policy.title || policy.name;
  const direct = rules || policy.rules_v2 || policy.value?.rules || [];
  const inherited = (policy.preset_ids || []).flatMap(id =>
    catalog?.presets?.find(preset => preset.id === id)?.rules_v2 || []);
  const entries = [...new Map([...inherited, ...direct].map(rule => [rule.id, rule])).values()];
  return <>
    <button type="button" className="sm-detail" aria-label={name + ' 상세 정보'}
      onClick={event => { event.preventDefault(); dialog.current.showModal(); }}>상세</button>
    <dialog ref={dialog} className="sm-policy-dialog">
      <h2>{name}</h2>
      {policy.description && <p>{policy.description}</p>}
      <p>공통 · 텍스트 및 이미지 OCR · {mandatory ? '전사 필수' : '선택'} · {policy.version ? '버전 ' + policy.version : policy.value?.version || '카탈로그 기본'}</p>
      {entries.length > 0 && <p>탐지 방식 {Array.from(new Set(entries.map(rule => rule.type))).join(', ')}{entries.some(rule => rule.type === 'semantic') && ' · 의미 분류에 문자 AI 모델 필요'}</p>}
      <ul>{entries.map(rule => <li key={rule.id}>
        <strong>{rule.category}</strong> · {rule.id}{rule.mandatory && ' · 필수'}
        <details><summary>규칙 정보</summary>
          {rule.pattern && <code>{rule.pattern}</code>}
          {rule.instruction && <p>{rule.instruction}</p>}
          {!!rule.values?.length && <p>{rule.values.join(', ')}</p>}
          {policy.id?.startsWith('preset.') && !!rule.positive_examples?.length && <p>합성 양성 예 {rule.positive_examples.join(', ')}</p>}
          {policy.id?.startsWith('preset.') && !!rule.negative_examples?.length && <p>합성 제외 예 {rule.negative_examples.join(', ')}</p>}
        </details>
      </li>)}</ul>
      <p>합성 마스킹 표시 예 · 탐지된 값 → [MASKED]</p>
      <form method="dialog"><button className="tb-btn" type="submit">닫기</button></form>
    </dialog>
  </>;
}
