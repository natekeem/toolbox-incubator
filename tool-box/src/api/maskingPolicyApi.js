/**
 * Shared Security Policy, Rule Builder, Adaptive Learning & Masking Recipe API Client (`/api/masking-policies`).
 * Shared across AI Text Masking and AI Image Masking.
 */
import { del, get, post, put } from './client';

function unwrap(resp) {
  if (resp && typeof resp === 'object' && 'success' in resp && 'data' in resp) {
    return resp.data;
  }
  return resp;
}

export async function getPolicyCatalog() {
  return unwrap(await get('/api/masking-policies/catalog'));
}

export async function getPolicyOptions() {
  return unwrap(await get('/api/masking-policies/options'));
}

export async function listSavedPolicies() {
  return unwrap(await get('/api/masking-policies'));
}

export async function getSavedPolicy(policyId) {
  return unwrap(await get(`/api/masking-policies/${encodeURIComponent(policyId)}`));
}

export async function createSavedPolicy(payload) {
  return unwrap(await post('/api/masking-policies', payload));
}

export async function updateSavedPolicy(policyId, payload) {
  return unwrap(await put(`/api/masking-policies/${encodeURIComponent(policyId)}`, payload));
}

export async function cloneSavedPolicy(policyId) {
  return unwrap(await post(`/api/masking-policies/${encodeURIComponent(policyId)}/clone`, {}));
}

export async function deleteSavedPolicy(policyId) {
  return unwrap(await del(`/api/masking-policies/${encodeURIComponent(policyId)}`));
}

export async function listPolicyVersions(policyId) {
  return unwrap(await get(`/api/masking-policies/${encodeURIComponent(policyId)}/versions`));
}

export async function diffPolicyVersions(policyId, fromVersion, toVersion) {
  return unwrap(
    await get(
      `/api/masking-policies/${encodeURIComponent(policyId)}/diff?from_version=${Number(fromVersion)}&to_version=${Number(toVersion)}`
    )
  );
}

export async function restorePolicyVersion(policyId, targetVersion, changeNote = '') {
  return unwrap(
    await post(`/api/masking-policies/${encodeURIComponent(policyId)}/restore`, {
      target_version: Number(targetVersion),
      change_note: changeNote,
    })
  );
}

export async function validatePolicy(policy, rulesV2 = null) {
  const body = rulesV2 ? { policy, rules_v2: rulesV2 } : { policy };
  return unwrap(await post('/api/masking-policies/validate', body));
}

export async function resolvePolicy(payload) {
  return unwrap(await post('/api/masking-policies/resolve', payload));
}

export async function exportPolicyBundle(payload) {
  return unwrap(await post('/api/masking-policies/bundle', payload));
}

// ---- Rule Builder ----

export async function inferRuleCandidates(payload) {
  return unwrap(await post('/api/masking-policies/rule-builder/infer', payload));
}

export async function testRuleCandidate(payload) {
  return unwrap(await post('/api/masking-policies/rule-builder/test', payload));
}

// ---- Adaptive Learning ----

export async function getLearningDashboard(adminView = false, offset = 0) {
  const params = new URLSearchParams({ admin_view: String(adminView), request_offset: String(offset) });
  return unwrap(await get('/api/masking-policies/learning/dashboard?' + params));
}

export async function completeLearningFeedback(id) {
  return unwrap(await post('/api/masking-policies/learning/feedback/' + encodeURIComponent(id) + '/complete', {}));
}

export async function submitLearningFeedback(payload) {
  return unwrap(await post('/api/masking-policies/learning/feedback', payload));
}

export async function deleteLearningFeedback(feedbackId) {
  await del(`/api/masking-policies/learning/feedback/${encodeURIComponent(feedbackId)}`);
}

export async function reviewLearningCandidate(candidateId, payload) {
  return unwrap(
    await post(`/api/masking-policies/learning/candidates/${encodeURIComponent(candidateId)}/review`, payload)
  );
}

export async function rollbackLearningCandidate(candidateId) {
  return unwrap(
    await post(`/api/masking-policies/learning/candidates/${encodeURIComponent(candidateId)}/rollback`, {})
  );
}

// ---- Masking Recipes ----

export async function listMaskingRecipes() {
  return unwrap(await get('/api/masking-policies/recipes/list'));
}

export async function createMaskingRecipe(payload) {
  return unwrap(await post('/api/masking-policies/recipes', payload));
}

export async function updateMaskingRecipe(recipeId, payload) {
  return unwrap(await put(`/api/masking-policies/recipes/${encodeURIComponent(recipeId)}`, payload));
}

export async function deleteMaskingRecipe(recipeId) {
  return unwrap(await del(`/api/masking-policies/recipes/${encodeURIComponent(recipeId)}`));
}

const maskingPolicyApi = {
  getPolicyCatalog,
  getPolicyOptions,
  listSavedPolicies,
  listShareRequests: async () => unwrap(await get('/api/masking-policies/share-requests')),
  submitShareRequest: async id => unwrap(await post(`/api/masking-policies/${encodeURIComponent(id)}/share-request`, {})),
  reviewShareRequest: async (id, approved) =>
    unwrap(await post(`/api/masking-policies/share-requests/${encodeURIComponent(id)}/review?approved=${approved}`, {})),
  getSavedPolicy,
  createSavedPolicy,
  updateSavedPolicy,
  cloneSavedPolicy,
  deleteSavedPolicy,
  listPolicyVersions,
  diffPolicyVersions,
  restorePolicyVersion,
  validatePolicy,
  resolvePolicy,
  exportPolicyBundle,
  inferRuleCandidates,
  testRuleCandidate,
  getLearningDashboard,
  completeLearningFeedback,
  submitLearningFeedback,
  deleteLearningFeedback,
  reviewLearningCandidate,
  rollbackLearningCandidate,
  listMaskingRecipes,
  createMaskingRecipe,
  updateMaskingRecipe,
  deleteMaskingRecipe,
};

export default maskingPolicyApi;
