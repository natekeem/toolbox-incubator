/**
 * AI Text Masking & Tabular Processing API Client (`/api/text-masking`).
 */
import { get, post } from './client';

function unwrap(resp) {
  if (resp && typeof resp === 'object' && 'success' in resp && 'data' in resp) {
    return resp.data;
  }
  return resp;
}

export async function getCapabilities() {
  return unwrap(await get('/api/text-masking/capabilities'));
}

export async function maskText(payload) {
  return unwrap(await post('/api/text-masking/mask', payload));
}

export async function detectText(payload) {
  return unwrap(await post('/api/text-masking/detect', payload));
}

export async function inspectTable(payload) {
  return unwrap(await post('/api/text-masking/inspect-table', payload));
}

export async function applyTable(payload) {
  return unwrap(await post('/api/text-masking/apply-table', payload));
}

export async function exportText(payload) {
  return unwrap(await post('/api/text-masking/export', payload));
}

const textMaskingApi = {
  transformText: async payload => unwrap(await post('/api/text-masking/transform', payload)),
  getCapabilities,
  maskText,
  detectText,
  inspectTable,
  applyTable,
  exportText,
};

export default textMaskingApi;
