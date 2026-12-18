import { useCallback, useEffect, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { useAuth } from '../../auth/AuthContext';

/**
 * Image Masking(`policies={[{id, name, value}]}`) 및 기타 보안 도구가
 * 공통 Security Policy 목록을 즉시 구독할 수 있는 공유 어댑터 훅입니다.
 */
export default function useMaskingPolicyOptions() {
  const { user } = useAuth();
  const currentUserId = user?.id || '';
  const [policies, setPolicies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await maskingPolicyApi.getPolicyOptions();
      setPolicies(Array.isArray(data?.policies) ? data.policies : []);
    } catch (err) {
      setError(err.message || '보안 정책 목록을 불러오지 못했습니다.');
    } finally {
      setLoading(false);
    }
  }, [currentUserId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return {
    policies,
    loading,
    error,
    refresh,
  };
}
