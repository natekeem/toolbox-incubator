import React, { useRef } from 'react';
import { CATEGORY_KO_NAMES } from '../text-masking/textMaskingUtils';

export function PolicyRuleList({ policy, rules, catalog }) {
  const direct = rules || policy.rules_v2 || policy.value?.rules || [];
  const inherited = (policy.preset_ids || []).flatMap(id =>
    catalog?.presets?.find(preset => preset.id === id)?.rules_v2 || []);
  const entries = [...new Map([...inherited, ...direct].map(rule => [rule.id || rule.rule_id, rule])).values()];
  return <>
      {entries.length > 0 && <p>탐지 방식 {Array.from(new Set(entries.map(rule => rule.type))).join(', ')}{entries.some(rule => rule.type === 'semantic') && ' · 의미 분류에 문자 AI 모델 필요'}</p>}
      <ul className="sm-rule-list">{entries.map(rule => <li key={rule.id || rule.rule_id}>
        <details><summary>
          <strong>{CATEGORY_KO_NAMES[rule.category] || rule.category || rule.title}</strong>
          {rule.type && <span>{rule.type}</span>}{rule.mandatory && <span>필수</span>}
        </summary>
          <p className="tm-muted-sm">{rule.title || rule.id || rule.rule_id}</p>
          {rule.description && <p>{rule.description}</p>}
          {rule.pattern && <code>{rule.pattern}</code>}
          {rule.instruction && <p>{rule.instruction}</p>}
          {!!rule.values?.length && <p>{rule.values.join(', ')}</p>}
          {!!rule.positive_examples?.length && <p>합성 양성 예 {rule.positive_examples.join(', ')}</p>}
          {!!rule.negative_examples?.length && <p>합성 제외 예 {rule.negative_examples.join(', ')}</p>}
        </details>
      </li>)}</ul>
      <p>합성 마스킹 표시 예 · 탐지된 값 → [MASKED]</p>
  </>;
}

export default function PolicyDetails({ policy, rules, catalog, mandatory }) {
  const dialog = useRef(null);
  const name = policy.title || policy.name;
  return <>
    <button type="button" className="sm-detail" aria-label={name + ' 상세 정보'}
      onClick={event => { event.preventDefault(); dialog.current.showModal(); }}>상세</button>
    <dialog ref={dialog} className="sm-policy-dialog">
      <h2>{name}</h2>
      {policy.description && <p>{policy.description}</p>}
      <p>공통 · 텍스트 및 이미지 OCR · {mandatory ? '전사 필수' : '선택'} · {policy.version ? '버전 ' + policy.version : policy.value?.version || '카탈로그 기본'}</p>
      <PolicyRuleList policy={policy} rules={rules} catalog={catalog} />
      <form method="dialog"><button className="tb-btn" type="submit">닫기</button></form>
    </dialog>
  </>;
}
