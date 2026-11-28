import type { Route } from '../types';

export function simulateRoute(route: Route, startingSoc: number, consumptionFactor: number) {
  const plan = route.plan;
  if (!plan || route.finalSoc == null) return null;
  let baseline = plan.startingSoc;
  let charge = startingSoc;
  let lowest = charge;
  let minutes = 0;
  let cost: number | null = 0;
  const chargingFactor = route.assumptions?.chargingTimeFactor ?? 1.12;
  const billingEfficiency = route.planningMode === "demo" ? 1 : route.assumptions?.billingEfficiency ?? 0.90;
  const capacity = plan.vehicle.batteryCapacityKwh;
  for (const stop of route.chargingStops) {
    const arrival = stop.arrivalSoc;
    const departure = stop.departureSoc;
    const price = stop.pricePerKwh;
    const power = stop.chargingPowerKw;
    if (arrival == null || departure == null || power == null || power <= 0) return null;
    charge -= (baseline - arrival) * consumptionFactor;
    lowest = Math.min(lowest, charge);
    const target = Math.max(charge, departure);
    const priorKwh = (departure - arrival) * capacity / 100;
    const newKwh = (target - charge) * capacity / 100;
    const chargeMinutes = (energy: number) => Math.ceil(energy * 60 * chargingFactor / power);
    minutes += chargeMinutes(newKwh) - chargeMinutes(priorKwh);
    if (cost !== null && (priorKwh > 0 || newKwh > 0)) {
      const fees = (stop.postedQuote?.sessionFeeInr ?? 0) + (stop.postedQuote?.parkingFeeInr ?? 0);
      cost = price == null ? null : cost + (newKwh - priorKwh) * price / billingEfficiency
        + (Number(newKwh > 0) - Number(priorKwh > 0)) * fees;
    }
    baseline = departure;
    charge = target;
  }
  lowest = Math.min(lowest, charge - (baseline - route.finalSoc) * consumptionFactor);
  return { timeDelta: minutes, costDelta: cost, lowestSOC: Number(lowest.toFixed(2)),
    isFeasible: lowest >= plan.reserveSoc - 1e-8 };
}
