// Overlay. The host loads only the exported plane model from the flight plugin.
#[link(wasm_import_module = "tw")]
extern "C" {
    fn pose(slot: i32, x: f64, y: f64, z: f64, yaw: f64, pitch: f64, roll: f64, scale: f64);
}

#[no_mangle]
pub extern "C" fn tw_version() -> i32 {
    1
}

#[no_mangle]
pub unsafe extern "C" fn tw_tick(
    _dt: f64,
    t: f64,
    _x: f64,
    y: f64,
    _z: f64,
    _yaw: f64,
    _pitch: f64,
    _keys: i32,
    _dx: f64,
    _dy: f64,
    _wheel: f64,
    ground: f64,
    water: f64,
) {
    // Lateral and vertical motion only. The renderer applies the current
    // leader transform after receiving all asynchronous worker results.
    let height = (ground.max(water) + 18. - y).max(0.) + 1. + 0.32 * (0.8 * t).sin();
    for i in 0..2 {
        let right = if i == 0 { -17. } else { 17. };
        pose(
            i,
            right,
            height,
            -19.,
            0.,
            0.,
            0.06 * (t + right).sin(),
            0.92,
        );
    }
}
