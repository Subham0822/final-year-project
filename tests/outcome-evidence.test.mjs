import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { outcomeCells, outcomeMetrics } from '../components/voltway/lib/outcomeEvidence.ts';

const summary = (count, mean) => ({ matchedOutcomeCounts: { travelMinutes: count }, predictionAccuracy: { travelMinutesMae: mean } });
test('outcome evidence distinguishes no pairs, missing evidence and an observed zero difference', () => {
  const metric = outcomeMetrics[0];
  assert.deepEqual(outcomeCells(summary(0, 0), metric), { count: '0', value: 'No matched measurements' });
  assert.deepEqual(outcomeCells(summary(undefined, 0), metric), { count: 'Unknown', value: 'Unknown' });
  assert.deepEqual(outcomeCells(summary(2, 0), metric), { count: '2', value: '0.0 min' });
  for (const mean of [null, undefined, NaN, Infinity, -1]) assert.equal(outcomeCells(summary(2, mean), metric).value, 'Unknown');
  for (const count of [-1, 0.5, NaN, Infinity]) assert.equal(outcomeCells(summary(count, 1), metric).count, 'Unknown');
});

test('published comparison preserves archived values and source records without deriving missing Sierra energy', () => {
  const evidence = JSON.parse(readFileSync(new URL('../components/voltway/lib/publishedEvidence.json', import.meta.url)));
  const report = readFileSync(new URL('../docs/comparison-against-published-road-tests.md', import.meta.url), 'utf8');
  const lines = report.split('\n').filter(line => line.startsWith('| [harrier-'));
  assert.equal(lines.length, evidence.models.length);
  evidence.models.forEach((model, i) => {
    const cells = lines[i].split('|').slice(1, -1).map(cell => cell.trim());
    assert.deepEqual(model, { model: cells[2], estimateKwh: Number(cells[3]), publishedKwh: Number(cells[4]), differenceKwh: Number(cells[5]), differencePercent: Number(cells[6].replace('%', '')) });
  });
  const sierra = evidence.referenceTrips.find(trip => trip.trip_id.startsWith('sierra-'));
  for (const key of ['energy_kwh', 'reported_wh_per_km', 'reported_km_per_kwh']) assert.equal(sierra[key], '');
  assert.equal(sierra.source_url, 'https://www.team-bhp.com/news/2026-tata-sierraev-review-observations-after-day-driving');
});

test('downloadable evidence is identical to repository source artifacts', () => {
  for (const [source, published] of [
    ['reports/simulated-model-comparison.json', 'simulated-model-comparison.json'],
    ['reports/simulated-model-comparison.md', 'simulated-model-comparison.md'],
    ['docs/comparison-against-published-road-tests.md', 'published-road-tests.md'],
    ['data/reference_trips.csv', 'reference-trips.csv'],
  ]) assert.equal(readFileSync(new URL('../' + source, import.meta.url), 'utf8'), readFileSync(new URL('../public/evidence/' + published, import.meta.url), 'utf8'));
});
