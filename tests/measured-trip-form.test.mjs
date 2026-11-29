import assert from 'node:assert/strict';
import { test } from 'node:test';
import { measuredTripFromForm } from '../components/voltway/lib/measuredTrip.ts';

function form() {
  const data = new FormData();
  for (const [key, value] of Object.entries({
    vehicleModel: 'tata-nexon-ev-45-india', departedAt: '2026-11-29T08:00', arrivedAt: '2026-11-29T11:00',
    startSoc: '80', endSoc: '42', distanceKm: '130', ambientC: '31', passengerCount: '2',
    energyAddedKwh: '0', waitMinutes: '0', amountPaidInr: '0',
    actualDrivingEnergyKwh: '18.3', drivingEnergyInstrument: 'trip_computer',
  })) data.set(key, value);
  data.set('consent', 'on');
  return data;
}

test('measured trip form preserves zero, unknown and India-time offsets', () => {
  const trip = measuredTripFromForm(form(), 'one-stop-route');
  assert.equal(trip.consent, true);
  assert.equal(trip.vehicleModel, 'tata-nexon-ev-45-india');
  assert.equal(trip.routeId, 'one-stop-route');
  assert.equal(trip.energyAddedKwh, 0);
  assert.equal(trip.actualDrivingEnergyKwh, 18.3);
  assert.equal(trip.drivingEnergyInstrument, 'trip_computer');
  assert.equal(trip.drivingEnergyUnit, 'kWh');
  assert.equal(trip.waitMinutes, 0);
  assert.equal(trip.amountPaidInr, 0);
  assert.equal(trip.stationId, null);
  assert.equal(trip.startOdometerKm, null);
  assert.equal(trip.departedAt, '2026-11-29T08:00+05:30');
  assert.equal(trip.acOn, false);
  assert.equal(trip.cargoLoadKg, null);
  assert.equal('phone' in trip, false);
});

test('measured trip form accepts the 30 kWh pilot code and rejects arbitrary text', () => {
  const data = form();
  data.set('vehicleModel', 'tata-nexon-ev-30-india');
  assert.equal(measuredTripFromForm(data, 'route').vehicleModel, 'tata-nexon-ev-30-india');
  for (const model of ['', 'Example Driver', 'constructor']) {
    data.set('vehicleModel', model);
    assert.throws(() => measuredTripFromForm(data, 'route'), /Choose a supported pilot vehicle model/);
  }
});

test('cargo weight preserves an observed zero', () => {
  const data = form();
  data.set('cargoLoadKg', '0');
  assert.equal(measuredTripFromForm(data, 'route').cargoLoadKg, 0);
});

test('charger energy does not fill an unknown driving-energy reading', () => {
  const data = form();
  data.delete('actualDrivingEnergyKwh');
  data.delete('drivingEnergyInstrument');
  data.set('energyAddedKwh', '12');
  const trip = measuredTripFromForm(data, 'route');
  assert.equal(trip.actualDrivingEnergyKwh, null);
  assert.equal(trip.drivingEnergyInstrument, null);
  assert.equal(trip.drivingEnergyUnit, null);
  assert.equal(trip.energyAddedKwh, 12);
});

test('measured trip form requires consent before submission', () => {
  const data = form();
  data.delete('consent');
  assert.throws(() => measuredTripFromForm(data, 'route'), /Consent is required/);
});
