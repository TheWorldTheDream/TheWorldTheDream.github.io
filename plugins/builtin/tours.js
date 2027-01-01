const XIAOSHAN = 'asia/china/zhejiang/hangzhou/xiaoshan';
const BINJIANG = 'asia/china/zhejiang/hangzhou/binjiang';
const SHANGCHENG = 'asia/china/zhejiang/hangzhou/shangcheng';
const XIHU = 'asia/china/zhejiang/hangzhou/xihu';
export const HANGZHOU_METRO = 'asia/china/zhejiang/hangzhou';
export const SHANGHAI_METRO = 'asia/china/shanghai/shanghai';
export const CHONGQING_METRO = 'asia/china/chongqing/chongqing';
export const HANGZHOU_FOUR_DISTRICTS = [XIAOSHAN, BINJIANG, SHANGCHENG, XIHU];

export const tours = {
  [XIAOSHAN]: {
    overview: { lon: 120.2252, lat: 30.2314, altM: 48, yaw: -2.18, pitch: 0.22, distance: 1480 },
    walk: { a: [120.2354, 30.2269, 6.1], b: [120.2333, 30.2290, 6.1] },
    cruise: { a: [120.2108, 30.2282, 4.15], b: [120.2265, 30.2485, 4.15], lookYaw: -0.55 },
    drone: { center: [120.2265, 30.2312], rx: 980, rz: 520, altBase: 96, altAmp: 44 },
    drive: { bridge: [120.20920, 30.22680, 25.1], yawDeg: 64, span: 1520 },
  },
  [BINJIANG]: {
    overview: { lon: 120.1845, lat: 30.2045, altM: 42, yaw: -2.42, pitch: 0.23, distance: 1680 },
    walk: { a: [120.2062, 30.2082, 6.2], b: [120.2036, 30.2108, 6.2] },
    cruise: { a: [120.1610, 30.2020, 4.15], b: [120.1995, 30.2215, 4.15], lookYaw: 0.36 },
    drone: { center: [120.1865, 30.2005], rx: 920, rz: 540, altBase: 96, altAmp: 40 },
    drive: { bridge: [120.17370, 30.21157, 24.2], yawDeg: 29.4, span: 1280 },
  },
  [SHANGCHENG]: {
    overview: { lon: 120.2088, lat: 30.2468, altM: 54, yaw: 0.72, pitch: 0.24, distance: 1480 },
    walk: { a: [120.2114, 30.2446, 6.2], b: [120.2068, 30.2478, 6.2] },
    cruise: { a: [120.2015, 30.2238, 4.15], b: [120.2315, 30.2528, 4.15], lookYaw: 0.48 },
    drone: { center: [120.2088, 30.2470], rx: 860, rz: 500, altBase: 112, altAmp: 46 },
    drive: { bridge: [120.23840, 30.27080, 24.2], yawDeg: 56.2, span: 1280 },
  },
  [XIHU]: {
    overview: { lon: 120.1455, lat: 30.2375, altM: 32, yaw: 0.34, pitch: 0.24, distance: 1680 },
    walk: { a: [120.1518, 30.2583, 6.2], b: [120.1488, 30.2566, 6.2] },
    cruise: { a: [120.1408, 30.2368, 4.15], b: [120.1492, 30.2542, 4.15], lookYaw: 0.34 },
    drone: { center: [120.1455, 30.2445], rx: 940, rz: 620, altBase: 86, altAmp: 36 },
    drive: { a: [120.1375, 30.2588, 6.8], b: [120.1508, 30.2588, 6.8] },
  },
  [HANGZHOU_METRO]: {
    // Composed sightlines with a minimum horizontal span at the target.
    // Include nearby setbacks and the two towers' off-centre targets.
    landmarkSpansM: {
      'hangzhou-west-station': 490,
      'hangzhou-west-station-approach': 530,
      'hangzhou-west-platforms': 605,
      'hangzhou-west-cloud-gate': 230,
      'yunmen-centre-tower-a': 596,
      'yunmen-centre-tower-b': 610,
      'yunmen-centre-tower-c': 165,
      'yunmen-centre-tower-d': 165,
      'yunmen-centre-terraces': 540,
      'efc-british-centre-source-tower': 350,
      'efc-uk-centre-t2': 404,
      'efc-australia-centre-t7': 150,
      'efc-australia-centre-t8': 104,
      'efc-us-centre-t4': 124,
      'efc-us-centre-t5': 78,
      'efc-wecan-t1': 86,
      'efc-wecan-t3': 79,
      'efc-live-galleries': 134,
    },
    overview: { lon: 120.2155, lat: 30.2375, altM: 60, yaw: -2.05, pitch: 0.24, distance: 3150 },
    // Xiaoshan roads/ambient-paths.json (OpenStreetMap contributors,
    // ODbL). Follow sampled streets instead of interpolating across the river.
    walk: { laneM: 3.9, path: [
      [120.242105,30.2398912,11.22],[120.2418051,30.2400382,11.26],
      [120.2410995,30.2403972,11.6],[120.2404333,30.2407436,11.98],
      [120.2397464,30.2410882,11.98],[120.2382833,30.241827,11.83],
    ] },
    cruise: { a: [120.1945, 30.2185, 4.15], b: [120.2245, 30.2465, 4.15], lookYaw: -0.28 },
    drone: { center: [120.2175, 30.2375], rx: 1480, rz: 960, altBase: 125, altAmp: 52 },
    drive: { laneM: 2.85, path: [
      [120.2373266,30.2200128,10.12],[120.2364073,30.2199362,9.96],
      [120.2352513,30.2198595,9.91],[120.2347035,30.2198216,10.22],
      [120.2340062,30.2197918,11.01],[120.2328762,30.2197684,11.82],
      [120.2317275,30.2197837,11.75],[120.2307106,30.219809,11.62],
    ] },
  },
};
