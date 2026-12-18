/**
 * Shared Security Policy API 클라이언트 (`/api/masking-policies`).
 * AI Text Masking과 AI Image Masking에서 공통으로 재사용합니다.
 * 백엔드 `CommonResponse(success, data, message)` 래퍼를 언래핑하여 반환합니다.
 */
import { del, get, post, put } from './client';

function unwrap(resp) {
  if (resp && typeof resp === 'object' && 'success' in resp && 'data' in resp) {
    return resp.data;
  }
  return resp;
}

/**
 * 내장 기본 규칙(`builtins`) 및 버전 관리되는 가상 반도체 프리셋(`presets`) 카탈로그를 조회합니다.
 */
export async function getPolicyCatalog() {
  return unwrap(await get('/api/masking-policies/catalog'));
}

/**
 * Image Masking 및 Text Masking 선택 드롭다운에서 즉시 사용 가능한 `{id, name, value}` 정책 옵션 목록을 조회합니다.
 * 각 항목의 `value`는 동결된 `contracts/policy.schema.json` (v1.0) 계약을 준수합니다.
 */
export async function getPolicyOptions() {
  return unwrap(await get('/api/masking-policies/options'));
}

/**
 * 현재 로그인한 사용자의 개인 저장 보안 정책 목록을 조회합니다.
 */
export async function listSavedPolicies() {
  return unwrap(await get('/api/masking-policies'));
}

/**
 * 특정 개인 저장 보안 정책 상세를 조회합니다.
 */
export async function getSavedPolicy(policyId) {
  return unwrap(await get(`/api/masking-policies/${encodeURIComponent(policyId)}`));
}

/**
 * 새 개인 보안 정책을 저장합니다.
 */
export async function createSavedPolicy(payload) {
  return unwrap(await post('/api/masking-policies', payload));
}

/**
 * 기존 개인 보안 정책을 수정합니다 (버전 자동 증가).
 */
export async function updateSavedPolicy(policyId, payload) {
  return unwrap(await put(`/api/masking-policies/${encodeURIComponent(policyId)}`, payload));
}

/**
 * 개인 보안 정책을 삭제합니다.
 */
export async function deleteSavedPolicy(policyId) {
  return unwrap(await del(`/api/masking-policies/${encodeURIComponent(policyId)}`));
}

/**
 * 단일 `Policy` JSON 객체를 동결 스키마(`policy.schema.json` v1.0) 기준으로 검증합니다.
 */
export async function validatePolicy(policy) {
  return unwrap(await post('/api/masking-policies/validate', { policy }));
}

/**
 * 기본 정책 + 선택 프리셋 + 개인 저장 정책 + 요청 인라인 규칙을 가산 조합(additive composition)합니다.
 */
export async function resolvePolicy(payload) {
  return unwrap(await post('/api/masking-policies/resolve', payload));
}

const maskingPolicyApi = {
  getPolicyCatalog,
  getPolicyOptions,
  listSavedPolicies,
  getSavedPolicy,
  createSavedPolicy,
  updateSavedPolicy,
  deleteSavedPolicy,
  validatePolicy,
  resolvePolicy,
};

export default maskingPolicyApi;
