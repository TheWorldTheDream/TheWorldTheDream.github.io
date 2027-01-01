// Small original flight controller. ENU metres, radians, -Z forward.
#[link(wasm_import_module = "tw")]
extern "C" {
    fn pose(slot: i32, x: f64, y: f64, z: f64, yaw: f64, pitch: f64, roll: f64, scale: f64);
    fn camera(x: f64, y: f64, z: f64, yaw: f64, pitch: f64, roll: f64, fov: f64);
    fn focus(x: f64, y: f64, z: f64, speed: f64);
}

#[no_mangle]
pub extern "C" fn tw_version() -> i32 {
    1
}

static mut VELOCITY: f64 = 46.;
static mut HEADING: f64 = 0.;
static mut PITCH: f64 = 0.;
static mut BANK: f64 = 0.;

#[no_mangle]
pub unsafe extern "C" fn tw_tick(
    dt: f64,
    t: f64,
    x: f64,
    mut y: f64,
    z: f64,
    yaw: f64,
    _pitch: f64,
    keys: i32,
    dx: f64,
    dy: f64,
    wheel: f64,
    ground: f64,
    water: f64,
    _lon: f64,
    _lat: f64,
    _alt: f64,
    slots: i32,
) {
    let key = |mask: i32| if keys & mask == 0 { 0. } else { 1. };
    let floor = ground.max(water).max(0.);
    if t == 0. {
        HEADING = yaw;
        y = y.max(floor + 240.);
    }
    VELOCITY = (VELOCITY + 25. * dt * (key(1) - key(2)) - wheel * 0.02).clamp(12., 150.);
    let turn = key(4) - key(8);
    BANK += (turn * 0.62 - BANK) * (dt * 4.).min(1.);
    HEADING += BANK * dt * 0.9 - dx * 0.003;
    PITCH = (PITCH + dt * (key(16) - key(32)) * 0.55 - dy * 0.002).clamp(-0.55, 0.55);
    let (s, c) = HEADING.sin_cos();
    let distance = VELOCITY * dt;
    let x = x - s * distance * PITCH.cos();
    let z = z - c * distance * PITCH.cos();
    y = (y + distance * PITCH.sin()).clamp(floor + 35., floor + 2400.);
    if slots > 0 {
        pose(0, x, y, z, HEADING, PITCH, BANK, 1.);
    }
    focus(x, y, z, VELOCITY);
    camera(
        x + 24. * s,
        y + 6.5,
        z + 24. * c,
        HEADING,
        -0.14 + 0.25 * PITCH,
        0.12 * BANK,
        58.,
    );
}
