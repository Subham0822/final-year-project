import { Route } from "../types";

export interface RouteInsight {
  type: "efficiency" | "tradeoff" | "risk" | "optimization";
  title: string;
  description: string;
  severity: "low" | "medium" | "high";
}

export interface RouteAnalysis {
  efficiencyScore: number;
  confidenceScore: number;
  confidenceReason: string;
  riskLevel: "Low" | "Medium" | "High";
  chargingDependency: number; // 0-100
  timeCostTradeoff: string;
  summary: string;
  insights: RouteInsight[];
}

export function analyzeRoutes(selectedRoute: Route, allRoutes: Route[]): RouteAnalysis {
  const viableRoutes = allRoutes.filter(route => route.feasible === true);
  const fastest = Math.min(selectedRoute.plannedMinutes, ...viableRoutes.map(route => route.plannedMinutes));
  const timeDifference = Math.round(selectedRoute.plannedMinutes - fastest);
  const timeScore = selectedRoute.plannedMinutes > 0 ? fastest / selectedRoute.plannedMinutes : 1;

  const selectedCost = selectedRoute.chargingCost;
  const comparableCosts = viableRoutes.map(route => route.chargingCost);
  const lowestCost = selectedCost !== null && comparableCosts.length > 1 && comparableCosts.every(cost => cost !== null)
    ? Math.min(selectedCost, ...comparableCosts)
    : null;
  const costScore = lowestCost !== null && selectedCost !== null
    ? selectedCost === 0 ? 1 : lowestCost / selectedCost
    : null;
  const efficiencyScore = Math.round(costScore === null ? 100 * timeScore : 60 * timeScore + 40 * costScore);

  const arrivals = [selectedRoute.finalSoc, ...selectedRoute.chargingStops.map(stop => stop.arrivalSoc)]
    .filter((soc): soc is number => soc != null);
  const lowestSoc = arrivals.length ? Math.min(...arrivals) : null;
  const reserve = selectedRoute.plan?.reserveSoc;
  const margin = lowestSoc !== null && reserve !== undefined ? lowestSoc - reserve : null;
  const riskLevel = margin === null || margin <= 2 ? "High" : margin <= 8 ? "Medium" : "Low";
  const stops = selectedRoute.chargingStops.length;
  const confidenceScore = Math.max(10, Math.round(100 - (margin === null ? 40 : Math.max(0, 15 - margin) * 2)
    - Math.max(0, stops - 2) * 5 - (selectedRoute.approximateGeometry ? 20 : 0)));
  const confidenceReason = lowestSoc !== null
    ? `The lowest modeled arrival charge is ${lowestSoc.toFixed(1)}%.`
    : "Arrival charge is unknown.";
  const chargingDependency = selectedRoute.distanceKm > 0
    ? Math.min(100, Math.round(stops * 20000 / selectedRoute.distanceKm))
    : 0;

  const comparableTime = selectedRoute.totalTravelMinutes === null || viableRoutes.some(route => route.totalTravelMinutes === null)
    ? "driving and charging time before unknown waits"
    : "planned time";
  const timeComparison = viableRoutes.length < 2 ? `${selectedRoute.time} in ${comparableTime}.`
    : timeDifference === 0 ? `Shortest ${comparableTime} among these options.`
    : `${timeDifference} min above the shortest ${comparableTime}.`;
  const costComparison = lowestCost !== null && selectedCost !== null
    ? ` Estimated charging cost is ₹${(selectedCost - lowestCost).toFixed(2)} above the lowest estimate.`
    : selectedCost === null ? " Charging cost is unknown." : "";

  const insights: RouteInsight[] = [{
    type: "risk",
    title: "Modeled battery margin",
    description: confidenceReason,
    severity: riskLevel === "High" ? "high" : riskLevel === "Medium" ? "medium" : "low"
  }];
  if (stops > 0) {
    insights.push({
      type: "optimization",
      title: "Charging stops",
      description: selectedRoute.planningMode === "demo"
        ? "Station availability, waits and rates are simulated for this demo."
        : "Stop durations use listed connector power and your vehicle assumptions. Availability at arrival is unknown.",
      severity: "low"
    });
  }

  return {
    efficiencyScore,
    confidenceScore,
    confidenceReason,
    riskLevel,
    chargingDependency,
    timeCostTradeoff: timeComparison + costComparison,
    summary: confidenceReason + " " + timeComparison + costComparison,
    insights
  };
}
