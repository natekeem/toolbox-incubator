/**
 * AI Text Masking API 클라이언트 (`/api/text-masking`).
 * LiteIDP를 경유하지 않고 ToolBox Backend에서 직접 텍스트 마스킹 및 탐지를 수행합니다.
 */
import { post } from './client';

function unwrap(resp) {
  if (resp && typeof resp === 'object' && 'success' in resp && 'data' in resp) {
    return resp.data;
  }
  return resp;
}

/**
 * 하이브리드 정책(내장 + 기본 + 프리셋 + 개인 정책 + 인라인 규칙)으로 텍스트 마스킹을 실행합니다.
 */
export async function maskText(payload) {
  return unwrap(await post('/api/text-masking/mask', payload));
}

/**
 * 치환 텍스트 없이 오프셋 및 탐지 메타데이터만 조회합니다.
 */
export async function detectText(payload) {
  return unwrap(await post('/api/text-masking/detect', payload));
}

const textMaskingApi = {
  maskText,
  detectText,
};

export default textMaskingApi;
