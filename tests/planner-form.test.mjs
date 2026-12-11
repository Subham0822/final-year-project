import assert from 'node:assert/strict';
import {test} from 'node:test';
import {GENERIC_VEHICLE,validatePlanner,plannerFailure,planningOptions} from '../components/voltway/lib/plannerForm.ts';
import {makePlanningRequest} from '../components/voltway/lib/planningRequest.ts';
import {sourceLabel} from '../components/voltway/lib/api.ts';
import {currentIndiaDateTime} from '../components/voltway/lib/indiaDateTime.ts';
const a={lat:23.2599,lng:77.4126},b={lat:26.9124,lng:75.7873};
const v={...GENERIC_VEHICLE,currentSoC:90};
test('departure field formats current India time across the date boundary',()=>{
 assert.equal(currentIndiaDateTime(new Date('2026-12-11T20:00:00Z')),'2026-12-12T01:30');
});
test('missing cities and identical coordinates explain recovery',()=>{
 assert.match(validatePlanner(null,b,v,'',''),/Choose a starting location/);
 assert.match(validatePlanner(a,{...a},v,'',''),/Choose a different destination/);
});
test('battery boundaries preserve slider range and existing reserve rule',()=>{
 for(const currentSoC of [NaN,4,101]) assert.match(validatePlanner(a,b,{...v,currentSoC},'',''),/between 5% and 100%/);
 for(const currentSoC of [5,10]) assert.match(validatePlanner(a,b,{...v,currentSoC},'',''),/above the 10% reserve/);
 for(const currentSoC of [11,100]) assert.equal(validatePlanner(a,b,{...v,currentSoC},'',''),null);
});
test('invalid vehicle configuration is rejected; generic values satisfy the contract',()=>{
 for(const key of ['batteryCapacityKwh','efficiencyKmPerKwh','maxChargingPowerKw'])
 for(const value of [0,-1,NaN,Infinity]) assert.match(validatePlanner(a,b,{...v,[key]:value},'',''),/Vehicle configuration is unavailable/);
 assert.equal(validatePlanner(a,b,v,'',''),null);
});
test('optional wait and price retain Unknown and accept zero',()=>{
 assert.deepEqual(planningOptions(false,'',''),{mode:'normal',assumedWaitMinutesPerStop:null,assumedPriceInrPerKwh:null});
 assert.equal(validatePlanner(a,b,v,'0','0'),null);
 assert.match(validatePlanner(a,b,v,'1441',''),/0 and 1440/);
 assert.match(validatePlanner(a,b,v,'','-1'),/zero or greater/);
});
test('demo action keeps selected endpoints and the existing demo API contract',()=>{
 const request=makePlanningRequest(a,b,'',v,planningOptions(true,'10','20'));
 assert.deepEqual(request.origin,a);assert.deepEqual(request.destination,b);
 assert.equal(request.planningMode,'demo');assert.equal(request.assumedWaitMinutesPerStop,null);
 assert.equal(request.assumedPriceInrPerKwh,null);assert.equal(request.vehicle.maxChargingPowerKw,200);
});
test('unreachable service error gives an action and preserves other errors',()=>{
 assert.match(plannerFailure(new TypeError('Failed to fetch')),/try Find Routes again/);
 assert.equal(plannerFailure(new Error('Enter a valid departure date.')),'Enter a valid departure date.');
});
test('energy provenance uses every leg, never the first-leg aggregate',()=>{
 assert.equal(sourceLabel('energy',[{energyEstimateKwh:{source:'physics'}},{energyEstimateKwh:{source:'ridge_simulated'}}],'physics').label,'mixed');
 assert.equal(sourceLabel('energy',undefined,'physics').label,'unknown');
 assert.match(sourceLabel('energy',[{energyEstimateKwh:{source:'physics_fallback'}}]).tooltip,/trained model was not used/);
 assert.equal(sourceLabel('energy',[{energyEstimateKwh:{source:'published'}}]).label,'unknown');
 assert.equal(sourceLabel('road',undefined,'frozen_osrm').label,'approximate (saved OSRM geometry)');
});

test('API mapping exposes mixed leg provenance without changing returned energy values',async t=>{
 const {api}=await import('../components/voltway/lib/api.ts');
 t.mock.method(globalThis,'fetch',()=>Response.json({success:true,data:{bestRoute:{id:'r',label:'Route',geometry:[a,b],totalDistanceKm:590,totalTravelMinutes:589,totalChargingCost:null,stops:[],energyEstimateKwh:{value:90.7,low:81.7,high:99.8,source:'physics',as_of:null},roadLegs:[{routeSource:'osrm',energyEstimateKwh:{source:'physics'}},{routeSource:'heuristic',energyEstimateKwh:{source:'ridge_simulated'}}]},alternatives:[]}}));
 const {routes}=await api.recommendRoute(makePlanningRequest(a,b,'',v,planningOptions(false,'','')));
 assert.equal(routes[0].sourceDescriptions.energy.label,'mixed');
 assert.equal(routes[0].sourceDescriptions.road.label,'mixed');
 assert.equal(routes[0].energyEstimateKwh.value,90.7);
 assert.match(routes[0].sourceDescriptions.energy.tooltip,/Leg 2: simulated/);
});
