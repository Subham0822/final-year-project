import assert from 'node:assert/strict';
import { test } from 'node:test';
import { api } from '../components/voltway/lib/api.ts';
import { getObservation } from '../components/voltway/lib/observation.ts';

test('outcome payload carries the entered journey code and India-time observations', async t => {
  const reports = [];
  t.mock.method(globalThis, 'fetch', (path, options) => {
    assert.equal(path, '/api/feedback/outcome');
    reports.push(JSON.parse(options.body));
    return Response.json({ success: true, data: { ok: true } });
  });

  for (const [plan, journey, day] of [['a', 'first', '29'], ['b', 'first', '29'], ['c', 'next', '30']]) {
    const form = new FormData();
    form.set('legConsent', 'on');
    form.set('legSource', 'measured');
    form.set('journeyId', journey);
    form.set('leg-0-departedAt', '2026-03-' + day + 'T14:30');
    form.set('leg-0-arrivedAt', '2026-03-' + day + 'T16:30');
    await api.submitOutcomeFeedback({ recommendationId: plan, routeId: 'r', completed: true,
      observation: getObservation(form, 1) });
  }

  assert.deepEqual(reports.map(report => report.observation.journeyId), ['first', 'first', 'next']);
  assert.deepEqual(reports[0].observation.actualLegs, [{ legIndex: 0,
    departedAt: '2026-03-29T14:30+05:30', arrivedAt: '2026-03-29T16:30+05:30' }]);
  assert.equal(reports[2].observation.actualLegs[0].departedAt, '2026-03-30T14:30+05:30');
});

test('consent alone never labels feedback as measured', () => {
  const form = new FormData();
  form.set('legConsent', 'on');
  for (const source of ['', 'unknown']) {
    form.set('legSource', source);
    assert.equal(getObservation(form, 1), undefined);
  }
  form.set('legSource', 'synthetic');
  assert.equal(getObservation(form, 1).source, 'synthetic');
});
