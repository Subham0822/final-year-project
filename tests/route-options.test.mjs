import assert from 'node:assert/strict';
import {test} from 'node:test';
import {batteryPoints,driveAndCharge,provenance,physicsNotice,indiaTime,approximate,preference} from '../components/voltway/lib/resultPresentation.ts';
const route={chargingStops:[],roadLegs:[],plan:{startingSoc:83,reserveSoc:17,mode:'balanced'},totalDriveMinutes:120,totalChargingMinutes:30,finalSoc:21};
test('hero time is drive plus charging, independent of wait',()=>{
 assert.equal(driveAndCharge({...route,totalTravelMinutes:250,waitMinutes:100}),150);
 assert.equal(driveAndCharge({...route,totalChargingMinutes:undefined}),undefined);
});
test('battery points preserve missing values and use the saved request, never defaults',()=>{
 const points=batteryPoints({...route,chargingStops:[{arrivalSoc:28,departureSoc:undefined}]});
 assert.deepEqual(points.map(p=>p.value),[83,28,undefined,21]);
 assert.equal(batteryPoints({...route,plan:undefined})[0].value,undefined);
});
test('route provenance examines every leg and every stop',()=>{
 const r={...route,roadLegs:[{routeSource:'osrm',energyEstimateKwh:{source:'physics'}},{routeSource:'heuristic',energyEstimateKwh:{source:'ridge_simulated'}}],chargingStops:[{costBasis:'posted_quote',waitBasis:'unknown'},{costBasis:'user_assumption',waitBasis:'simulated'}]};
 for(const k of ['road','energy','price','wait'])assert.equal(provenance(r,k).label,'mixed');
 assert.match(provenance(r,'energy').tooltip,/Leg 2: simulated/);
 assert.equal(provenance({...route,roadLegs:[{energyEstimateKwh:{source:'published'}}]},'energy').label,'unknown');
 assert.equal(provenance({...route,chargingStops:[{waitBasis:'posted_quote'}]},'wait').label,'unknown');
 assert.equal(provenance({...route,waitEstimateMinutes:{source:'no_charging'}},'wait').label,'none needed');
});
test('saved OSRM geometry is approximate even though its source is osrm',()=>{
 assert.equal(approximate({...route,roadSource:'osrm',roadProvenance:{geometryBasis:'approximate_waypoint_lines'}}),true);
 assert.equal(approximate({...route,roadSource:'frozen_osrm'}),true);
});
test('physics notice uses only returned reasons; absent times stay Unknown',()=>{
 const r={...route,roadLegs:[{energyEstimateKwh:{source:'physics'}}]};
 assert.equal(physicsNotice(r),'Energy for this route uses the physics model.');
 assert.match(physicsNotice({...r,prediction:{basis:'deterministic_demo',reason:'unsupported_station'}}),/charging stop is outside/);
 assert.equal(indiaTime(undefined),'Unknown');assert.equal(indiaTime('not a time'),'Unknown');
 assert.match(indiaTime('2026-11-30T00:00:00Z'),/5:30.*IST/);
});
test('cheapest preference is qualified when price is unknown',()=>{
 assert.equal(preference({...route,plan:{mode:'cheapest'},chargingCost:null}),'cheapest requested; costs unknown');
});
test('API mapping retains returned timing and full connectors without deriving arrivals',async t=>{
 const {api}=await import('../components/voltway/lib/api.ts');
 t.mock.method(globalThis,'fetch',()=>Response.json({success:true,data:{bestRoute:{id:'r',label:'Route',geometry:[],totalDriveMinutes:120,totalChargingMinutes:30,totalTravelMinutes:null,totalDistanceKm:100,totalChargingCost:null,modelComparison:{evidence:'synthetic_model_scenario',scope:'selected_road_legs',physicsEnergyKwh:18,regionalRidgeEnergyKwh:19,hybridResidualEnergyKwh:null,ridgeDriveMinutes:120,providerDriveMinutes:125},stops:[{station:{id:'s',name:'Stop',coordinates:{lat:1,lng:2},connectorTypes:['CCS2','Type2']},expectedArrivalAt:'2026-11-30T08:00:00+05:30'}]},alternatives:[]}}));
 const {routes}=await api.recommendRoute({vehicle:{connectorType:'CCS2'}});
 assert.equal(routes[0].totalChargingMinutes,30);
 assert.deepEqual(routes[0].chargingStops[0].connectorTypes,['CCS2','Type2']);
 assert.equal(routes[0].chargingStops[0].expectedArrivalAt,'2026-11-30T08:00:00+05:30');
 assert.equal(routes[0].modelComparison?.regionalRidgeEnergyKwh,19);
 assert.equal(routes[0].modelComparison?.hybridResidualEnergyKwh,null);
});
