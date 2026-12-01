import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createSingleFlight} from '../components/voltway/lib/singleFlight.ts';

test('overlapping route and simulation submissions share the active result; a later trip is allowed', async () => {
  const run = createSingleFlight();
  let resolve, calls = 0;
  const first = run(() => { calls++; return new Promise(done => { resolve = done; }); });
  const duplicate = run(async () => { calls++; return 'duplicate'; });
  assert.equal(first, duplicate);
  await Promise.resolve();
  assert.equal(calls, 1);
  resolve('routes');
  assert.equal(await duplicate, 'routes');
  assert.equal(await run(async () => 'next trip'), 'next trip');
});

test('failed and synchronously throwing requests release the guard for retry', async () => {
  const run = createSingleFlight();
  for (const work of [() => Promise.reject(new Error('offline')), () => { throw new Error('invalid'); }]) {
    const request = run(work);
    assert.equal(run(async () => 'duplicate'), request);
    await assert.rejects(request, /offline|invalid/);
    assert.equal(await run(async () => 'recovered'), 'recovered');
  }
});
