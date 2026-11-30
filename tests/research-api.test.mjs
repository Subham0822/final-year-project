import assert from 'node:assert/strict';
import { test } from 'node:test';
import { api } from '../components/voltway/lib/api.ts';

test('pilot API saves the supplied observations and reads the returned record ID', async t => {
  const calls = [];
  const payload = { recommendationId: 'saved-plan', routeId: 'route', consent: true, distanceKm: 0, actualDrivingEnergyKwh: null };
  t.mock.method(globalThis, 'fetch', async (path, options) => {
    calls.push([path, options]);
    return Response.json({ success: true, data: { id: 'record/with space', ...payload } });
  });
  const saved = await api.submitMeasuredTrip(payload);
  const readback = await api.getMeasuredTrip(saved.id);
  assert.deepEqual(JSON.parse(calls[0][1].body), payload);
  assert.equal(calls[0][0], '/api/measured-trips');
  assert.equal(calls[0][1].method, 'POST');
  assert.equal(calls[1][0], '/api/measured-trips/record%2Fwith%20space');
  assert.equal(readback.recommendationId, 'saved-plan');
  assert.equal(readback.distanceKm, 0);
  assert.equal(readback.actualDrivingEnergyKwh, null);
});

test('research APIs propagate failed saves and failed readbacks to the form', async t => {
  t.mock.method(globalThis, 'fetch', async () => Response.json({success: false, error: 'Service unavailable'}, {status: 503}));
  await assert.rejects(api.submitOutcomeFeedback({recommendationId:'plan',routeId:'route',completed:false}), /Service unavailable/);
  await assert.rejects(api.submitMeasuredTrip({}), /Service unavailable/);
  await assert.rejects(api.getMeasuredTrip('record'), /Service unavailable/);
});
