import assert from 'node:assert/strict';
import { test } from 'node:test';
import { batteryInsight, energyInsight } from '../components/voltway/lib/tripInsights.ts';
import { api } from '../components/voltway/lib/api.ts';

test('battery margin uses returned minimum and saved reserve, retaining the backend veto', () => {
  const r = { minimumArrivalSoc: 22, finalSoc: 50, feasible: false, plan: { reserveSoc: 10 } };
  assert.deepEqual(batteryInsight(r), { lowest: 22, reserve: 10, margin: 12, status: 'Infeasible' });
  assert.equal(batteryInsight({ ...r, minimumArrivalSoc: 9 }).margin, -1);
  assert.equal(batteryInsight({ ...r, minimumArrivalSoc: 0, plan: { reserveSoc: 0 } }).margin, 0);
  assert.equal(batteryInsight({ ...r, feasible: undefined }).status, 'Feasibility Unknown');
  for (const value of [undefined, null, NaN, Infinity, -1, 101]) {
    assert.equal(batteryInsight({ ...r, minimumArrivalSoc: value }).margin, null);
    assert.equal(batteryInsight({ ...r, plan: { reserveSoc: value } }).margin, null);
  }
});

test('energy range uses returned bounds without deriving them from a point or spread', () => {
  const r = { energyEstimateKwh: { value: 10, low: 8, high: 14 }, roadLegs: [{ energyEstimateKwh: { high: 14 } }] };
  assert.equal(energyInsight(r).marker, 100 / 3);
  assert.equal(energyInsight(r).allLegUpperBounds, true);
  assert.equal(energyInsight({ ...r, roadLegs: [{ energyEstimateKwh: { high: null } }] }).allLegUpperBounds, false);
  assert.equal(energyInsight({ ...r, roadLegs: [] }).allLegUpperBounds, false);
  assert.deepEqual(energyInsight({ energyEstimateKwh: { value: 10 } }).missing, ['lower bound', 'upper bound']);
  assert.equal(energyInsight({ energyEstimateKwh: { value: 10, low: 12, high: 8 } }).consistent, false);
  assert.equal(energyInsight({ energyEstimateKwh: { value: 0, low: 0, high: 0 } }).consistent, true);
  assert.equal(energyInsight({ energyEstimateKwh: { value: 0, low: 0, high: 0 } }).marker, null);
  assert.equal(energyInsight({ energyEstimateKwh: { value: NaN, low: -1, high: Infinity } }).missing.length, 3);
});

test('Insights retains upper-bound SOC from API rather than recalculating it from central energy', async t => {
  const option = { id: 'r', label: 'Route', feasible: true, finalSoc: 12.36, minimumArrivalSoc: 12.36,
    geometry: [], stops: [], totalDistanceKm: 10, totalTravelMinutes: null, totalChargingCost: null,
    energyEstimateKwh: { value: 18, low: 16.2, high: 19.8, source: 'ridge_simulated' },
    roadLegs: [{ energyEstimateKwh: { value: 18, low: 16.2, high: 19.8, source: 'ridge_simulated' }, arrivalSoc: 12.36 }] };
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: true, data: { feasible: false, bestRoute: option, alternatives: [] } }));
  const { routes } = await api.recommendRoute({ startingSoc: 59.5, reserveSoc: 15, vehicle: { batteryCapacityKwh: 42, connectorType: 'CCS2' } });
  assert.equal(routes[0].feasible, false);
  assert.equal(batteryInsight(routes[0]).lowest, 12.36);
  assert.ok(batteryInsight(routes[0]).margin < 0);
  assert.equal(energyInsight(routes[0]).high, 19.8);
});
