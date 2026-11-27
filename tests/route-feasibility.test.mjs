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
    ...direct, totalWaitMinutes: 25, stops: [{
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
