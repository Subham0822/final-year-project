import assert from 'node:assert/strict';
import { test } from 'node:test';
import { api } from '../components/voltway/lib/api.ts';

const prediction = { basis: 'gnn_lstm', outcomeModel: 'GNN', selectorModel: 'LSTM', syntheticLabels: true };
const request = { planningMode: 'normal', vehicle: { connectorType: 'CCS2' } };
const route = i => ({ id: `r${i}`, label: `Route ${i}`, feasible: true,
  geometry: [{lat:12,lng:77},{lat:13,lng:78}], totalDriveMinutes: 10+i,
  totalDistanceKm: 5, totalTravelMinutes: 10+i, totalChargingCost: 0,
  roadLegs: [{ energyEstimateKwh: { value: 1, source: 'gnn_synthetic' } }], stops: [] });

test('normal planner rejects a legacy backend response instead of showing old outputs', async t => {
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: true, data: {
    feasible: true, bestRoute: route(1), alternatives: [], prediction: {basis: 'deterministic_demo'}
  }}));
  await assert.rejects(api.recommendRoute(request), /GNN\/LSTM model results are unavailable/);
});

test('all LSTM candidates retain backend order and GNN provenance', async t => {
  const rows = [7,6,5,4,3,2,1].map(route);
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: true, data: {
    feasible: true, prediction, bestRoute: rows[0], routes: rows, alternatives: rows.slice(1)
  }}));
  const result = await api.recommendRoute(request);
  assert.deepEqual(result.routes.map(r => r.id), rows.map(r => r.id));
  assert.equal(result.routes[0].prediction.selectorModel, 'LSTM');
  assert.equal(result.routes[0].sourceDescriptions.energy.label, 'GNN (synthetic training)');
});

test('normal planner exposes an infeasible-model reason without a physics preview', async t => {
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: true, data: {
    feasible: false, prediction, bestRoute: null, alternatives: [], reason: 'No modeled route meets the reserve.'
  }}));
  await assert.rejects(api.recommendRoute(request), /No modeled route meets the reserve/);
});

test('model service error is retained for the planner alert', async t => {
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: false, error: 'GNN/LSTM route models are unavailable' }, {status:503}));
  await assert.rejects(api.recommendRoute(request), /GNN\/LSTM route models are unavailable/);
});
