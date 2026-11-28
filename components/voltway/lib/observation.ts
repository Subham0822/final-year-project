import type { LegObservation, RouteFeedbackPayload } from '@/lib/types';

export const legMeasurements = [
  ['departureSoc', 'Departure battery (%)', 100],
  ['arrivalSoc', 'Arrival battery (%)', 100],
  ['batteryUsedKwh', 'Battery used (kWh)', undefined],
  ['waitMinutes', 'Queue time (minutes)', undefined],
  ['billedKwh', 'Energy billed (kWh)', undefined],
  ['billedInr', 'Amount billed (₹)', undefined],
] as const;

export function getObservation(data: FormData, legCount: number): RouteFeedbackPayload['observation'] {
  const source = data.get('legSource');
  if (!data.has('legConsent') || (source !== 'measured' && source !== 'synthetic')) return undefined;
  const actualLegs: LegObservation[] = [];
  for (let legIndex = 0; legIndex < legCount; legIndex++) {
    const leg: LegObservation = { legIndex };
    for (const key of ['departedAt', 'arrivedAt'] as const) {
      const value = data.get(`leg-${legIndex}-${key}`);
      if (typeof value === 'string' && value) leg[key] = `${value}+05:30`;
    }
    for (const [key] of legMeasurements) {
      const value = data.get(`leg-${legIndex}-${key}`);
      if (typeof value === 'string' && value) leg[key] = Number(value);
    }
    if (Object.keys(leg).length > 1) actualLegs.push(leg);
  }
  const journeyId = String(data.get('journeyId') ?? '').trim() || undefined;
  return { consent: true, journeyId, source, country: 'IN', actualLegs };
}
