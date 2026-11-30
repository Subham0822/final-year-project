import type { Route } from '../types';

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const soc = (v: unknown): v is number => finite(v) && v >= 0 && v <= 100;

export function batteryInsight(route: Route) {
  const lowest = soc(route.minimumArrivalSoc) ? route.minimumArrivalSoc : null;
  const reserve = soc(route.plan?.reserveSoc) ? route.plan.reserveSoc : null;
  const margin = lowest !== null && reserve !== null ? lowest - reserve : null;
  // The frontend never promotes a route based on a positive derived margin.
  const status = route.feasible === false ? 'Infeasible' : route.feasible === true ? 'Feasible according to planner' : 'Feasibility Unknown';
  return { lowest, reserve, margin, status };
}

export function energyInsight(route: Route) {
  const estimate = route.energyEstimateKwh;
  const point = finite(estimate?.value) && estimate.value >= 0 ? estimate.value : null;
  const low = finite(estimate?.low) && estimate.low >= 0 ? estimate.low : null;
  const high = finite(estimate?.high) && estimate.high >= 0 ? estimate.high : null;
  const consistent = point !== null && low !== null && high !== null && low <= point && point <= high;
  const missing = [point === null && 'central estimate', low === null && 'lower bound', high === null && 'upper bound'].filter(Boolean) as string[];
  const marker = consistent && high > low ? 100 * (point - low) / (high - low) : null;
  const legs = route.roadLegs;
  const allLegUpperBounds = !!legs?.length && legs.every(leg => finite(leg.energyEstimateKwh?.high) && leg.energyEstimateKwh.high >= 0);
  return { point, low, high, consistent, missing, marker, allLegUpperBounds };
}
