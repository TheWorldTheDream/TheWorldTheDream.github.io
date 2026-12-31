"""Compile the SWU–Jialing terrace in Beibei. Inputs and rebuild steps in district README."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
import shapely
from shapely.geometry import shape
from build_region import LocalENU, RasterGrid, ROAD_STYLES
from gltf_util import REPO_ROOT

ID = 'asia/china/chongqing/chongqing/beibei'
DEST = REPO_ROOT / ID
RAW = REPO_ROOT / 'raw-sources/beibei'
ARCHIVE = RAW / 'osm/beibei.zip'
BOUNDS = [106.419, 29.8216, 106.4314, 29.845]
ENU = LocalENU(106.4252, 29.8333)
LEVEL = 174.
SWU = 'https://www.swu.edu.cn/info/1153/'
AIR = 'https://physics.swu.edu.cn/info/1362/5116.htm'
AIR_PHOTO = 'https://physics.swu.edu.cn/__local/C/8D/ED/1522A8D41FCFFA713776AD32E26_4F705BAF_58DAF4.jpg'
COMMONS = 'https://commons.wikimedia.org/wiki/File:Lib_in_SWU.jpg'
LIB = 'swu-central-library'
HONG = 'swu-hongwen-library'
TIN = 'tin-ka-ping-education-college'
# OSM way centroids, local +X counterclockwise from E. Heights are facade estimates.
HEROES = {
    LIB: (350242168, 106.42048167, 29.82309089, -33.7, 64.8, 15, 2013, 37213, 16912,
          '西南大学中心图书馆', 'Southwest University Central Library',
          '竖排馆名旁是错层叠合的白色遮阳框。阅览翼沿弧形展开，与塔楼之间以玻璃顶连接。',
          'White offset sunshades frame the tower beside a curved reading wing and glazed roof.'),
    HONG: (843421780, 106.42581619, 29.82728692, 15.78, 17.2, 4, 1966, 5563, 16889,
           '西南大学弘文图书馆 A 栋', 'Hongwen Library A, Southwest University',
           '白色纵向窗墩夹着浅蓝色窗间墙。三开间入口前立有银色弯带与圆球组成的雕塑。',
           'A slender white frame, pale blue spandrels and a silver sculpture mark the three-bay entrance.'),
    TIN: (368605817, 106.42471393, 29.82686407, 34.65, 35.6, 9, 2000, 15049, 2334,
          '西南大学田家炳教育书院', 'Tin Ka Ping Education Building, Southwest University',
          '两侧楼翼围合中庭，遮阳盒在浅色墙面上投下层层阴影。青绿色长肋从高门廊上方垂落。',
          'Projecting window hoods, turquoise blades and a tall entrance loggia articulate the recess between the two wings.'),
}
FEATURES = {
    LIB: ['横向浅色楼板线间穿插错位的白色深窗框，塔楼一角为深色通高玻璃。',
          '端墙题字竖排，顶部有通透矩形格架、封闭设备间和女儿墙。',
          '较低阅览翼向外画弧，玻璃屋面分隔两翼，平顶布置成对圆形设备。'],
    HONG: ['浅蓝色窗间墙、白色竖墩和中心加高一层的檐口，正中四柱分成三个入口。',
           '两张照片可见不同门厅饰面，采用校方照片的浅石材柱、深色雨篷与红框门。',
           '台阶前有方座、银色弯曲金属与球体，入口旁有双球灯和高树。'],
    TIN: ['两翼米白色墙体，方窗上方逐格外挑的水平遮阳构件，底部深灰勒脚。',
          '内凹正门设四根深红柱，柱上竖向青绿色构件下端收折。',
          '翼楼顶层有水平栏板和宽檐，中部为高出屋面的敞廊，侧门也有青色肋。'],
}
NOTES = {
    LIB: '依据航拍照片及校方侧立面估计十五个楼层和五层阅览翼。屋顶构件、平面曲率、背面分格、入口与题字均为近似。',
    HONG: '按校方及维基照片建四层中段、三层边翼。仅含 A 栋及对应连廊、后翼轮廓，不含 1989 年的 B 栋。雕塑为抽象近似。',
    TIN: '按照片可见的七排主窗、顶部退进带及总面积与占地之比估算九层。门廊朝向参照校园道路及工字形轮廓，背立面和设备层为推断。',
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')


def audit(slug, data):
    way, _, _, _, height, floors, year, area, page, name, en, *_ = data
    photos = [{'page': f'{SWU}{page}.htm', 'credit': '西南大学 · 楼宇',
               'view': '高位斜视' if slug == LIB else '地面仰视', 'heightAGLM': None,
               'use': 'Visual study only. No images copied into assets.'}]
    if slug == LIB:
        photos += [
            {'page': AIR, 'image': AIR_PHOTO, 'credit': '西南大学物理科学与技术学院',
             'view': '无人机斜俯视，可见屋顶格构、塔楼正面及李园宿舍。',
             'heightAGLM': None, 'evidence': 'EXIF ImageDescription: DCIM/100MEDIA/DJI_0015.JPG. GPS altitude and takeoff-relative height absent. No verified ≤100 m AGL claim.'},
            {'page': 'https://www.swu.edu.cn/xxgk/xxjj.htm', 'credit': '西南大学',
             'view': '高位侧视，核对裙房与塔楼尺度、林地与山坡。', 'heightAGLM': None},
            {'page': 'https://sce.swu.edu.cn/info/1068/2562.htm', 'credit': '西南大学继续教育学院',
             'view': '平视上部写字墙和遮阳框。', 'heightAGLM': None}]
    if slug == HONG:
        photos += [{'page': COMMONS, 'credit': '广州阿沾 · Wikimedia Commons, 2015',
                    'license': 'CC BY-SA 4.0', 'heightAGLM': None,
                    'view': '步道正视，核对浅蓝窗间墙、三门和雕塑。旧版门柱为红色。'}]
    return {'officialName': name, 'officialNameEn': en, 'yearBuilt': year, 'floorAreaM2': area,
            'address': '重庆市北碚区天生路 2 号西南大学北碚校区',
            'architecturalHeightM': height, 'floors': floors, 'dimensionStatus': 'Photo estimates, not surveyed heights or certified floor counts.',
            'structuralSystem': '按可见楼板、柱网和窗间墙还原外部框架。未获得承重结构施工图。',
            'keyFeaturesVerified': FEATURES[slug], 'referenceSources': [f'https://www.openstreetmap.org/way/{way}', f'{SWU}{page}.htm'],
            'photoReferences': photos,
            'nightLighting': {'signature': '沿入口雨篷、檐口布置模拟灯带与低亮度暖色路灯，窗洞间歇透光。',
                              'status': 'Interpretive lighting. No verified night view or fixture schedule.',
                              'supportedModes': ['daily', 'asian_games', 'golden_gala', 'cyber_pulse']},
            'modelAssumptions': [NOTES[slug], '竣工年份与面积来自西南大学楼宇档案。高程取自滤波后的 GLO-30 地形，台阶、挡墙与树木按地形近似。照片仅供观察，不嵌入或分发。']}


def inventory(ground):
    records = []
    for slug, data in HEROES.items():
        way, lon, lat, yaw, height, floors, _, _, _, name, en, desc, desc_en = data
        focus_yaw, distance, pitch = {LIB: (-8, 189, 23), HONG: (19, 92, 19), TIN: (111, 104, 19)}[slug]
        rec = dict(id=slug, name=name, nameEn=en, category='civic', file=f'landmarks/{slug}.glb',
                   lon=lon, lat=lat, baseAltM=round(ground.sample(lon, lat), 2), yawDeg=yaw, scale=1,
                   replacesOsmIds=[way], cutoutRadiusM=0, heightM=height, floors=floors, description=desc,
                   descriptionEn=desc_en, author='TheWorld Contributors (Codex)', license='CC-BY-4.0',
                   generator='pipeline/build_chongqing_beibei_landmarks.py',
                   focusYawDeg=focus_yaw, focusDistanceM=distance, focusPitchDeg=pitch)
        records.append(rec)
        write(DEST/'building'/f'{slug}.json', {'architecturalAudit': audit(slug, data)})
    write(DEST/'landmarks/registry.json', {'schemaVersion':'theworld.landmarks/v1', 'regionId':ID, 'landmarks':records})


def configuration():
    def leg(name, lon, lat, alt, heading, pitch, x, y, z):
        return dict(name=name, lon=lon, lat=lat, altM=alt, headingDeg=heading, pitchDeg=pitch,
                    endLon=x, endLat=y, endAltM=z)
    cruise = leg('嘉陵江 · 沿北碚江岸向东南',106.426679,29.8437595,LEVEL,210,-4,106.4298297,29.8406136,LEVEL)
    spawns = {
        'overview':dict(name='俯瞰西南大学中心图书馆与北区校园', lon=106.41978, lat=29.82166,
                        altM=372, headingDeg=25, pitchDeg=-25, distanceM=308),
        'drone':leg('北区林荫坡道 · 飞向中心图书馆',106.4248,29.82675,340,226,-8,106.42156,29.8240,314),
        'walk':leg('田家炳教育书院前的校园路',106.425235,29.82676,254.1,329,7,106.425025,29.827065,253.25),
        'drive':leg('协和路 · 沿山前行',106.419121,29.840928,224.8,38,-6,106.420119,29.842031,224.8),
        'cruise':cruise, 'rafting':{**cruise,'headingDeg':139,'pitchDeg':2},
    }
    osm = dict(name='© OpenStreetMap contributors',license='ODbL-1.0',url='https://www.openstreetmap.org/copyright',
               source='https://download.geofabrik.de/asia/china/chongqing/chongqing-261230.osm.pbf',
               sha256='8012be8e31196de1d11da5da7b683a288507549630c1144654b6ae8d5130cb30',
               notes='Geofabrik 2026-12-30T21:21:26Z. Jialing banks, channels, roads and building outlines in WGS84.')
    own = dict(name='TheWorld Contributors', license='CC-BY-4.0',url='https://github.com/theworld-3d/theworld',
               notes='Parametric SWU landmarks. University and Commons photographs were used for visual comparison only.')
    metadata = dict(id=ID, name='重庆市北碚区（西南大学北区 · 嘉陵江岸）',
                    nameEn='Beibei, Chongqing (Southwest University · Jialing River)',
                    description='从西南大学中心图书馆，经弘文楼、田家炳教育书院和文星湾，沿山坡到嘉陵江。',
                    adcode='500109', bounds=BOUNDS, origin=dict(lon=ENU.lon0, lat=ENU.lat0, altM=0),
                    spawnPoints=spawns, waterLevelM=LEVEL, maxShipOffsetM=12,
                    lighting=dict(glassGain=.055, facadeGain=.5, roadGain=.22),
                    attribution=[osm, read(RAW/'raster/dem.json')['attribution'],
                                 read(RAW/'raster/landcover.json')['attribution'], own])
    # Northern clip bisects two freeway decks above the Jialing. Extend the
    # measured southern approach elevation to the clip, never to the riverbed.
    metadata['roadDecks'] = {
        way: {'altM': 218.5, 'source': 'Estimate from GLO-30 approach samples 218.4 and 217.3 m near 106.423 E, 29.843 N.'}
        for way in ['102262180', '182503540']}
    return metadata


def prepare():
    inventory(RasterGrid(read(RAW/'raster/ground.json')))
    cfg = configuration()
    write(RAW/'config.json', cfg)
    if not (DEST/'manifest.json').exists():
        write(DEST/'manifest.json', cfg)
    # One planar reflector. Exclude detached lakes and hill ponds rather than
    # cutting a 70 m vertical shaft down to the stage of the Jialing.
    with zipfile.ZipFile(ARCHIVE) as source, zipfile.ZipFile(RAW/'river.zip','w',zipfile.ZIP_DEFLATED) as target:
        for path in source.namelist():
            raw=source.read(path)
            if path.endswith('/water.geojson'):
                payload=json.loads(raw)
                payload['features']=[f for f in payload['features'] if f['properties'].get('water')=='river']
                raw=json.dumps(payload).encode()
            target.writestr(path,raw)


def run(script, *args):
    subprocess.run([sys.executable, 'pipeline/'+script+'.py', '--region-dir', ID, *args],
                   cwd=REPO_ROOT, check=True)


def check_drone(ground):
    leg = configuration()['spawnPoints']['drone']
    yaw = math.radians(leg['headingDeg'])
    points = np.linspace([leg[k] for k in ['lon', 'lat', 'altM']],
                         [leg[k] for k in ['endLon', 'endLat', 'endAltM']], 501)
    for name, offset in [('drone', np.zeros(3)),
                         ('camera', [-24*math.sin(yaw)/ENU.m_per_lon, -24*math.cos(yaw)/ENU.m_per_lat, 8.5])]:
        agl = [h-ground.sample(x,y) for x,y,h in points+offset]
        print(f'{name} terrain clearance: {min(agl):.1f} to {max(agl):.1f} m')
        if max(agl)>100 or min(agl)<30:
            raise ValueError('Review the simulated hillside flight path against this DEM.')


def campus_trees(ground):
    """Sample mapped forest plus sparser campus groves visible on the SWU aerials."""
    def project(xy):
        return (xy-[ENU.lon0,ENU.lat0])*[ENU.m_per_lon,-ENU.m_per_lat]

    forbidden = []
    heroes = {data[0] for data in HEROES.values()}
    with zipfile.ZipFile(ARCHIVE) as archive:
        for layer in ['building','road','water']:
            for feature in json.loads(archive.read(f'beibei/{layer}.geojson'))['features']:
                props=feature['properties']
                geom=shapely.transform(shape(feature['geometry']), project)
                width=6.
                if layer=='road':
                    width+=ROAD_STYLES.get(props.get('highway'), (2.,))[0]
                if layer=='water' or props.get('osm_id') in heroes:
                    width=17.
                forbidden.append(geom.buffer(width,quad_segs=4))
    mask=shapely.union_all(forbidden)
    shapely.prepare(mask)
    cover=RasterGrid(read(RAW/'raster/landcover.json'))
    rng=np.random.default_rng(500109)
    lo,hi=project(np.asarray(BOUNDS).reshape((2,2)))
    grid=np.mgrid[lo[0]+5:hi[0]-5:10,hi[1]+5:lo[1]-5:10].reshape(2,-1)
    grid+=rng.uniform(-3.5,3.5,grid.shape)
    sites=grid[:,~shapely.contains_xy(mask,*grid)].T
    rng.shuffle(sites)
    trees=[]
    for x,z in sites:
        lon,lat=ENU.lon0+x/ENU.m_per_lon,ENU.lat0-z/ENU.m_per_lat
        cls=cover.sample_nearest(lon,lat)
        p=.94 if cls==10 else (.23 if lat<29.832 and cls in (30,50) else 0.)
        if rng.random()>=p:
            continue
        h=ground.sample(lon,lat)
        if h>LEVEL+3.5:
            trees.append([round(x,1),round(h-.48,2),round(z,1),round(rng.uniform(1.32,2.11),2)])
        if len(trees)==2600:
            break
    path=DEST/'roads/ambient-paths.json'
    ambient=read(path)
    ambient['trees']=trees
    path.write_text(json.dumps(ambient, separators=(',',':'))+'\n', encoding='utf-8')
    print(f'{len(trees)} estimated campus trees')


def scout(online):
    run('scout_building_references','--osm-zip',ARCHIVE,*(['--online'] if online else []))
    refs=DEST/'building/references'
    reviewed=read(refs/'reviewed.json')
    report=read(refs/'scouted-references.json')
    for lm in report['landmarks']:
        slug=lm['id']
        # Nearby Commons search hits can be busts or subway stations.
        lm['wikimediaCommonsPhotos']=[reviewed['photos'][key] for key in reviewed['landmarkViews'][slug]]
        lm['reviewedViews']=audit(slug,HEROES[slug])['photoReferences']
    write(refs/'scouted-references.json',report)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--online',action='store_true',help='Query public Wikimedia Commons and optional Mapillary sources.')
    parser.add_argument('--prepare',action='store_true',help='Produce only inputs and the reference scout report.')
    args=parser.parse_args()
    prepare()
    scout(args.online)
    if not args.prepare:
        from build_chongqing_beibei_landmarks import build_landmarks
        build_landmarks(DEST)
        run('build_region','--osm-zip',RAW/'river.zip','--config-json',RAW/'config.json',
            '--dem-json',RAW/'raster/dem.json','--ground-json',RAW/'raster/ground.json',
            '--landcover-json',RAW/'raster/landcover.json')
        ground=RasterGrid(read(RAW/'raster/ground.json'))
        check_drone(ground)
        campus_trees(ground)
        run('sync_building_provenance')
        run('export_engine_package')
