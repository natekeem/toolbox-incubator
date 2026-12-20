import React from 'react';
import useMaskingPolicyOptions from './useMaskingPolicyOptions';

/**
 *`policies={[{id, name, value}]}` prop 계약을 사용하는 도구(예: `ImageMasking`)에
 * 공통 Security Policy 목록(개인 저장 정책 + 가상 반도체 프리셋 + 기본 정책)을 자동 주입하는 어댑터입니다.
 */
export default function WithMaskingPolicies({ Component, ...restProps }) {
  const { policies, loading, error, refresh } = useMaskingPolicyOptions();
  return <Component policies={policies} policiesLoading={loading} policiesError={error} onRefreshPolicies={refresh} {...restProps} />;
}
