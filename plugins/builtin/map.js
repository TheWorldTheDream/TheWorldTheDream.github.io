export function create({ camera, orbit, overview, reducedMotion }) {
  const fov = 46;
  const clamp = (n, min, max) => Math.max(min, Math.min(max, n));
  let dragging = false;
  let framed = false;
  function flyTo({ target, distance, yaw, pitch, spanM }) {
    orbit.goalTarget = target;
    // A composed landmark view needs both its width and its sightline.
    // On a slow connection the idle orbit can otherwise move behind a
    // neighbour before the facade loads. Drag and zoom remain unrestricted.
    framed = spanM > 0;
    // Use the map's FOV even when arriving from a different controller.
    const fit = framed && camera.aspect > 0
      ? spanM / (2 * camera.aspect * Math.tan(fov * Math.PI / 360)) : 0;
    orbit.goalDist = Math.max(distance, fit);
    const delta = yaw - orbit.yaw;
    orbit.goalYaw = orbit.yaw + Math.atan2(Math.sin(delta), Math.cos(delta));
    orbit.goalPitch = pitch;
  }
  return {
    focus: orbit.target,
    get destination() { return orbit.goalTarget; },
    get shadowSpan() { return orbit.distance * 0.82; },
    fov,
    get followStreet() { return !!orbit.tactical; },
    flyTo,
    activate(goal) { if (goal) flyTo(goal); },
    reset() { flyTo(overview); },
    pointer(active) {
      dragging = active;
      if (active) orbit.goalTarget = null;
    },
    drag(dx, dy, pan) {
      if (pan || orbit.pan) {
        const scale = orbit.distance * 0.0014;
        const cos = Math.cos(orbit.yaw), sin = Math.sin(orbit.yaw);
        orbit.target.x += scale * (-cos * dx - sin * dy);
        orbit.target.z += scale * (sin * dx - cos * dy);
      } else {
        orbit.yaw -= dx * 0.0055;
        orbit.pitch = clamp(orbit.pitch + dy * 0.0045, 0.07, 1.46);
      }
    },
    wheel(delta) {
      orbit.goalTarget = null;
      // Leaving the defense view shouldn't jump away from the street on the next wheel event.
      const minDistance = orbit.tactical ? 9 : Math.min(85, orbit.distance);
      orbit.distance = clamp(orbit.distance * (delta > 0 ? 1.12 : 0.89), minDistance, 13500);
    },
    step(dt) {
      if (orbit.goalTarget) {
        const t = reducedMotion() ? 1 : Math.min(1, dt * 4.5);
        orbit.target.lerp(orbit.goalTarget, t);
        orbit.distance += (orbit.goalDist - orbit.distance) * t;
        orbit.yaw += (orbit.goalYaw - orbit.yaw) * t;
        orbit.pitch += (orbit.goalPitch - orbit.pitch) * t;
        if (orbit.target.distanceTo(orbit.goalTarget) < 1.8 && Math.abs(orbit.distance - orbit.goalDist) < 1 &&
            Math.abs(orbit.yaw - orbit.goalYaw) < 0.002 && Math.abs(orbit.pitch - orbit.goalPitch) < 0.002) {
          orbit.goalTarget = null;
        }
      } else if (!framed && !dragging && !orbit.tactical && !reducedMotion()) orbit.yaw += dt * 0.018;
      const cp = Math.cos(orbit.pitch);
      camera.position.set(
        orbit.target.x + orbit.distance * cp * Math.sin(orbit.yaw),
        orbit.target.y + orbit.distance * Math.sin(orbit.pitch),
        orbit.target.z + orbit.distance * cp * Math.cos(orbit.yaw),
      );
      camera.lookAt(orbit.target);
    },
  };
}
