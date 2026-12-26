import React, { useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { CATEGORY_KO_NAMES } from '../text-masking/textMaskingUtils';

export const ruleTypes = {
  regex: ['패턴 일치 · 정규식', '정규식으로 정의한 문자나 숫자 형식에 맞는 부분을 찾습니다.'],
  keyword: ['키워드 포함', '본문에 등록된 문자열 중 하나가 들어 있는지 확인합니다. 일부 코드의 표기 변형도 탐지할 수 있습니다.'],
  dictionary: ['목록 일치', '등록된 값 목록을 기준으로 탐지합니다.'],
  context: ['문맥 탐지 · 항목명', '등록된 항목명이 나오면 주변 문맥으로 탐지 범위를 정합니다. 콜론으로 끝나는 항목명은 콜론(:)이나 등호(=) 뒤의 값을 찾을 수 있습니다.'],
  schema: ['열 이름 일치', '표의 열 이름을 기준으로 해당 열의 값을 찾습니다.'],
  label_value: ['항목명과 값', '항목명과 그에 연결된 값을 함께 확인합니다.'],
  fuzzy: ['유사 일치', '등록된 값과 비슷한 표기를 허용 범위 안에서 찾습니다.'],
  semantic: ['AI 의미 분류', '연결된 언어 모델이 판단 지침에 따라 문장을 분류합니다. 선택 규칙은 AI 정밀 탐지에서 실행합니다.'],
  recognizer: ['형식 인식', '내장 인식기가 해당 데이터 유형의 형식을 확인합니다.'],
};
const catalogExamples = {
  'semi.customer.sku_regex': { detected: ['CUST-DEMO-0108'], excluded: ['PUBLIC-DEMO-0108'] },
  'biz.tabular.sensitive_schema': { detected: ['이메일 열 · demo@example.test'], excluded: ['비고 열 · 검토 완료'] },
};

const idOf = rule => rule.id || rule.rule_id;
const titleOf = rule => CATEGORY_KO_NAMES[rule.category] || rule.title || rule.category || idOf(rule);
const methodOf = rule => ruleTypes[rule.type]?.[0] || rule.type;

function policyRules(policy, rules, catalog) {
  const direct = rules || policy.rules_v2 || policy.value?.rules || [];
  const inherited = (policy.preset_ids || []).flatMap(id =>
    (catalog?.presets?.find(preset => preset.id === id)?.rules_v2 || []).map(rule => ({ ...rule, inherited: true })));
  return [...new Map([...inherited, ...direct].map(rule => [idOf(rule), rule])).values()];
}

function RuleValues({ label, values }) {
  if (!values?.length) return null;
  return <><dt>{label}</dt><dd className="sm-rule-examples">
    {values.map((value, index) => <code key={index}>{value}</code>)}
  </dd></>;
}

function RuleProperties({ rule, onRemove }) {
  const id = idOf(rule);
  const examples = catalogExamples[id];
  const detected = rule.positive_examples?.length ? rule.positive_examples
    : examples?.detected || (['dictionary', 'keyword'].includes(rule.type) ? rule.values?.slice(0, 2) : []);
  const excluded = rule.negative_examples?.length ? rule.negative_examples : examples?.excluded;
  const valuesLabel = rule.type === 'context' ? '탐지 시작 항목명'
    : rule.type === 'keyword' ? '포함할 키워드' : '비교할 값';
  return <dl className="sm-rule-properties">
    <dt>탐지 방식</dt><dd><strong>{methodOf(rule)}</strong>
      {ruleTypes[rule.type]?.[1] && <p>{ruleTypes[rule.type][1]}</p>}
    </dd>
    {rule.description && <><dt>설명</dt><dd>{rule.description}</dd></>}
    {rule.pattern && <><dt>정규식 패턴</dt><dd><code>{rule.pattern}</code></dd></>}
    <RuleValues label="열 이름" values={rule.column_names} />
    <RuleValues label={valuesLabel} values={rule.values} />
    {rule.instruction && <><dt>판단 지침</dt><dd>{rule.instruction}</dd></>}
    <RuleValues label="주변에 필요한 단어" values={rule.required_proximity_terms} />
    <RuleValues label="주변에 있으면 제외할 단어" values={rule.negative_context_terms} />
    <RuleValues label="제외할 값" values={rule.exclude_values} />
    {rule.exclude_pattern && <><dt>제외 패턴</dt><dd><code>{rule.exclude_pattern}</code></dd></>}
    <RuleValues label="탐지 예시" values={detected} />
    <RuleValues label="제외 예시" values={excluded} />
    <dt>규칙 ID</dt><dd><code>{id}</code></dd>
    {onRemove && !rule.inherited && <><dt>편집</dt><dd>
      <button type="button" className="tb-btn" onClick={() => onRemove(id)}>제거</button>
    </dd></>}
  </dl>;
}

export function PolicyRuleList({ policy, rules, catalog, onRemove }) {
  const entries = policyRules(policy, rules, catalog);
  const [selected, setSelected] = useState(null);
  const active = entries.find(rule => idOf(rule) === selected) || entries[0];
  if (!active) return null;
  return <div className="sm-policy-browser pm-rule-browser">
    <nav aria-label="탐지 규칙 목록"><ul>{entries.map(rule => {
      const id = idOf(rule);
      return <li key={id} data-testid={!rule.inherited ? 'pm-rule-item-' + id : undefined}>
        <button type="button" aria-current={id === idOf(active)} onClick={() => setSelected(id)}>
          <strong>{titleOf(rule)}</strong>
          <small>{methodOf(rule)}{rule.mandatory && ' · 필수'}{rule.inherited && ' · 연결됨'}</small>
        </button>
      </li>;
    })}</ul></nav>
    <section key={idOf(active)} className="sm-policy-rule-detail" aria-label="규칙 내용">
      <h3>{titleOf(active)}</h3>
      <RuleProperties rule={active} onRemove={onRemove} />
    </section>
  </div>;
}

export default function PolicyDetails({ policy, rules, catalog, mandatory }) {
  const dialog = useRef(null);
  const detail = useRef(null);
  const [active, setActive] = useState(null);
  const [open, setOpen] = useState(false);
  const name = policy.id === 'policy.default' ? '기본 보안 정책' : policy.title || policy.name;
  const descriptionId = React.useId();
  const headingId = React.useId();
  const description = policy.description || (policy.id === 'policy.default'
    ? '기본 개인정보 탐지와 계정에 저장한 기본 정책을 적용합니다.' : null);
  const entries = open ? policyRules(policy, rules, catalog) : [];
  const selected = entries.find(rule => idOf(rule) === active) || entries[0];
  return <>
    <button type="button" className="sm-detail" aria-label={name + ' 상세 정보'}
      onClick={event => { event.preventDefault(); setOpen(true); dialog.current.showModal(); }}>상세</button>
    {createPortal(<dialog ref={dialog} className="sm-dialog-surface sm-policy-dialog" aria-labelledby={headingId} onClose={() => setOpen(false)}
      aria-describedby={description ? descriptionId : undefined}>
      <header className="sm-dialog-header">
        <h2 id={headingId}>{name}</h2>
        {description && <p id={descriptionId}>{description}</p>}
        <div className="sm-policy-meta">
          <span>{mandatory ? '전사 필수' : '선택 정책'}</span>
          {policy.version && <span>버전 {policy.version}</span>}
          {!!entries.length && <span>규칙 {entries.length}개</span>}
        </div>
      </header>
      {selected ? <div className="sm-policy-browser">
        <nav aria-label="탐지 규칙 목록">
          <ul>{entries.map(rule => <li key={idOf(rule)}>
            <button type="button" aria-current={idOf(rule) === idOf(selected) ? 'true' : undefined}
              onClick={() => { setActive(idOf(rule)); detail.current.scrollTop = 0; }}>
              <strong>{titleOf(rule)}</strong>
              <small>{methodOf(rule)}{rule.mandatory && ' · 필수'}{rule.inherited && ' · 연결된 정책'}</small>
            </button>
          </li>)}</ul>
        </nav>
        <section ref={detail} className="sm-policy-rule-detail" aria-label="선택한 탐지 규칙" tabIndex={0}>
          <h3>{titleOf(selected)}</h3>
          <RuleProperties rule={selected} />
        </section>
      </div> : <div className="sm-policy-overview">
        {policy.id === 'policy.default' ? <dl className="sm-rule-properties">
          <dt>필수 탐지 예시</dt><dd><code>demo@example.test</code> · 이메일 주소</dd>
          <dt>추가 탐지 예시</dt><dd><code>02-1234-5678</code> · 유선전화</dd>
        </dl> : <p>표시할 탐지 규칙이 없습니다.</p>}
      </div>}
      <form method="dialog" className="sm-dialog-footer"><button className="tb-btn" type="submit">닫기</button></form>
    </dialog>, document.body)}
  </>;
}
