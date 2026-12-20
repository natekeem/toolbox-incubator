import React, { useRef } from 'react';
import { CATEGORY_KO_NAMES } from '../text-masking/textMaskingUtils';

export function PolicyRuleList({ policy, rules, catalog, onRemove }) {
  const direct = rules || policy.rules_v2 || policy.value?.rules || [];
  const inherited = (policy.preset_ids || []).flatMap(id =>
    (catalog?.presets?.find(preset => preset.id === id)?.rules_v2 || []).map(rule => ({ ...rule, inherited: true })));
  const entries = [...new Map([...inherited, ...direct].map(rule => [rule.id || rule.rule_id, rule])).values()];
  if (!entries.length) return null;

  return <ul className="sm-rule-list">{entries.map(rule => {
    const id = rule.id || rule.rule_id;
    return <li key={id} data-testid={direct.some(item => item.id === id) ? 'pm-rule-item-' + id : undefined}>
      <details>
        <summary>
          <strong>{CATEGORY_KO_NAMES[rule.category] || rule.category || rule.title}</strong>
          {rule.type && <span>{rule.type}</span>}
          {rule.mandatory && <span>필수</span>}
          {rule.inherited && <span>연결된 정책</span>}
        </summary>
        <dl className="sm-rule-properties">
          <dt>규칙</dt><dd>{rule.title || id}</dd>
          {rule.description && <><dt>설명</dt><dd>{rule.description}</dd></>}
          {rule.pattern && <><dt>패턴</dt><dd><code>{rule.pattern}</code></dd></>}
          {(rule.instruction || rule.values?.length > 0) && <><dt>조건</dt>
            <dd>{rule.instruction || rule.values.join(', ')}</dd></>}
          {rule.positive_examples?.length > 0 && <><dt>탐지 예시</dt><dd>{rule.positive_examples.join(', ')}</dd></>}
          {rule.negative_examples?.length > 0 && <><dt>제외 예시</dt><dd>{rule.negative_examples.join(', ')}</dd></>}
          {onRemove && !rule.inherited && <><dt>편집</dt><dd>
            <button type="button" className="tb-btn" onClick={() => onRemove(id)}>제거</button>
          </dd></>}
        </dl>
      </details>
    </li>;
  })}</ul>;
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
