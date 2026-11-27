import type { Route } from '../types';

export function simulateRoute(route: Route, startingSoc: number, consumptionFactor: number) {
  const plan = route.plan;
  if (!plan || route.finalSoc == null) return null;
  let baseline = plan.startingSoc;
  let charge = startingSoc;
  let lowest = charge;
  let minutes = 0;
  let cost = 0;
  for (const stop of route.chargingStops) {
    const arrival = Number(stop.SoCAtArrival);
    const departure = Number(stop.SoCAtDeparture);
    const price = stop.forecast?.predictedPricePerKwh;
    const power = Math.min(plan.vehicle.maxChargingPowerKw, stop.speedKW);
    if (!Number.isFinite(arrival) || !Number.isFinite(departure) || power <= 0 || price == null) return null;
    charge -= (baseline - arrival) * consumptionFactor;
    lowest = Math.min(lowest, charge);
    const target = Math.max(charge, departure);
    const deltaKwh = ((target - charge) - (departure - arrival)) * plan.vehicle.batteryCapacityKwh / 100;
    minutes += deltaKwh * 60 * 1.12 / power;
    cost += deltaKwh * price;
    baseline = departure;
    charge = target;
  }
  lowest = Math.min(lowest, charge - (baseline - route.finalSoc) * consumptionFactor);
  return { timeDelta: Math.round(minutes), costDelta: cost, lowestSOC: Number(lowest.toFixed(2)),
    isFeasible: lowest >= plan.reserveSoc - 1e-8 };
}
