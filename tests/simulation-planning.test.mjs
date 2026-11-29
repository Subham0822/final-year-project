import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { api } from "../components/voltway/lib/api.ts";
import { makePlanningRequest, SIMULATION_PRESET } from "../components/voltway/lib/planningRequest.ts";

const vehicle = {
  batteryCapacityKwh: 75, efficiencyKmPerKwh: 6.5, maxChargingPowerKw: 200,
  connectorType: "CCS2", currentSoC: 65,
};
const simulation = {
  mode: "simulation", usePreset: true, capacity: 42, ranking: "cheapest",
  rain: true, ambientC: 30.05, payloadKg: 100,
};
const { origin, destination, departure } = SIMULATION_PRESET;

test("the simulation preset uses real frozen endpoints and posts an offset-aware, supported request", async t => {
  const evidence = JSON.parse(readFileSync(new URL("../data/india-reference-evidence.2026-11-28.1.json", import.meta.url)));
  const route = evidence.routes["osrm-eastbound"];
  const waypoints = new URL(route.requestUrl).pathname.split("/").at(-1).split(";");
  const pin = id => waypoints[route.waypoints.findIndex(waypoint => waypoint.id === id)];
  assert.equal(`${origin.lng},${origin.lat}`, pin("statiq-6764"));
  assert.equal(`${destination.lng},${destination.lat}`, pin("statiq-8800"));

  const request = makePlanningRequest(null, null, departure, vehicle, simulation);
  const fetch = t.mock.method(globalThis, "fetch", () => Response.json({
    success: true, data: { bestRoute: null, alternatives: [] },
  }));
  await api.recommendRoute(request);
  const [url, { body }] = fetch.mock.calls[0].arguments;
  const posted = JSON.parse(body);
  assert.equal(url, "/api/route/recommend");
  assert.equal(posted.planningMode, "demo");
  assert.equal(posted.simulationScenario, "baseline");
  assert.equal(posted.mode, "cheapest");
  assert.equal(posted.departureTime, "2026-11-29T05:00+05:30");
  assert.deepEqual(posted.origin, origin);
  assert.deepEqual(posted.destination, destination);
  assert.deepEqual(posted.vehicle, {
    batteryCapacityKwh: 42, efficiencyKmPerKwh: 1000 / 150,
    maxChargingPowerKw: 60, connectorType: "CCS2",
  });
  assert.equal(posted.startingSoc, 65);
  assert.equal(posted.reserveSoc, 15);
  assert.equal(posted.energySpread, 0.10);
  assert.deepEqual(posted.simulationInference, {
    vehicleId: "tata-nexon-ev-45-india", rain: true, ambientC: 30.05, payloadKg: 100, hvacKw: 1.2245,
  });
});

test("standard and baseline demo keep their own assumptions without requesting the model", () => {
  const standard = makePlanningRequest(origin, destination, departure, vehicle, {
    mode: "normal", assumedWaitMinutesPerStop: 0, assumedPriceInrPerKwh: 24,
  });
  const demo = makePlanningRequest(origin, destination, departure, vehicle, { mode: "demo" });
  assert.equal(standard.planningMode, "normal");
  assert.equal(standard.assumedWaitMinutesPerStop, 0);
  assert.equal(standard.assumedPriceInrPerKwh, 24);
  assert.equal(demo.planningMode, "demo");
  assert.equal(demo.assumedWaitMinutesPerStop, null);
  for (const trip of [standard, demo]) {
    assert.equal(trip.vehicle.batteryCapacityKwh, 75);
    assert.equal(trip.reserveSoc, 10);
    assert.equal(trip.energySpread, 0.10);
    assert.equal(trip.simulationInference, undefined);
  }
});

test("simulation validates the reserve and scenario inputs before posting", () => {
  assert.throws(() => makePlanningRequest(null, null, departure, { ...vehicle, currentSoC: 15 }, simulation), /15% reserve/);
  assert.throws(() => makePlanningRequest(null, null, departure, vehicle, { ...simulation, payloadKg: 0 }), /70–330 kg/);
  assert.throws(() => makePlanningRequest(null, null, "9999-01-01T18:00", vehicle, simulation), /valid departure/);
});
