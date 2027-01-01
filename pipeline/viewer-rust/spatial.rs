// No allocator or JS glue. One instance per Viewer. Work buffers are disjoint:
// an upload for rendering a mesh cannot invalidate the landmark index.
const MAX_POINTS: usize = 32768;
const TOP: usize = 24;
const BLOCK: usize = 8192;

static mut POINTS: [[f64; 3]; MAX_POINTS] = [[0.; 3]; MAX_POINTS];
static mut RESULT: [u32; TOP] = [0; TOP];
static mut MESH: [[f32; 3]; BLOCK * 2] = [[0.; 3]; BLOCK * 2];
static mut MATRIX: [f64; 25] = [0.; 25];

#[no_mangle]
pub extern "C" fn points() -> *mut [f64; 3] {
    core::ptr::addr_of_mut!(POINTS).cast()
}
#[no_mangle]
pub extern "C" fn result() -> *mut u32 {
    core::ptr::addr_of_mut!(RESULT).cast()
}
#[no_mangle]
pub extern "C" fn mesh() -> *mut [f32; 3] {
    core::ptr::addr_of_mut!(MESH).cast()
}
#[no_mangle]
pub extern "C" fn matrix() -> *mut f64 {
    core::ptr::addr_of_mut!(MATRIX).cast()
}
#[no_mangle]
pub extern "C" fn capacity() -> usize {
    MAX_POINTS
}
#[no_mangle]
pub extern "C" fn block_size() -> usize {
    BLOCK
}

// Squared chord distance on the unit sphere is monotone in great-circle
// distance. Keep only the first 24, with stable ties in registry order.
#[no_mangle]
pub unsafe extern "C" fn nearest(n: usize, x: f64, y: f64, z: f64) -> usize {
    let mut distances = [f64::INFINITY; TOP];
    for i in 0..n.min(MAX_POINTS) {
        let [a, b, c] = POINTS[i];
        let d = (a - x) * (a - x) + (b - y) * (b - y) + (c - z) * (c - z);
        if d >= distances[TOP - 1] {
            continue;
        }
        let mut j = TOP - 1;
        while j > 0 && d < distances[j - 1] {
            distances[j] = distances[j - 1];
            RESULT[j] = RESULT[j - 1];
            j -= 1;
        }
        distances[j] = d;
        RESULT[j] = i as u32;
    }
    n.min(TOP)
}

// Affine transform + inverse transpose for glTF positions and normals.
// Use f64 for intermediates, matching three.js before writing f32 attributes.
#[no_mangle]
pub unsafe extern "C" fn transform(count: usize) {
    let m = MATRIX;
    for i in 0..count.min(BLOCK) {
        let [x, y, z] = MESH[i].map(f64::from);
        let [a, b, c] = MESH[i + BLOCK].map(f64::from);
        let nx = m[16] * a + m[19] * b + m[22] * c;
        let ny = m[17] * a + m[20] * b + m[23] * c;
        let nz = m[18] * a + m[21] * b + m[24] * c;
        let length = nx * nx + ny * ny + nz * nz;
        let inv = if length > 0. { 1. / length.sqrt() } else { 1. };
        for k in 0..3 {
            MESH[i][k] = (m[k] * x + m[k + 4] * y + m[k + 8] * z + m[k + 12]) as f32;
        }
        MESH[i + BLOCK] = [(nx * inv) as f32, (ny * inv) as f32, (nz * inv) as f32];
    }
}

// Directed wall edges. Compare all five coordinates, including elevation, so
// adjacent and stacked structures remain distinct. A full table tells the
// caller to fall back to the exact JavaScript comparison.
const EDGE_CAPACITY: usize = 262144;
static mut EDGES: [[u32; 5]; EDGE_CAPACITY] = [[0; 5]; EDGE_CAPACITY];
static mut OCCUPIED: [u8; EDGE_CAPACITY] = [0; EDGE_CAPACITY];
static mut WALL_INPUT: [[f32; 5]; BLOCK] = [[0.; 5]; BLOCK];
static mut MATCHES: [u8; BLOCK] = [0; BLOCK];

#[no_mangle]
pub extern "C" fn wall_input() -> *mut [f32; 5] {
    core::ptr::addr_of_mut!(WALL_INPUT).cast()
}

#[no_mangle]
pub extern "C" fn wall_matches() -> *mut u8 {
    core::ptr::addr_of_mut!(MATCHES).cast()
}

#[no_mangle]
pub unsafe extern "C" fn clear_walls() {
    core::ptr::write_bytes(
        core::ptr::addr_of_mut!(OCCUPIED).cast::<u8>(),
        0,
        EDGE_CAPACITY,
    );
}

#[no_mangle]
pub unsafe extern "C" fn match_walls(n: usize, insert: bool) -> bool {
    for i in 0..n.min(BLOCK) {
        let key = WALL_INPUT[i].map(|f| if f == 0.0 { 0 } else { f.to_bits() });
        let mut hash = 0u32;
        for value in key {
            hash = (hash ^ value).rotate_left(9).wrapping_mul(0x9e3779b1);
        }
        let mut slot = (hash as usize) >> (32 - EDGE_CAPACITY.trailing_zeros());
        let mut probes = 0;
        while OCCUPIED[slot] != 0 && EDGES[slot] != key {
            if probes >= 96 {
                return false;
            }
            slot = (slot + 1) & (EDGE_CAPACITY - 1);
            probes += 1;
        }
        if insert {
            EDGES[slot] = key;
            OCCUPIED[slot] = 1;
        } else {
            MATCHES[i] = OCCUPIED[slot];
        }
    }
    true
}
