import assert from "node:assert/strict";
import { test } from "node:test";
import { api } from "../components/voltway/lib/api.ts";
import { validateTripRoutes } from "../components/voltway/lib/tripValidation.ts";

const direct = {
  id: "direct", label: "Direct", feasible: true, routeSource: "osrm",
  totalDistanceKm: 100, totalTravelMinutes: 90, totalChargingCost: 0,
  geometry: [{ lat: 22, lng: 88 }, { lat: 23, lng: 87 }], stops: []
};

async function recommend(t, bestRoute, alternatives, flags) {
  t.mock.method(globalThis, "fetch", () => Response.json({
    success: true, data: { bestRoute, alternatives, ...flags }
  }));
  const { routes } = await api.recommendRoute({});
  return validateTripRoutes(routes);
}

test("a feasible alternative remains selectable when the best route fails reserve", async t => {
  const alternative = {
    ...direct, id: "one-stop", stops: [{
      station: { id: "s1", name: "Charger" }, arrivalSoc: 25, departureSoc: 80, chargingMinutes: 20
    }]
  };
  const trip = await recommend(t, direct, [alternative], { feasible: false });
  assert.equal(trip.routes[0].feasible, false);
  assert.equal(trip.selectedRouteId, "one-stop");
  assert.equal(trip.selectedRoute.chargingStops.length, 1);
});

test("approximate geometry and planning fallback can both be feasible", async t => {
  const trip = await recommend(t, { ...direct, routeSource: "heuristic" }, [], { fallback: true });
  assert.equal(trip.selectedRoute.feasible, true);
  assert.equal(trip.selectedRoute.approximateGeometry, true);
  assert.equal(trip.selectedRoute.fallback, true);
});

test("the envelope supplies a missing best-route flag only", async t => {
  const legacy = { ...direct, feasible: undefined };
  const trip = await recommend(t, legacy, [{ ...legacy, id: "unknown" }, { ...direct, id: "blocked", feasible: false }], { feasible: true });
  assert.deepEqual(trip.routes.map(route => route.feasible), [true, undefined, false]);
});

test("route cards receive the wait and the station estimates used by the planner", async t => {
  const route = {
    ...direct, planningMode: "demo", totalWaitMinutes: 25, stops: [{
      station: { id: "s1", name: "Charger" },
      arrivalSoc: 25, departureSoc: 80, chargingMinutes: 20,
      forecast: { availablePorts: 2, predictedPricePerKwh: 23.21 }
    }]
  };
  const trip = await recommend(t, route, [], {});
  assert.equal(trip.selectedRoute.waitMinutes, 25);
  assert.deepEqual(trip.selectedRoute.chargingStops[0].forecast, {
    availablePorts: 2, predictedPricePerKwh: 23.21
  });
});

test("simulator uses planned reserve, start, destination, power and INR price", async () => {
  const { simulateRoute } = await import("../components/voltway/lib/simulator.ts");
  const plan = { startingSoc: 90, reserveSoc: 12, vehicle: { batteryCapacityKwh: 75, maxChargingPowerKw: 50 } };
  const route = { plan, planningMode: "demo", finalSoc: 18, chargingStops: [{ arrivalSoc: 30, departureSoc: 70,
    chargingPowerKw: 50, pricePerKwh: 20 }] };
  assert.deepEqual(simulateRoute(route, 90, 1), { timeDelta: 0, costDelta: 0, lowestSOC: 18, isFeasible: true });
  assert.equal(simulateRoute(route, 80, 1).costDelta, 150);
  assert.equal(simulateRoute(route, 80, 1).timeDelta, 10);
  const unknownPrice = { ...route, planningMode: "normal", chargingStops: [
    { ...route.chargingStops[0], pricePerKwh: null }
  ] };
  assert.equal(simulateRoute(unknownPrice, 80, 1).costDelta, null);
  assert.equal(simulateRoute(unknownPrice, 80, 1).lowestSOC, 18);
  assert.equal(simulateRoute({ ...route, chargingStops: [] }, 80, 1).isFeasible, false);
  assert.equal(simulateRoute({ chargingStops: [] }, 90, 1), null);
});


test("station data preserves known connector, source power and synthetic provenance", async t => {
  const coordinates = { lat: 19.3, lng: 84.8 };
  const station = { id: "s1", name: "Charger", coordinates, maxPowerKw: 50, dataSource: "synthetic" };
  const mock = t.mock.method(globalThis, "fetch", () => Response.json({
    success: true, data: { stations: [{ station, distanceKm: 1 }] }
  }));
  const [nearby] = await api.getNearbyStations(19.3, 84.8);
  assert.equal(nearby.id, "s1");
  assert.deepEqual(nearby.location, coordinates);
  assert.equal(nearby.connectorType, "Unknown");
  assert.equal(nearby.listedPowerKW, undefined);
  assert.equal(nearby.speedKW, 50);
  assert.equal(nearby.isSynthetic, true);

  const listed = { ...station, connectorType: "Type 2", connectorTypes: ["Type 2", "CCS2"], sourcePowerKw: 50 };
  const route = {
    ...direct, stops: [{ station: listed, arrivalSoc: 25, departureSoc: 80, chargingMinutes: 20 }]
  };
  mock.mock.mockImplementation(() => Response.json({
    success: true, data: { bestRoute: route, alternatives: [] }
  }));
  const { routes } = await api.recommendRoute({ vehicle: { connectorType: "CCS2" } });
  assert.equal(routes[0].chargingStops[0].connectorType, "CCS2");
  assert.equal(routes[0].chargingStops[0].listedPowerKW, 50);
});

test("normal routes preserve unknown wait and cost and only display the partial duration", async t => {
  const route = {
    ...direct, planningMode: "normal", totalChargingCost: null, totalWaitMinutes: null,
    totalTravelMinutes: null, plannedMinutes: 105, stops: [{
      station: { id: "s1", name: "Charger" }, arrivalSoc: 25, departureSoc: 80,
      chargingMinutes: 20, chargingCost: null, waitMinutes: null,
      forecast: { availablePorts: 0, predictedPricePerKwh: 10 }
    }]
  };
  const { selectedRoute } = await recommend(t, route, [], {});
  assert.equal(selectedRoute.cost, "Unknown");
  assert.equal(selectedRoute.chargingCost, null);
  assert.equal(selectedRoute.waitMinutes, null);
  assert.equal(selectedRoute.totalTravelMinutes, null);
  assert.equal(selectedRoute.plannedMinutes, 105);
  assert.equal(selectedRoute.time, "1h 45m");
  assert.equal(selectedRoute.chargingStops[0].forecast, null);
  assert.equal(selectedRoute.chargingStops[0].arrivalSoc, 25);
});

test("normal model results keep provider ETA, modeled charging and posted tariffs separate", async t => {
  const postedQuote = { inrPerKwh: 18, sourceUrl: "https://example.com/charging" };
  const route = {
    ...direct, planningMode: "normal", providerDriveMinutes: 90, totalDriveMinutes: 103,
    totalTravelMinutes: null, totalWaitMinutes: null, totalChargingCost: 195,
    stops: [{
      station: { id: "s1", name: "Charger" }, chargingMinutes: 25, waitMinutes: null,
      availabilityState: "unknown", forecast: null, costBasis: "posted_quote", postedQuote,
    }],
  };
  const prediction = { basis: "simulation_bundle", simulationOnly: true };
  const { selectedRoute } = await recommend(t, route, [], { prediction });
  assert.deepEqual(selectedRoute.prediction, prediction);
  assert.equal(selectedRoute.planningMode, "normal");
  assert.equal(selectedRoute.providerDriveMinutes, 90);
  assert.equal(selectedRoute.totalDriveMinutes, 103);
  assert.equal(selectedRoute.waitMinutes, null);
  assert.equal(selectedRoute.chargingStops[0].chargingMinutes, 25);
  assert.equal(selectedRoute.chargingStops[0].availabilityState, "unknown");
  assert.equal(selectedRoute.chargingStops[0].forecast, null);
  assert.deepEqual(selectedRoute.chargingStops[0].postedQuote, postedQuote);
});

test("mixed route pool keeps each candidate's own model status", async t => {
  const requestedInputs = { vehicleId: "custom-ccs2", rain: false, ambientC: 30, payloadKg: 100, hvacKw: 0.97 };
  const modeled = { ...direct, prediction: { basis: "simulation_bundle", modelVersion: "v3" } };
  const fallback = { ...direct, id: "unsupported", prediction: { basis: "deterministic_demo", reason: "unsupported_station" } };
  const trip = await recommend(t, modeled, [fallback], {
    prediction: { basis: "mixed", requestedInputs, modeledRouteCount: 1, fallbackRouteCount: 1 },
  });
  assert.equal(trip.routes[0].prediction.basis, "simulation_bundle");
  assert.deepEqual(trip.routes[0].prediction.requestedInputs, requestedInputs);
  assert.equal(trip.routes[1].prediction.basis, "deterministic_demo");
  assert.equal(trip.routes[1].prediction.reason, "unsupported_station");
});

test("normal fallback reaches the results without treating unknown charging as zero", async t => {
  const prediction = {
    basis: "deterministic_demo", fallbackBasis: "deterministic_planner",
    reason: "unsupported_vehicle_or_assumptions",
  };
  const route = { ...direct, planningMode: "normal", totalChargingCost: null, totalWaitMinutes: null };
  const { selectedRoute } = await recommend(t, route, [], { prediction });
  assert.equal(selectedRoute.feasible, true);
  assert.equal(selectedRoute.planningMode, "normal");
  assert.deepEqual(selectedRoute.prediction, prediction);
  assert.equal(selectedRoute.chargingCost, null);
  assert.equal(selectedRoute.waitMinutes, null);
});

test("route mapping preserves simulation provenance and expected timestamps", async t => {
  const arrival = "2026-11-29T06:30:00+05:30";
  const departure = "2026-11-29T07:00:00+05:30";
  const destinationArrival = "2026-11-29T08:30:00+05:30";
  const prediction = {
    schemaVersion: 1, simulationOnly: true, basis: "simulation_bundle",
    energyBasis: "max_simulation_and_physics_floor",
  };
  const route = {
    ...direct, planningMode: "demo", expectedArrivalAt: destinationArrival, simulationTimelinePasses: 2,
    minimumArrivalSoc: 27, routeCategory: "recommended", weightedScore: 92,
    objectives: { timeMinutes: 180, cost: 400, batteryUsageKwh: 20, batteryUsagePercent: 47.6, waitTimeMinutes: 20 },
    roadLegs: [{ expectedArrivalAt: arrival, modelEnergyKwh: 1, physicsEnergyFloorKwh: 6, energyKwh: 6 },
      { expectedDepartureAt: departure }],
    stops: [{
      station: { id: "s1", name: "Charger" }, expectedArrivalAt: arrival, expectedDepartureAt: departure,
      forecast: {
        availablePorts: 0, predictedAvailabilityProbability: 0.2, predictedPricePerKwh: null,
        predictedOccupiedPorts: 1.2, modelWaitMinutes: 0, waitEstimateBasis: "deterministic_demo_baseline_stop",
      },
    }],
  };
  const { selectedRoute } = await recommend(t, route, [], { prediction });
  assert.deepEqual(selectedRoute.prediction, prediction);
  assert.equal(selectedRoute.expectedArrivalAt, destinationArrival);
  assert.equal(selectedRoute.simulationTimelinePasses, 2);
  assert.equal(selectedRoute.minimumArrivalSoc, 27);
  assert.equal(selectedRoute.routeCategory, "recommended");
  assert.equal(selectedRoute.weightedScore, 92);
  assert.deepEqual(selectedRoute.objectives, route.objectives);
  assert.equal(selectedRoute.roadLegs[0].physicsEnergyFloorKwh, 6);
  assert.equal(selectedRoute.roadLegs[0].expectedArrivalAt, selectedRoute.chargingStops[0].expectedArrivalAt);
  assert.equal(selectedRoute.roadLegs[1].expectedDepartureAt, selectedRoute.chargingStops[0].expectedDepartureAt);
  assert.deepEqual(selectedRoute.chargingStops[0].forecast, route.stops[0].forecast);
});

test("unsupported inference keeps the deterministic fallback reason and timeline", async t => {
  const prediction = {
    schemaVersion: 1, simulationOnly: true, basis: "deterministic_demo", reason: "unsupported_road_leg",
  };
  const expectedArrivalAt = "2026-11-29T08:30:00+05:30";
  const route = {
    ...direct, planningMode: "demo", expectedArrivalAt,
  };
  const { selectedRoute } = await recommend(t, route, [], { prediction });
  assert.deepEqual(selectedRoute.prediction, prediction);
  assert.equal(selectedRoute.expectedArrivalAt, expectedArrivalAt);
  assert.equal(selectedRoute.simulationTimelinePasses, undefined);
});

test("the frozen-road result keeps historical provenance even when trained inference falls back", async t => {
  const roadProvenance = {
    source: "frozen_osrm", provider: "osrm", profile: "driving", isRealtime: false,
    etaBasis: "historical_provider_estimate", geometryBasis: "approximate_waypoint_lines",
  };
  const prediction = { schemaVersion: 1, simulationOnly: true, basis: "deterministic_demo", reason: "bundle_unavailable" };
  const leg = {
    distanceKm: 100, durationMinutes: 90, energyKwh: 15, providerDriveMinutes: 90, routeSource: "frozen_osrm",
    provenance: { ...roadProvenance, sourceReceipt: "osrm-eastbound", legIndex: 2 },
  };
  const frozen = {
    ...direct, planningMode: "demo", routeSource: "frozen_osrm", roadProvenance,
    providerDriveMinutes: 90, roadLegs: [leg],
  };
  const frozenRoadScenario = {
    status: "available", id: "tirupati-kavali", source: "frozen_osrm", provider: "osrm",
    isRealtime: false, sourceReceipt: "osrm-eastbound", acquiredAt: "2026-11-28T10:47:54+00:00",
    geometryBasis: "approximate_waypoint_lines", candidatePool: "preset_corridor_only",
    referenceDistanceBasis: "sum_of_frozen_legs",
  };
  const { selectedRoute } = await recommend(t, frozen, [], { prediction, frozenRoadScenario });
  assert.equal(selectedRoute.approximateGeometry, true);
  assert.equal(selectedRoute.roadSource, "frozen_osrm");
  assert.equal(selectedRoute.providerDriveMinutes, 90);
  assert.deepEqual(selectedRoute.roadProvenance, roadProvenance);
  assert.deepEqual(selectedRoute.roadLegs, [leg]);
  assert.deepEqual(selectedRoute.prediction, prediction);
  assert.deepEqual(selectedRoute.frozenRoadScenario, frozenRoadScenario);
});

test("the unsupported frozen preset stays a blocked preview and a standard route lacks frozen provenance", async t => {
  const frozenRoadScenario = { status: "unavailable", reason: "unsupported_frozen_trip" };
  const preview = { ...direct, feasible: false, routeSource: "heuristic", planningMode: "demo" };
  const blocked = await recommend(t, preview, [], { frozenRoadScenario });
  assert.equal(blocked.selectedRoute.feasible, false);
  assert.equal(blocked.selectedRoute.approximateGeometry, true);
  assert.deepEqual(blocked.selectedRoute.frozenRoadScenario, frozenRoadScenario);

  const fetch = globalThis.fetch;
  fetch.mock.mockImplementation(() => Response.json({
    success: true, data: { bestRoute: direct, alternatives: [] },
  }));
  const { routes } = await api.recommendRoute({});
  assert.equal(routes[0].approximateGeometry, false);
  assert.equal(routes[0].frozenRoadScenario, undefined);
});

test("mapping keeps energy bounds, unknown estimates and an explicit backend reserve veto", async t => {
  const energy = { value: 40, low: 36, high: 44, source: "physics", as_of: "2026-11-29T00:00:00Z" };
  const unknown = { value: null, low: null, high: null, source: "unknown", as_of: null };
  const option = {
    ...direct, feasible: false, minimumArrivalSoc: 8, totalChargingCost: null, totalWaitMinutes: null,
    energyEstimateKwh: energy, chargingCostEstimateInr: unknown, waitEstimateMinutes: unknown,
    costRankingNote: "Charging cost is unknown. Routes with a known cost rank first.",
    roadLegs: [{ energyKwh: 40, energyEstimateKwh: energy, arrivalSoc: 8 }],
  };
  const trip = await recommend(t, option, [], { feasible: true });
  const [route] = trip.routes;
  assert.equal(route.feasible, false);
  assert.equal(route.minimumArrivalSoc, 8);
  assert.deepEqual(route.energyEstimateKwh, energy);
  assert.deepEqual(route.roadLegs[0].energyEstimateKwh, energy);
  assert.deepEqual(route.chargingCostEstimateInr, unknown);
  assert.deepEqual(route.waitEstimateMinutes, unknown);
  assert.equal(route.costRankingNote, option.costRankingNote);
});
