import type { RouteRequest, Vehicle } from "../types";

export const SIMULATION_PRESET = {
  // Exact requested coordinates in data/india-reference-evidence.2026-11-28.1.json (osrm-eastbound).
  origin: { label: "Statiq Marasa Sarovar Tirupati Station", lat: 13.656372, lng: 79.435998 },
  destination: { label: "Kavali Police Fuel Station", lat: 14.912063, lng: 79.980796 },
  startingSoc: 65,
  departure: "2026-11-29T05:00",
};

export const SIMULATION_CAPACITIES = [40, 42, 44] as const;
export const ENERGY_SPREAD = 0.10;
type SimulationCapacity = typeof SIMULATION_CAPACITIES[number];

export type PlanningOptions =
  | ({ mode: "normal" } & Pick<RouteRequest, "assumedWaitMinutesPerStop" | "assumedPriceInrPerKwh">)
  | { mode: "demo" }
  | {
      mode: "simulation";
      usePreset: boolean;
      capacity: SimulationCapacity;
      ranking: RouteRequest["mode"];
      rain: boolean;
      ambientC: number;
      payloadKg: number;
    };

export function simulationHvacKw(ambientC: number, rain: boolean): number {
  return Number((Math.max(0.2, 0.25 + 0.09 * (ambientC - 22)) + (rain ? 0.25 : 0)).toFixed(5));
}

export function makePlanningRequest(
  origin: RouteRequest["origin"] | null,
  destination: RouteRequest["destination"] | null,
  departure: string,
  vehicle: Vehicle & { currentSoC: number },
  options: PlanningOptions,
): RouteRequest {
  const simulation = options.mode === "simulation" ? options : null;
  if (simulation?.usePreset) {
    ({ origin, destination } = SIMULATION_PRESET);
  }

  if (!origin || !destination || (origin.lat === destination.lat && origin.lng === destination.lng)) {
    throw new Error("Select a valid origin and a different destination.");
  }

  const departureTime = departure ? departure + "+05:30" : new Date().toISOString();
  const departureYear = Number(departureTime.split("-")[0]);
  if (!Number.isFinite(Date.parse(departureTime)) || (simulation && (departureYear < 2 || departureYear > 9998))) {
    throw new Error("Enter a valid departure date and time in India time.");
  }

  const reserveSoc = simulation ? 15 : 10;
  if (!Number.isFinite(vehicle.currentSoC) || vehicle.currentSoC <= reserveSoc || vehicle.currentSoC > 100) {
    throw new Error(`Starting battery level must be above the ${reserveSoc}% reserve and at most 100%.`);
  }

  const request: RouteRequest = {
    origin,
    destination,
    vehicle: {
      batteryCapacityKwh: Number(vehicle.batteryCapacityKwh),
      efficiencyKmPerKwh: Number(vehicle.efficiencyKmPerKwh),
      maxChargingPowerKw: Number(vehicle.maxChargingPowerKw),
      connectorType: vehicle.connectorType,
      ...(vehicle.k_energy === undefined ? {} : { k_energy: vehicle.k_energy }),
    },
    departureTime,
    startingSoc: Number(vehicle.currentSoC),
    reserveSoc,
    safetyBufferSoc: 5,
    energySpread: ENERGY_SPREAD,
    mode: "balanced",
    simulationScenario: "baseline",
    planningMode: options.mode === "normal" ? "normal" : "demo",
    assumedWaitMinutesPerStop: options.mode === "normal" ? options.assumedWaitMinutesPerStop : null,
    assumedPriceInrPerKwh: options.mode === "normal" ? options.assumedPriceInrPerKwh : null,
    syntheticWaitPrice: options.mode === "normal",
  };

  if (simulation) {
    const { capacity, ranking, rain, ambientC, payloadKg } = simulation;
    if (!Number.isFinite(ambientC) || ambientC < 21 || ambientC > 40 ||
        !Number.isFinite(payloadKg) || payloadKg < 70 || payloadKg > 330) {
      throw new Error("Enter a simulation temperature of 21–40 °C and a payload of 70–330 kg.");
    }
    request.mode = ranking;
    request.vehicle = {
      batteryCapacityKwh: capacity,
      efficiencyKmPerKwh: 1000 / 150,
      maxChargingPowerKw: 60,
      connectorType: "CCS2",
    };
    request.simulationInference = {
      vehicleId: "tata-nexon-ev-45-india",
      rain,
      ambientC,
      payloadKg,
      hvacKw: simulationHvacKw(ambientC, rain),
    };
  }

  return request;
}
