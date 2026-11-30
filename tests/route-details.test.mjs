import assert from 'node:assert/strict';
import { test } from 'node:test';
import { api } from '../components/voltway/lib/api.ts';

// The details screen depends on retaining the backend's distinction between
// catalogue power, modeled charging power, and unavailable live information.
test('details retain listing evidence and returned stop timeline without inferring live availability', async t => {
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: true, data: {
    feasible: true, bestRoute: { id: 'r', label: 'Route', geometry: [], totalDriveMinutes: 10,
      totalDistanceKm: 5, totalTravelMinutes: null, totalChargingCost: null,
      stops: [{ station: { id: 's', name: 'Listing', coordinates: { lat: 1, lng: 2 },
        connectorTypes: ['CCS2', 'Type2'], sourcePowerKw: 60,
        verified_at: '2026-11-01T00:00:00Z', sourceUrl: 'https://example.org/listing' },
        listedConnectorPowerKw: 50, chargingPowerKw: 32, arrivalSoc: 0, departureSoc: 60,
        chargingMinutes: 0, expectedArrivalAt: '2026-11-30T08:00:00+05:30',
        expectedDepartureAt: '2026-11-30T08:00:00+05:30', waitMinutes: null,
        availabilityState: 'unknown', chargingCost: null, costBasis: 'unknown', waitBasis: 'unknown' }]
    }, alternatives: []
  }}));
  const { routes } = await api.recommendRoute({ vehicle: { connectorType: 'CCS2' } });
  const s = routes[0].chargingStops[0];
  assert.equal(s.listedPowerKW, 50);
  assert.equal(s.chargingPowerKw, 32);
  assert.equal(s.listingVerifiedAt, '2026-11-01T00:00:00Z');
  assert.deepEqual(s.connectorTypes, ['CCS2', 'Type2']);
  assert.equal(s.sourceUrl, 'https://example.org/listing');
  assert.equal(s.arrivalSoc, 0);
  assert.equal(s.chargingMinutes, 0);
  assert.equal(s.expectedDepartureAt, '2026-11-30T08:00:00+05:30');
  assert.equal(s.availabilityState, 'unknown');
  assert.equal(s.waitMinutes, null);
  assert.equal(s.chargingCost, null);
});

test('missing stop data stays absent instead of using modeled power, status or derived times', async t => {
  t.mock.method(globalThis, 'fetch', () => Response.json({ success: true, data: {
    bestRoute: { id: 'r', label: 'Route', geometry: [], totalDriveMinutes: 10,
      totalDistanceKm: 5, totalTravelMinutes: null, totalChargingCost: null,
      stops: [{ station: { id: 's', name: 'Listing', coordinates: { lat: 1, lng: 2 }, status: 'available' }, chargingPowerKw: 32 }]
    }, alternatives: []
  }}));
  const { routes } = await api.recommendRoute({ vehicle: { connectorType: 'CCS2' } });
  const s = routes[0].chargingStops[0];
  assert.equal(s.listedPowerKW, undefined);
  assert.equal(s.listingVerifiedAt, undefined);
  assert.equal(s.expectedArrivalAt, undefined);
  assert.equal(s.expectedDepartureAt, undefined);
  assert.equal(s.status, 'unknown');
});
