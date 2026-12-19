import assert from 'node:assert/strict';
import { test } from 'node:test';
import { clampBox } from './maskingGeometry.js';

test('clamps exclusive image coordinates', () => {
  assert.deepEqual(clampBox([-2, 3, 120, 12], 100, 10), [0, 3, 100, 10]);
  assert.deepEqual(clampBox([5, 5, 5, 5], 10, 10), [5, 5, 6, 6]);
});
