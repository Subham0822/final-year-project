import assert from 'node:assert/strict';
import { test } from 'node:test';
import { comparisonMetrics } from '../components/voltway/lib/resultPresentation.ts';

test('comparison uses returned estimates, excludes wait from driving plus charging and preserves zero', () => {
 const cells=comparisonMetrics({totalDriveMinutes:120,totalChargingMinutes:30,totalTravelMinutes:999,distanceKm:101.25,chargingStops:[],minimumArrivalSoc:0,energyEstimateKwh:{value:0},chargingCost:0,waitMinutes:0,feasible:false});
 assert.deepEqual(cells.map(c=>c.value),['2h 30m','101.25 km','0','0%','0 kWh','₹0','0 min','Infeasible']);
 assert.equal(cells.find(c=>c.label==='Charging cost').kind,'price');
 assert.equal(cells.find(c=>c.label==='Wait').kind,'wait');
});

test('comparison never replaces missing or nonfinite estimates with defaults or raw total travel time', () => {
 const cells=comparisonMetrics({totalDriveMinutes:120,totalTravelMinutes:150,distanceKm:NaN,chargingStops:[],minimumArrivalSoc:null,chargingCost:null,waitMinutes:null});
 assert.deepEqual(cells.map(c=>c.value),['Unknown','Unknown','0','Unknown','Unknown','Unknown','Unknown','Unknown']);
});
