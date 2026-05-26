import { Route, Station } from '../types';

export interface SimulationResult {
  modifiedRoute: Route;
  timeDelta: number; // minutes
  costDelta: number; // dollars
  stopsDelta: number;
  isFeasible: boolean;
  lowestSOC: number;
}

export function simulateRoute(
  originalRoute: Route,
  newStartingSOC: number,
  efficiencyFactor: number // 1.0 = normal, 1.2 = 20% more consumption
): SimulationResult {
  const modifiedStops: Station[] = [];
  let currentSOC = newStartingSOC;
  let totalTimeImpact = 0;
  let totalCostImpact = 0;
  let stopsNeeded = 0;
  let lowestSOC = newStartingSOC;
  let isFeasible = true;
  const parsePercent = (value: string | undefined, fallback: number) => {
    const parsed = parseInt(value || "", 10);
    return Number.isNaN(parsed) ? fallback : parsed;
  };

  // Simulate the journey through each stop
  // In a real app, we'd calculate the distance between stops. 
  // Here we'll derive the drain based on the original route's SoC drops.
  
  for (let i = 0; i < originalRoute.chargingStops.length; i++) {
    const originalStop = originalRoute.chargingStops[i];
    const prevSOC = i === 0 ? 80 : parsePercent(originalRoute.chargingStops[i-1].SoCAtDeparture, 80); // Assuming 80 as default start for original
    const arrivalSOC = parsePercent(originalStop.SoCAtArrival, 15);
    const originalDrain = prevSOC - arrivalSOC;
    
    // Apply efficiency factor to drain
    const newDrain = originalDrain * efficiencyFactor;
    currentSOC -= newDrain;
    
    if (currentSOC < lowestSOC) lowestSOC = currentSOC;
    
    // Check feasibility (if SOC < 0 we fail, though we'll show "High Risk")
    if (currentSOC < 0) isFeasible = false;
    
    // Charging logic: If current SOC is lower than original, we need to charge more
    const targetDepartureSOC = parsePercent(originalStop.SoCAtDeparture, 80);
    const originalChargeAmout = targetDepartureSOC - arrivalSOC;
    let newChargeAmount = targetDepartureSOC - currentSOC;
    
    // Limit to 100%
    if (newChargeAmount < 0) newChargeAmount = 0;
    
    // Time impact: Assume 250kW average charging
    // Let's simplify: 1% SoC = ~1 minute of charging at high speed nodes
    const chargeTimeDifference = newChargeAmount - originalChargeAmout;
    totalTimeImpact += chargeTimeDifference;
    
    // Cost impact: Assume $0.40 per % SOC
    totalCostImpact += (chargeTimeDifference * 0.4);
    
    modifiedStops.push({
      ...originalStop,
      SoCAtArrival: Math.max(0, Math.round(currentSOC)).toString(),
      SoCAtDeparture: targetDepartureSOC.toString(),
      stopDuration: `${Math.max(5, parsePercent(originalStop.stopDuration, 20) + chargeTimeDifference)}m`
    });
    
    currentSOC = targetDepartureSOC;
    stopsNeeded++;
  }

  // Final stretch to destination
  const lastStopSOC = modifiedStops.length > 0 
    ? parsePercent(modifiedStops[modifiedStops.length - 1].SoCAtDeparture, 80)
    : 80;
  const originalLastDrain = lastStopSOC - 15; // Assume original arrived at 15%
  const newLastDrain = originalLastDrain * efficiencyFactor;
  currentSOC = lastStopSOC - newLastDrain;
  
  if (currentSOC < lowestSOC) lowestSOC = currentSOC;
  if (currentSOC < 0) isFeasible = false;

  return {
    modifiedRoute: {
      ...originalRoute,
      chargingStops: modifiedStops
    },
    timeDelta: Math.round(totalTimeImpact),
    costDelta: totalCostImpact,
    stopsDelta: 0, // In this simple simulation, we keep stops fixed but vary duration
    isFeasible,
    lowestSOC: Math.round(lowestSOC)
  };
}
