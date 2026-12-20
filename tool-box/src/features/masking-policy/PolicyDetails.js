import React, { useRef } from 'react';
import { CATEGORY_KO_NAMES } from '../text-masking/textMaskingUtils';

const ruleTypes = {
  regex: '정규식', dictionary: '목록 일치', context: '문맥', schema: '표 열 기준',
  semantic: '의미 분류', recognizer: '형식 인식',
};
const catalogExamples = {
  'semi.customer.sku_regex': { detected: ['CUST-DEMO-0108'], excluded: ['PUBLIC-DEMO-0108'] },
  'biz.tabular.sensitive_schema': { detected: ['이메일 열 · demo@example.test'], excluded: ['비고 열 · 검토 완료'] },
};

export function PolicyRuleList({ policy, rules, catalog, onRemove }) {
  const direct = rules || policy.rules_v2 || policy.value?.rules || [];
  const inherited = (policy.preset_ids || []).flatMap(id =>
    (catalog?.presets?.find(preset => preset.id === id)?.rules_v2 || []).map(rule => ({ ...rule, inherited: true })));
  const entries = [...new Map([...inherited, ...direct].map(rule => [rule.id || rule.rule_id, rule])).values()];
  if (!entries.length) return null;

  return <ul className="sm-rule-list">{entries.map(rule => {
    const id = rule.id || rule.rule_id;
    const examples = catalogExamples[id];
    const detected = rule.positive_examples?.length ? rule.positive_examples
      : examples?.detected || (rule.type === 'dictionary' ? rule.values?.slice(0, 2) : []);
    const excluded = rule.negative_examples?.length ? rule.negative_examples : examples?.excluded;
    return <li key={id} data-testid={direct.some(item => item.id === id) ? 'pm-rule-item-' + id : undefined}>
      <details>
        <summary>
          <strong>{CATEGORY_KO_NAMES[rule.category] || rule.title || rule.category || id}</strong>
          {rule.type && <span>{ruleTypes[rule.type] || rule.type}</span>}
          {rule.mandatory && <span>필수</span>}
          {rule.inherited && <span>연결된 정책</span>}
        </summary>
        <dl className="sm-rule-properties">
          <dt>규칙 ID</dt><dd><code>{id}</code></dd>
          {rule.description && <><dt>설명</dt><dd>{rule.description}</dd></>}
          {rule.pattern && <><dt>패턴</dt><dd><code>{rule.pattern}</code></dd></>}
          {rule.column_names?.length > 0 && <><dt>열 이름 조건</dt><dd>{rule.column_names.join(', ')}</dd></>}
          {(rule.instruction || rule.values?.length > 0) && <><dt>조건</dt>
            <dd>{rule.instruction || rule.values.join(', ')}</dd></>}
          {detected?.length > 0 && <><dt>탐지 예시</dt><dd className="sm-rule-examples">
            {detected.map((example, index) => <code key={index}>{example}</code>)}
          </dd></>}
          {excluded?.length > 0 && <><dt>제외 예시</dt><dd className="sm-rule-examples">
            {excluded.map((example, index) => <code key={index}>{example}</code>)}
          </dd></>}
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
  const name = policy.id === 'policy.default' ? '기본 보안 정책' : policy.title || policy.name;
  const descriptionId = React.useId();
  const headingId = React.useId();
  const description = policy.description || (policy.id === 'policy.default'
    ? '기본 개인정보 탐지와 계정에 저장한 기본 정책을 적용합니다.' : null);
  return <>
    <button type="button" className="sm-detail" aria-label={name + ' 상세 정보'}
      onClick={event => { event.preventDefault(); dialog.current.showModal(); }}>상세</button>
    <dialog ref={dialog} className="sm-policy-dialog" aria-labelledby={headingId}
      aria-describedby={description ? descriptionId : undefined}>
      <header>
        <h2 id={headingId}>{name}</h2>
        {description && <p id={descriptionId}>{description}</p>}
        <div className="sm-policy-meta">
          <span>{mandatory ? '전사 필수' : '선택 정책'}</span>
          {policy.version && <span>버전 {policy.version}</span>}
        </div>
      </header>
      {policy.id === 'policy.default' && <dl className="sm-rule-properties">
        <dt>필수 탐지 예시</dt><dd><code>demo@example.test</code> · 이메일 주소</dd>
        <dt>추가 탐지 예시</dt><dd><code>02-1234-5678</code> · 유선전화</dd>
      </dl>}
      <PolicyRuleList policy={policy} rules={rules} catalog={catalog} />
      <form method="dialog"><button className="tb-btn" type="submit">닫기</button></form>
    </dialog>
  </>;
}
