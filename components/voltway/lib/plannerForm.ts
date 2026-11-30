import type { Vehicle } from '../types';
export const GENERIC_VEHICLE = { batteryCapacityKwh: 75, efficiencyKmPerKwh: 6.5, maxChargingPowerKw: 200, connectorType: 'CCS2' };
export function validatePlanner(origin: {lat:number;lng:number}|null, destination: {lat:number;lng:number}|null, vehicle: Vehicle & {currentSoC:number}, wait:string, price:string): string|null {
  if (!origin || !destination) return 'Choose a starting location and destination from the city list, then try again.';
  if (origin.lat === destination.lat && origin.lng === destination.lng) return 'Starting location and destination are the same. Choose a different destination.';
  if (!Number.isFinite(vehicle.currentSoC) || vehicle.currentSoC < 5 || vehicle.currentSoC > 100) return 'Battery level must be between 5% and 100%. Adjust the battery slider.';
  if (vehicle.currentSoC <= 10) return 'Starting battery must be above the 10% reserve. Increase the battery level before finding routes.';
  if (![vehicle.batteryCapacityKwh,vehicle.efficiencyKmPerKwh,vehicle.maxChargingPowerKw].every(v=>Number.isFinite(v)&&v>0)) return 'Enter positive usable battery, efficiency and maximum DC charging values in Vehicle & optional settings.';
  if (wait !== '' && (!Number.isFinite(Number(wait)) || Number(wait)<0 || Number(wait)>1440)) return 'Wait buffer must be between 0 and 1440 minutes. Correct it or leave it blank for Unknown.';
  if (price !== '' && (!Number.isFinite(Number(price)) || Number(price)<0)) return 'Charging rate must be zero or greater. Correct it or leave it blank for Unknown.';
  return null;
}
export function plannerFailure(error: unknown) {
  const message = error instanceof Error ? error.message : String(error);
  return /fetch|network|unreachable|ECONN|503|502|Failed to calculate/i.test(message)
    ? 'The planner service could not be reached. Check your connection and service status, then try Find Routes again.' : message;
}
export function planningOptions(demo:boolean,wait:string,price:string) {
  return demo ? {mode:'demo' as const} : {mode:'normal' as const,assumedWaitMinutesPerStop:wait===''?null:Number(wait),assumedPriceInrPerKwh:price===''?null:Number(price)};
}
