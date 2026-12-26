import React, { useState } from 'react';
import SegmentedSwitch from './SegmentedSwitch';

const groupNames = {
  default: '기본 보안', business: '업무 문서', semiconductor: '반도체',
  corporate_mandatory: '전사 필수', corporate_shared: '전사 공유', personal: '내 정책',
};
export const policyGroupName = id => groupNames[id] || id;
export const autoPolicyIds = ['preset.semi-all-bundle'];

export function policyRuleIds(policy) {
  return [...new Set([...(policy.rule_ids || []), ...(policy.rules_v2 || []).map(rule => rule.id)])];
}

export function groupsForRules(ruleIds, policies) {
  const ids = new Set(ruleIds.filter(Boolean));
  const matched = new Set();
  if ([...ids].some(id => id.startsWith('pii.') || id.startsWith('builtin.'))) matched.add('default');
  policies.forEach(policy => {
    if (policy.group && policyRuleIds(policy).some(id => ids.has(id))) matched.add(policy.group);
  });
  return [...matched];
}

export function compressImageGroups(selected, policies) {
  const ids = new Set(selected);
  for (const group of ['business', 'semiconductor', 'personal', 'corporate_shared']) {
    const members = policies.filter(policy => policy.group === group && policy.source !== 'bundle');
    if (members.length && members.every(policy => ids.has(policy.id))) {
      members.forEach(policy => ids.delete(policy.id));
      ids.add('group.' + group);
    }
  }
  return [...ids];
}

const selectionModes = [
  { value: 'auto', label: '자동 탐지' },
  { value: 'groups', label: '정책 그룹' },
  { value: 'individual', label: '개별 정책' },
];

export default function PolicySelection({ automatic, onAutomatic, matchedGroups, scanned, options, selected, onSelect, children }) {
  const [manualMode, setManualMode] = useState('individual');
  const mode = automatic ? 'auto' : manualMode;
  const groups = new Map();
  options.forEach(option => {
    if (!option.group || option.source === 'bundle') return;
    const group = groups.get(option.group) || [];
    group.push(option.id);
    groups.set(option.group, group);
  });
  return <div className="sm-policy-selection">
    <SegmentedSwitch label="정책 선택 방식" items={selectionModes} value={mode} onChange={nextMode => {
      if (nextMode === mode) return;
      if (nextMode !== 'auto') setManualMode(nextMode);
      if (automatic !== (nextMode === 'auto')) onAutomatic(nextMode === 'auto');
    }} />
    {automatic && <small className="sm-auto-matches">{matchedGroups.length
      ? '탐지된 그룹 · ' + matchedGroups.map(policyGroupName).join(', ')
      : scanned ? '일치한 정책 그룹이 없습니다.' : '기본 제공 규칙으로 탐지하고 일치한 그룹을 표시합니다.'}</small>}
    {(mode === 'groups' || (automatic && matchedGroups.length > 0)) && <div className="sm-policy-groups" aria-label="정책 그룹 목록">
      {[...groups].map(([id, members]) => {
        const mandatory = id === 'corporate_mandatory';
        const some = members.some(member => selected.includes(member));
        const checked = mandatory || (automatic ? matchedGroups.includes(id) : members.every(member => selected.includes(member)));
        return <label key={id}>
          <input type="checkbox" checked={checked} disabled={automatic || mandatory}
            ref={node => { if (node) node.indeterminate = !automatic && !checked && some; }}
            onChange={event => onSelect(event.target.checked ? [...new Set([...selected, ...members])]
              : selected.filter(member => !members.includes(member)))}/>
          <span>{policyGroupName(id)}</span><small>{members.length}개</small>
        </label>;
      })}
    </div>}
    <div className="sm-individual-policies" hidden={mode !== 'individual'}>{children}</div>
  </div>;
}
