import React, { useState } from 'react';
import type { Route } from '../types';
import { api } from '../lib/api';
import { measuredTripFromForm, pilotVehicles } from '../lib/measuredTrip';

export function MeasuredTripForm({ route }: { route: Route }) {
  const [message, setMessage] = useState('');
  const [saving, setSaving] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage('');
    try {
      const record = await api.submitMeasuredTrip(measuredTripFromForm(new FormData(event.currentTarget), route.id));
      const readback = await api.getMeasuredTrip(record.id);
      if (readback.id !== record.id) throw new Error('Saved trip could not be read back.');
      setMessage(`Trip saved and read back. Record ID: ${record.id}`);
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
  return <section className="mt-6 rounded-lg border bg-white p-4">
    <h3 className="mb-2 text-lg font-bold">Log a measured trip</h3>
    <p className="mb-3 text-sm">Enter only actual readings after the trip. Do not enter names, phone numbers, number plates or exact home locations. Blank means unknown; enter 0 only when observed.</p>
    <p className="mb-3 text-xs">Selected route: {route.name}</p>
    <form onSubmit={submit} className="grid gap-3">
      <label className="text-sm">Vehicle model and trim
        <select name="vehicleModel" required defaultValue="" className="mt-1 block w-full rounded border p-2" disabled={saving}>
          <option value="" disabled>Select your vehicle</option>
          {Object.entries(pilotVehicles).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-2">{field('departedAt', 'Departure (India time)', true, 'datetime-local')}{field('arrivedAt', 'Arrival (India time)', true, 'datetime-local')}</div>
      <div className="grid grid-cols-2 gap-2">{field('startSoc', 'Start battery (%)', true)}{field('endSoc', 'End battery (%)', true)}</div>
      <p className="text-xs">Enter distance, or both odometer readings.</p>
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
      <p className="text-xs">Charging fields are optional for a direct trip.</p>
      <label className="text-sm">Charging station
        <select name="stationId" className="mt-1 block w-full rounded border p-2" disabled={saving}>
          <option value="">Unknown or no charging</option>
          {route.chargingStops.map(stop => <option key={stop.id} value={stop.id}>{stop.name}</option>)}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-2">{field('chargingStartedAt', 'Charging start (India time)', false, 'datetime-local')}{field('chargingEndedAt', 'Charging end (India time)', false, 'datetime-local')}{field('energyAddedKwh', 'Energy added (kWh)')}{field('waitMinutes', 'Wait (minutes)')}{field('amountPaidInr', 'Amount paid (₹)')}</div>
      <label className="text-sm"><input name="consent" type="checkbox" required disabled={saving} /> I consent to store these trip readings for model evaluation.</label>
      <button type="submit" disabled={saving} className="rounded bg-blue-600 p-2 font-semibold text-white">{saving ? 'Saving…' : 'Save measured trip'}</button>
      {message && <p role="status" className="text-sm">{message}</p>}
    </form>
  </section>;
}
