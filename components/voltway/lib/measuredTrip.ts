import type { MeasuredTripInput } from '@/lib/types';
import pilotVehicles from '../../../data/measured-trip-vehicles.json' with { type: 'json' };

export { pilotVehicles };

function isPilotVehicle(value: unknown): value is MeasuredTripInput['vehicleModel'] {
  return typeof value === 'string' && Object.hasOwn(pilotVehicles, value);
}

export function measuredTripFromForm(data: FormData, routeId: string, recommendationId: string): MeasuredTripInput {
  const required = (name: string) => {
    const value = String(data.get(name) ?? '').trim();
    if (!value) throw new Error(`Enter ${name}.`);
    return value;
  };
  const number = (name: string) => Number(required(name));
  const optionalNumber = (name: string) => {
    const value = String(data.get(name) ?? '').trim();
    return value === '' ? null : Number(value);
  };
  const time = (name: string) => `${required(name)}+05:30`;
  const optionalTime = (name: string) => {
    const value = String(data.get(name) ?? '').trim();
    return value ? `${value}+05:30` : null;
  };
  if (!data.has('consent')) throw new Error('Consent is required.');
  if (!recommendationId) throw new Error('A saved predeparture plan is required.');
  const vehicleModel = data.get('vehicleModel');
  if (!isPilotVehicle(vehicleModel)) throw new Error('Choose a supported pilot vehicle model.');
  const drivingEnergyKwh = optionalNumber('actualDrivingEnergyKwh');
  const instrument = String(data.get('drivingEnergyInstrument') ?? '').trim();
  const charged = data.get('charged');
  return {
    consent: true, vehicleModel, routeId, recommendationId,
    departedAt: time('departedAt'), arrivedAt: time('arrivedAt'),
    startSoc: optionalNumber('startSoc'), endSoc: optionalNumber('endSoc'),
    startOdometerKm: optionalNumber('startOdometerKm'),
    endOdometerKm: optionalNumber('endOdometerKm'),
    distanceKm: optionalNumber('distanceKm'),
    actualDrivingEnergyKwh: drivingEnergyKwh,
    drivingEnergyInstrument: instrument ? instrument as MeasuredTripInput['drivingEnergyInstrument'] : null,
    drivingEnergyUnit: drivingEnergyKwh === null ? null : 'kWh',
    charged: charged === 'yes' ? true : charged === 'no' ? false : null,
    energyAddedKwh: optionalNumber('energyAddedKwh'),
    chargingStartedAt: optionalTime('chargingStartedAt'),
    chargingEndedAt: optionalTime('chargingEndedAt'),
    waitMinutes: optionalNumber('waitMinutes'),
    amountPaidInr: optionalNumber('amountPaidInr'),
    stationId: String(data.get('stationId') ?? '').trim() || null,
    ambientC: number('ambientC'), acOn: data.has('acOn'), passengerCount: number('passengerCount'),
    cargoLoadKg: optionalNumber('cargoLoadKg'),
  };
}
