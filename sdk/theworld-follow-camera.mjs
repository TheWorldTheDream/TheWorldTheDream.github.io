// Apply look and lens offsets to the controller's original camera pose. Never
// feed those offsets back into steering, route time or a delayed WASM tick.
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

export function withFollowCamera(controller, ctx, { deck = false, pivot = 0, airborne = false } = {}) {
  const { camera, hooks, reducedMotion } = ctx;
  const { step, drag } = controller;
  const position = camera.position.clone(), rotation = camera.rotation.clone();
  let yaw = 0, pitch = 0, offset = 0, lens = 0, changed = false;
  const baseFov = () => controller.fov || 50;
  const report = () => hooks?.onViewChange?.(Math.round(baseFov() + offset), !!(offset || yaw || pitch));

  controller.drag = (dx, dy, right) => {
    if (!dx && !dy) return;
    if (!right && !deck && drag) return drag(dx, dy);
    yaw -= dx * 0.0048;
    pitch = clamp(pitch + dy * 0.0038, airborne || deck ? -1.45 : -0.27, 1.45);
  };
  controller.wheel = delta => {
    if (!Number.isFinite(delta) || !delta) return;
    const fov = baseFov();
    offset = clamp(fov + offset + clamp(delta, -400, 400) * 0.045, Math.min(24, fov), Math.max(88, fov)) - fov;
    report();
  };
  controller.resetLens = () => {
    pitch = yaw = offset = 0;
    report();
  };
  controller.step = (dt, now) => {
    // A worker can skip several frames. Always start from its most recent
    // unmodified pose, even if there was no new message this frame.
    if (changed) {
      camera.position.copy(position);
      camera.rotation.copy(rotation);
    }
    step(dt, now);
    controller.heading = camera.rotation.y;
    changed = !!(yaw || pitch);
    if (changed) {
      position.copy(camera.position);
      rotation.copy(camera.rotation);
      let tilt = pitch;
      if (!deck) {
        const target = controller.focus;
        const x = position.x - target.x, y = position.y - target.y - pivot, z = position.z - target.z;
        const radius = Math.hypot(x,y,z);
        if (radius > 0.01) {
          const elevation = Math.atan2(y,Math.hypot(x,z));
          // Road-level cameras must stay above the road even at maximum tilt.
          const floor = airborne ? -1.38 : Math.asin(clamp((0.42 - pivot) / radius, -1, 1));
          const angle = clamp(elevation + pitch, floor, 1.4);
          tilt = angle - elevation;
          const azimuth = Math.atan2(x,z) + yaw;
          camera.position.set(target.x + radius * Math.cos(angle) * Math.sin(azimuth),
            target.y + pivot + radius * Math.sin(angle),
            target.z + radius * Math.cos(angle) * Math.cos(azimuth));
        }
      }
      camera.rotation.set(clamp(rotation.x - tilt, -1.5, 1.5), rotation.y + yaw, rotation.z, 'YXZ');
    }
    const fov = baseFov();
    offset = clamp(offset, Math.min(24, fov) - fov, Math.max(88, fov) - fov);
    lens += (offset - lens) * (reducedMotion() ? 1 : 1 - Math.exp(-dt * 18));
    if (Math.abs(lens - offset) < 0.01) lens = offset;
    if (camera.fov !== fov + lens) {
      camera.fov = fov + lens;
      camera.updateProjectionMatrix();
    }
  };
  return controller;
}
