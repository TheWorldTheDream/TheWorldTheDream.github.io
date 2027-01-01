/** The two-calendar-year rule applies to actual capture dates, not upload dates. */
function daysInMonth(year, month) {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

function dateRange(value) {
  if (typeof value !== 'string' || !/^\d{4}(?:-\d{2}(?:-\d{2})?)?$/.test(value)) return null;
  const [year, month, day] = value.split('-').map(Number);
  if (year < 100 || (month !== undefined && (month < 1 || month > 12))) return null;
  if (day !== undefined && (day < 1 || day > daysInMonth(year, month))) return null;
  return [Date.UTC(year, (month ?? 1) - 1, day ?? 1),
    Date.UTC(year, (month ?? 12) - 1, day ?? daysInMonth(year, month ?? 12))];
}

export function captureCutoff(asOf) {
  const year = asOf.getUTCFullYear() - 2;
  const month = asOf.getUTCMonth() + 1;
  return new Date(Date.UTC(year, month - 1, Math.min(asOf.getUTCDate(), daysInMonth(year, month))));
}

function captureRange(photo) {
  const value = photo?.captureDate;
  if (typeof value !== 'string' || !value.includes('/')) return dateRange(value);
  if (!/^\d{4}-\d{2}-\d{2}\/\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const endpoints = value.split('/');
  const { captureInterval, captureBoundSources: sources } = photo;
  if (!Array.isArray(captureInterval) || captureInterval.length !== 2 ||
      endpoints.some((day, i) => day !== captureInterval[i]) ||
      !Array.isArray(sources) || sources.length !== 2 || sources[0] === sources[1] ||
      !sources.every(url => typeof url === 'string' && url.startsWith('https://'))) return null;
  const [start, end] = endpoints.map(dateRange);
  return start && end && start[0] < end[0] ? [start[0], end[0]] : null;
}

function recentReference(photo, asOf) {
  const period = captureRange(photo);
  const source = photo?.descriptionUrl || photo?.url || photo?.source || '';
  return Boolean(period && period[0] >= captureCutoff(asOf).getTime() && period[1] <= asOf.getTime() &&
    String(photo.dateEvidence || '').trim() && String(source).startsWith('https://') &&
    String(photo.observation || '').trim() && String(photo.viewHeightEvidence || '').trim());
}

const CAMERA_VIEWS = new Set(['ground', 'elevated', 'drone', 'aircraft', 'oblique-aerial', 'external-camera', 'interior']);

function cameraPhoto(photo) {
  return photo?.sourceType === 'camera-photo' && CAMERA_VIEWS.has(photo.viewType);
}

export function reviewedPhotoSet(audit, asOf) {
  const review = dateRange(audit?.photoReviewDate);
  const photos = audit?.photoReferences;
  return Boolean(audit?.recentPhotoVerified === true && review && review[0] === review[1] && review[1] <= asOf.getTime() &&
    Array.isArray(photos) && photos.length && photos.some(photo => cameraPhoto(photo) && photo.viewType !== 'interior') &&
    photos.every(photo => cameraPhoto(photo) && recentReference(photo, asOf) && recentReference(photo, new Date(review[0]))));
}

export function qualityStatus(landmark, audit, triangles, asOf) {
  if (triangles < 5000 || landmark?.qualityTier === 'procedural-footprint') return 'procedural';
  const height = audit?.architecturalHeightM ?? landmark?.heightM ?? 0;
  const isBuilding = landmark?.countsTowardBuildingCoverage !== false && !['bridge', 'ship', 'vessel', 'sculpture'].includes(String(landmark?.category || '').toLowerCase());
  if (isBuilding && Number.isFinite(height) && height >= 100 && triangles < 25000) return 'legacy-unverified';
  return reviewedPhotoSet(audit, asOf) ? 'verified-recent' : 'legacy-unverified';
}
