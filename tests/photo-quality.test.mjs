import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { reviewedPhotoSet } from '../pipeline/photo_quality.mjs';

test('Python and JS check both capture bounds at review and validation', () => {
  const review = '2027-01-02', validated = '2027-01-04';
  const earliest = '2025-01-04', latest = '2026-11-30';
  const reference = {
    sourceType: 'camera-photo', viewType: 'elevated', observation: 'roof outline',
    dateEvidence: 'visible construction stage and first publication',
    descriptionUrl: 'https://example.org/photo', viewHeightEvidence: 'view over roof',
    captureBoundSources: ['https://example.org/earlier', 'https://example.org/photo']
  };
  const cases = [];
  function row(valid, a = earliest, b = latest, edits = {}, photoReviewDate = review) {
    const photo = { ...reference, captureDate: a + '/' + b, captureInterval: [a, b], ...edits };
    cases.push({ valid, audit: { photoReviewDate, recentPhotoVerified: true, photoReferences: [photo] } });
  }
  row(true);
  row(true, earliest, review);
  row(false, '2025-01-03');
  row(false, earliest, '2027-01-03');
  row(false, latest, earliest);
  row(false, latest, latest);
  row(false, '2025-02-29');
  row(false, '2025-04');
  row(false, earliest, latest, {}, earliest + '/' + latest);
  for (const edits of [{ captureInterval: null }, { captureInterval: [earliest, '2026-12-01'] },
    { captureBoundSources: [] }, { captureBoundSources: Array(2).fill(reference.descriptionUrl) },
    { captureBoundSources: ['http://example.org/old', reference.descriptionUrl] },
    { dateEvidence: '' }, { viewType: 'interior' }, { captureDate: '2025' }]) {
    row(false, earliest, latest, edits);
  }
  row(true, earliest, latest, { captureDate: '2026' });
  row(true, earliest, latest, { captureDate: '2025-02' });
  const expected = cases.map(x => x.valid);
  const audits = cases.map(x => x.audit);
  assert.deepEqual(audits.map(a => reviewedPhotoSet(a, new Date(validated))), expected);
  const output = execFileSync('python3', ['-c', [
    'import json, sys',
    'from datetime import date',
    'from pipeline.photo_quality import reviewed_photo_set',
    'print(json.dumps([reviewed_photo_set(a, date.fromisoformat(sys.argv[1])) for a in json.load(sys.stdin)]))',
  ].join('\n'), validated], { cwd: new URL('../', import.meta.url), input: JSON.stringify(audits) });
  assert.deepEqual(JSON.parse(output), expected);
});
