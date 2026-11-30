import React, { useState } from 'react';
import type { Route } from '../types';
import { api } from '../lib/api';
import { measuredTripFromForm, pilotVehicles } from '../lib/measuredTrip';

const exclusionText = new Map([
  ['missingDrivingEnergyOrSocAndDistance', 'Measured driving kWh with its instrument, or both battery percentages and distance'],
  ['unknownChargingStatus', 'Whether the vehicle charged during the trip'],
  ['missingChargingField:stationId', 'Charging station'],
  ['missingChargingField:chargingStartedAt', 'Charging start'],
  ['missingChargingField:chargingEndedAt', 'Charging end'],
  ['missingChargingField:energyAddedKwh', 'Energy added'],
  ['missingChargingField:waitMinutes', 'Wait time'],
  ['missingChargingField:amountPaidInr', 'Amount paid'],
]);

export function MeasuredTripForm({ route, recommendationId }: { route: Route; recommendationId?: string }) {
  const [message, setMessage] = useState('');
  const [saving, setSaving] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!recommendationId) return;
    setSaving(true);
    setMessage('');
    try {
      const record = await api.submitMeasuredTrip(
        measuredTripFromForm(new FormData(event.currentTarget), route.id, recommendationId),
      );
      const readback = await api.getMeasuredTrip(record.id);
      if (readback.id !== record.id || readback.recommendationId !== recommendationId || readback.routeId !== route.id) {
        throw new Error('Could not verify the saved trip and its plan.');
      }
      const missing = readback.exclusionReasons?.map(reason => exclusionText.get(reason) ?? reason).join(', ');
      const assessment = readback.usable
        ? 'Readings meet the pilot capture criteria. A custodian must verify the unique journey and slot before counting it.'
        : `Excluded from the pilot tally. Please record ${missing || 'the missing readings'}.`;
      setMessage(`Trip saved and read back. Record ID: ${readback.id}. ${assessment}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Trip could not be saved.');
    } finally {
      setSaving(false);
    }
  }
  const field = (name: string, label: string, required = false, type = 'number') => (
    <label className="block text-sm">{label}
      <input name={name} type={type} required={required} step={type === 'number' ? 'any' : undefined}
        className="mt-1 block w-full rounded border p-2" disabled={saving} />
    </label>
  );
  if (!recommendationId) return <section id="pilot-form" className="vr-card" aria-labelledby="pilot-title">
    <h2 id="pilot-title">Log a trip (pilot form)</h2>
    <p className="text-sm text-amber-800">Open the route results saved before departure to log this trip. A saved plan ID is required.</p>
  </section>;

  return <section id="pilot-form" className="vr-card" aria-labelledby="pilot-title">
    <h2 id="pilot-title">Log a trip (pilot form)</h2>
    <p className="mb-3 text-sm">Enter only actual readings after the trip. Do not enter names, phone numbers, number plates or exact home locations. Blank means unknown; enter 0 only when observed.</p>
    <p className="mb-3 text-xs">Selected route: {route.name}</p>
    <p className="mb-3 break-all text-xs">Saved plan ID: {recommendationId}</p>
    <form onSubmit={submit} aria-busy={saving} className="grid gap-3">
      <label className="text-sm">Vehicle model and trim
        <select name="vehicleModel" required defaultValue="" className="mt-1 block w-full rounded border p-2" disabled={saving}>
          <option value="" disabled>Select your vehicle</option>
          {Object.entries(pilotVehicles).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
        </select>
      </label>
      <div className="grid gap-2 sm:grid-cols-2">{field('departedAt', 'Departure (India time)', true, 'datetime-local')}{field('arrivedAt', 'Arrival (India time)', true, 'datetime-local')}</div>
      <div className="grid grid-cols-2 gap-2">{field('startSoc', 'Start battery (%)')}{field('endSoc', 'End battery (%)')}</div>
      <p className="text-xs">For the pilot, enter measured driving kWh with its instrument or both battery percentages and the distance. You can enter both odometer readings in place of distance.</p>
      <div className="grid grid-cols-2 gap-2">{field('distanceKm', 'Distance driven (km)')}{field('startOdometerKm', 'Start odometer (km)')}{field('endOdometerKm', 'End odometer (km)')}</div>
      <p className="text-xs">Driving battery energy is optional. Enter a net battery kWh reading from the vehicle or meter and identify the instrument. Do not use charger energy or a calculation from battery percentage.</p>
      <div className="grid grid-cols-2 gap-2">
        {field('actualDrivingEnergyKwh', 'Net driving battery energy (kWh)')}
        <label className="text-sm">Energy instrument
          <select name="drivingEnergyInstrument" className="mt-1 block w-full rounded border p-2" disabled={saving}>
            <option value="">No driving energy reading</option>
            <option value="trip_computer">Vehicle trip computer</option>
            <option value="bms">Battery management system</option>
            <option value="cumulative_meter">Battery cumulative meter</option>
            <option value="unknown">Instrument unknown</option>
          </select>
        </label>
      </div>
      <div className="grid grid-cols-2 gap-2">{field('ambientC', 'Outside temperature (°C)', true)}{field('passengerCount', 'Passengers', true)}</div>
      {field('cargoLoadKg', 'Luggage and cargo weight (kg, if known)')}
      <label className="text-sm"><input type="checkbox" name="acOn" disabled={saving} /> AC on during trip</label>
      <label className="text-sm">Did you charge during the trip?
        <select name="charged" defaultValue="" className="mt-1 block w-full rounded border p-2" disabled={saving}>
          <option value="">Unknown</option>
          <option value="no">No</option>
          <option value="yes">Yes</option>
        </select>
      </label>
      <p className="text-xs">Charging trips need the station, start and end times, energy added, wait time and amount paid to count toward the pilot.</p>
      <label className="text-sm">Charging station
        <select name="stationId" className="mt-1 block w-full rounded border p-2" disabled={saving}>
          <option value="">Unknown or no charging</option>
          {route.chargingStops.map(stop => <option key={stop.id} value={stop.id}>{stop.name}</option>)}
        </select>
      </label>
      <div className="grid gap-2 sm:grid-cols-2">{field('chargingStartedAt', 'Charging start (India time)', false, 'datetime-local')}{field('chargingEndedAt', 'Charging end (India time)', false, 'datetime-local')}{field('energyAddedKwh', 'Energy added (kWh)')}{field('waitMinutes', 'Wait (minutes)')}{field('amountPaidInr', 'Amount paid (₹)')}</div>
      <p className="text-sm text-amber-800">You can save a trip with missing pilot readings. It will be excluded from the pilot tally.</p>
      <label className="text-sm"><input name="consent" type="checkbox" required disabled={saving} /> I consent to store these trip readings for model evaluation.</label>
      <button type="submit" disabled={saving} className="rounded bg-blue-600 p-2 font-semibold text-white">{saving ? 'Saving…' : 'Save trip record'}</button>
      {message && <p role="status" className="break-words text-sm">{message}</p>}
    </form>
  </section>;
}
