import { ballistic } from './swing-physics.js';
import { createJourney } from './journey.js';
import { traveler, stridePose } from './pilot.js';

export const createModel = () => traveler();

export function create(ctx) {
  let stride = 0;
  const jump = ctx.camera.position.clone();
  return createJourney(ctx, {
    extraKeys: ['ShiftLeft', 'ShiftRight', 'Space'],
    id: 'walk', cameraPivot: 1.05, followStreet:true, collider:[0.36,0.87], fov: 50, model: createModel, shadowSpan: 280,
    speed: 2.1, maxSpeed: 2.6, sprint: 6.8, turnRate: 2.1, response: 8,
    start(p) {
      if (!p.preset) return;
      p.pos.copy(p.local(p.preset.a));
      p.yaw = 0.72;
      p.pitch = 0.16;
    },
    tour(p, time) {
      const start = p.local(p.preset.a), end = p.local(p.preset.b);
      const phase = time * 0.085, sign = Math.sin(phase) >= 0 ? 1 : -1;
      p.pos.lerpVectors(start, end, 0.5 - 0.5 * Math.cos(phase));
      p.yaw = Math.atan2((start.x - end.x) * sign, (start.z - end.z) * sign);
      p.pitch = 0.18 + Math.sin(time * 0.25) * 0.04;
      p.groundY = p.pos.y;
      p.speed = 2.2;
    },
    key(p, code) {
      if (code === 'Space' && !p.vy && Math.abs(p.pos.y - p.groundY) < 0.12) p.vy = 6.2;
    },
    move(p, dt) {
      p.pos.addScaledVector(p.back, -p.speed * dt);
      p.ground();
      jump.set(0,p.vy,0);
      ballistic(p.pos,jump,dt);
      p.vy = jump.y;
      if (p.pos.y <= p.groundY) { p.pos.y = p.groundY; p.vy = 0; }
    },
    camera(p, dt) {
      const speed = p.reducedMotion() ? 0 : Math.abs(p.speed);
      if (speed > 0.18) stride += dt * (2.6 + speed * 1.45);
      stridePose(p.rig,stride,speed,p.vy !== 0);
      p.camera.position.addScaledVector(p.back, 4.3).addScaledVector(p.right, 0.58);
      p.camera.position.y += 2.05;
      p.camera.lookAt(p.pos.x - 2*p.back.x, p.pos.y + 0.95 + Math.sin(p.pitch)*4.8, p.pos.z - 2*p.back.z);
    },
  });
}
