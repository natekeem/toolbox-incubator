/**
 * CyberChef Recipe Publish API 클라이언트 (`/api/recipes`).
 * 백엔드 `CommonResponse(success, data, message)` 래퍼를 표준 언래핑하여 반환합니다.
 */
import { del, get, post, put } from './client';

function unwrap(resp) {
  if (resp && typeof resp === 'object' && 'success' in resp && 'data' in resp) {
    return resp.data;
  }
  return resp;
}

/**
 * 현재 사용자가 열람 가능한 CyberChef 레시피 목록을 조회합니다.
 * @returns {Promise<{recipes: Array<object>}>}
 */
export async function getRecipes() {
  return unwrap(await get('/api/recipes'));
}

/**
 * 레시피 정의(`recipe_json`)의 보안 정책 및 연산 허용 여부를 사전 검증합니다.
 * @param {object} payload - 검증할 레시피 요청 본문
 * @returns {Promise<{valid: boolean, step_count: number, operations: string[]}>}
 */
export async function validateRecipe(payload) {
  return unwrap(await post('/api/recipes/validate', payload));
}

/**
 * 새 CyberChef 레시피를 저장/게시합니다. (입력 원문은 절대 포함하지 않음)
 * @param {object} payload - 생성할 레시피 정보
 * @returns {Promise<object>}
 */
export async function createRecipe(payload) {
  return unwrap(await post('/api/recipes', payload));
}

/**
 * 특정 레시피 상세 정보와 버전 이력을 조회합니다.
 * @param {string} recipeId - 레시피 ID
 * @param {number|string|null} [version] - 특정 버전 고정 조회 시 버전 번호
 * @returns {Promise<object>}
 */
export async function getRecipeDetail(recipeId, version = null) {
  const qs = version ? `?v=${encodeURIComponent(version)}` : '';
  return unwrap(await get(`/api/recipes/${encodeURIComponent(recipeId)}${qs}`));
}

/**
 * 기존 레시피를 새 버전으로 업데이트합니다.
 * @param {string} recipeId - 레시피 ID
 * @param {object} payload - 수정할 레시피 정보
 * @returns {Promise<object>}
 */
export async function updateRecipe(recipeId, payload) {
  return unwrap(await put(`/api/recipes/${encodeURIComponent(recipeId)}`, payload));
}

/**
 * 레시피의 게시 상태(`draft`/`published`/`disabled`) 및 공개 범위를 변경합니다.
 * 내부망 프록시 호환을 위해 `PUT` 메서드를 사용합니다.
 * @param {string} recipeId - 레시피 ID
 * @param {{status: string, visibility?: string}} payload - 상태 변경 요청
 * @returns {Promise<object>}
 */
export async function updateRecipeStatus(recipeId, payload) {
  return unwrap(await put(`/api/recipes/${encodeURIComponent(recipeId)}/status`, payload));
}

/**
 * 레시피를 삭제합니다.
 * @param {string} recipeId - 레시피 ID
 * @returns {Promise<{deleted: boolean, id: string}>}
 */
export async function deleteRecipe(recipeId) {
  return unwrap(await del(`/api/recipes/${encodeURIComponent(recipeId)}`));
}

const recipeApi = {
  getRecipes,
  validateRecipe,
  createRecipe,
  getRecipeDetail,
  updateRecipe,
  updateRecipeStatus,
  deleteRecipe,
};

export default recipeApi;
