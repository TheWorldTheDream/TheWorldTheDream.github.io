"""Check actual serialized Hangzhou assets, not just the modelling functions."""
from collections import defaultdict
from hashlib import sha256
import unittest

import numpy as np
from shapely.geometry import Polygon

from build_hangzhou_shixin import DISTRICT, read, geometry_stats, definitions, split_compounds
from build_region import LocalENU
from hangzhou_shixin.profiles import mapped, unit
from hangzhou_reviewed_towers import reviewed_towers
from test_hangzhou_west import primitives, ray


def mesh(path):
    return np.concatenate([p for _, p, _ in primitives(path)])


def sample(target, origin, group):
    east, south = LocalENU(origin['lon'], origin['lat']).to_xz(target['lon'], target['lat'])
    return ray(group, east, south, 1)


class Shixin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = definitions()
        cls.rows = {r['id']: r for r in read(DISTRICT/'landmarks/registry.json')['landmarks']}
        cls.owners = defaultdict(list)
        for lm in cls.rows.values():
            for key in lm.get('replacesOsmIds', []):
                cls.owners[str(key).split('/')[-1]].append(lm['id'])

    def test_verified_sources_and_heights(self):
        all_towers = reviewed_towers(DISTRICT.parent)
        for s in self.spec:
            lm = self.rows[s.id]
            self.assertGreater(lm["focusSpanM"],0)
            self.assertLessEqual(lm["focusSpanM"], 2*lm["focusDistanceM"]*(390/844)*np.tan(np.deg2rad(23)))
            path = DISTRICT/lm['file']
            dossier = read(DISTRICT/'building'/(s.id+'.json'))
            audit = dossier['architecturalAudit']
            for key in s.keys:
                self.assertEqual(self.owners[key], [s.id])
            self.assertEqual(lm['cutoutRadiusM'], 0 if s.keys else .25)
            self.assertEqual(dossier['location']['replacesOsmIds'], list(s.keys))
            self.assertAlmostEqual(geometry_stats(path)[0], s.height, delta=.5)
            self.assertEqual(lm['countsTowardBuildingCoverage'], s.independent)
            self.assertEqual(dossier['qualityStatus'] == 'verified-recent', bool(s.photos))
            if not s.photos:
                continue
            self.assertEqual(audit['photoReviewedSha256'], sha256(path.read_bytes()).hexdigest())
            self.assertLessEqual(lm['stats']['primitives'], 16)
            for label in audit['materialIds']:
                self.assertFalse(label.startswith('mat_facade_'), label)
            if s.rank is not None:
                self.assertEqual(all_towers[s.id]['rank'], s.rank)
                self.assertGreaterEqual(dossier['modelArtifact']['triangles'], 25000)

    def test_separate_tower_openings(self):
        for slug, ids in [
            ('hz-xs-refined-003-285385168', [605017677,605017678,605017680]),
            ('hz-mega-xiaoshan-184-581811454', [920617152, 920617153]),
            ('hz-mega-xiaoshan-027-1444652623', [1444652622]),
            ('hz-tall-xiaoshan-085-581869894', [604681800]),
            ('hz-tall-xiaoshan-166-604681806', [604681804,605314795]),
            ('hz-xs-refined-016-605026704', [581869908,581869909]),
            ('dongfang-zhizun-base', [581869906,581869907]),
            ('zhaolonghui-d-park', [920617150,920617151]),
            ('hz-tall-xiaoshan-348-605026699', [605026698,605026700]),
            ('tailong-bank-base', [605026697]),
        ]:
            lm = self.rows[slug]
            triangles = mesh(DISTRICT/lm['file'])
            for oid in ids:
                tower = self.rows[self.owners[str(oid)][0]]
                self.assertFalse(len(sample(tower, lm, triangles)), oid)
                self.assertTrue(len(sample(tower, tower, mesh(DISTRICT/tower['file']))), oid)

    def test_no_second_mass_and_matching_distant_skyline(self):
        # The first six ways used to stream in as houses. The last group
        # includes paired towers formerly covered by a single roof box.
        ids = [1089987749, 1089987750, 1444652619, 1444652620, 1444652621, 1444652622,
               581869906, 581869907, 581869908, 581869909, 581869903, 581869904,
               581869887, 581869888, 581869889, 581869890, 1020171745,
               581869885, 581869886, 920617150, 920617151, 1085498447,
               1010851633, 1010851634, 544319782,
               605026697,605026698,605026699,605026700,605026701,605026702,
               1085498448,1085498449,1019977194,605017672,605017674,605017675,581848042,
               1089987752,1089987753,285385168,605017677,605017678,605017680,628255363]
        ids.extend(s.oid for s in self.spec if s.category == 'residential' and s.oid)
        metro = read(DISTRICT.parent/'metro.json')
        origin = read(DISTRICT/'manifest.json')['origin']
        layers = [
            ('xiaoshan/buildings/low.glb', 'xiaoshan/buildings/mid.glb', origin, ids),
            ('metro/districts/xiaoshan-low.glb', 'metro/districts/xiaoshan-mid.glb', origin, ids),
        ]
        # The road crosses the municipal tile boundary. Test the relevant
        # tile for every probe instead of assuming the northern tile for all.
        checked = []
        for tile in metro['contextTiles']:
            w, s, e, n = tile['bounds']
            probes = []
            for oid in ids:
                lm = self.rows[self.owners[str(oid)][0]]
                if w <= lm['lon'] < e and s <= lm['lat'] < n:
                    probes.append(oid)
            if probes:
                buildings = tile['layers']['buildings']
                layers.append((buildings['low'], buildings['mid'], tile['origin'], probes))
                checked.extend(probes)
        self.assertCountEqual(checked, ids)
        for low, mid, anchor, probes in layers:
            far = mesh(DISTRICT.parent/low)
            context = mesh(DISTRICT.parent/mid) if mid else None
            for oid in probes:
                lm = self.rows[self.owners[str(oid)][0]]
                pivot = np.array(LocalENU(anchor['lon'], anchor['lat']).to_xz(lm['lon'], lm['lat']))
                for point, height in self.roof_targets(oid, lm):
                    x, z = pivot + point
                    if context is not None:
                        self.assertFalse(len(ray(context, x, z, 1)), (mid, oid, point))
                    y = ray(far, x, z, 1)
                    self.assertTrue(len(y), (low, oid, point))
                    grade = lm['baseAltM'] if low.startswith('xiaoshan/') else lm.get('metroBaseAltM', lm['baseAltM'])
                    self.assertAlmostEqual(y[-1]-grade, height, delta=1.8,
                                           msg=f'{low} {oid} at {point}')

    @staticmethod
    def roof_targets(oid, lm):
        """Strike the actual rod tips, wings and stepped roofs, not just a site's pivot."""
        if oid in (284653501,284653500,284653497,284653498):
            from hangzhou_shixin import jiajing as jj
            q=jj.plan(mapped(oid,lm['lon'],lm['lat']),oid)
            return [(p.mean(0),jj.TOP) for p in jj.housings(q)] + [
                (q[j:j+2].mean(0)*.87,jj.CORNICE) for j in (0,4)]
        if oid==628255363:
            return [(np.array([-5.3,-3.6]),110.62), (np.array([-.5,7.4]),108.36)]
        if oid in (628255364,628255375):
            from hangzhou_shixin import mingcheng as m
            _,q=m.setbacks(mapped(oid,lm['lon'],lm['lat']),oid)
            return [(np.array(poly.centroid.coords[0]),h) for poly,h,_,_ in m.slab_roofs(q,oid)]
        if oid in (605017677,605017678,605017680):
            from hangzhou_shixin.agriculture import DECK
            return [(np.zeros(2), DECK[oid])]
        if oid == 285385168:
            return [(np.array([-28.,12.]),20.84), (np.array([-41.,12.]),14.82)]
        if oid == 1089987752:
            second = mapped(1089987753, lm['lon'], lm['lat']).mean(0)
            return [(np.zeros(2), lm['heightM']), (second*.5, 12.43)]
        if oid == 581848042:
            from hangzhou_shixin import minshang
            u,v = minshang.axis(mapped(oid, lm['lon'], lm['lat']))
            frame = np.array([[u,v],[-v,u]])
            return [(p@frame, h) for p,h in (([-1.,-24.], 100.), ([19.,8.], minshang.SHOP_TOP),
                                              ([-26.,4.], minshang.SHOP_TOP))]
        if oid == 1085498449:
            plan = Polygon(mapped(oid,lm['lon'],lm['lat']))
            return [(np.array(plan.representative_point().coords[0]),lm['heightM'])]
        if oid == 544319782:
            q = mapped(oid, lm['lon'], lm['lat'])
            axis = unit(q[3]-q[2])
            back = np.array([-axis[1], axis[0]])
            center = (q[9]+q[10])*.5 + 20.59*back
            return [(center, lm['heightM']), (center+axis*62, 21.15),
                    (center-axis*62-back*6, 21.15), (center+4*axis+24*back, 132.7)]
        if oid in (1010851633, 1010851634):
            q = mapped(oid, lm['lon'], lm['lat'])
            if oid == 1010851634:
                face = (q[5]+q[8]+q[6]-q[7])*.5
                inside = unit(q[7]-q[6])
                rod = q[5]-unit(q[5]-q[6])*1.8-inside*.55
            else:
                face = (q[3]+q[4])*.5
                inside = unit(q[2]-q[3])
                rod = q[4]+unit(q[3]-q[4])*1.8-inside*.55
            return [(rod, lm['heightM']), (face+inside*13, 98.26), (face+inside*6, 104.24),
                    (np.zeros(2), 14.33 if oid == 1010851634 else 98.26)]
        return [(np.zeros(2), lm['heightM'])]

    def test_lvdu_has_one_arcade_and_two_distinct_roof_structures(self):
        self.assertEqual(self.owners['1010851635'], ['lvdu-world-trade-east'])
        for wing in ('east','west'):
            lm = self.rows['lvdu-world-trade-'+wing]
            triangles = mesh(DISTRICT/lm['file'])
            q = mapped(lm['replacesOsmIds'][0], lm['lon'], lm['lat'])
            if wing == 'east':
                frontage = (q[5]+q[8]+q[6]-q[7])*.5
                inward = unit(q[7]-q[6])
                self.assertLess(max(sample(lm,lm,triangles)), 18.)
            else:
                frontage = (q[3]+q[4])*.5
                inward = unit(q[2]-q[3])
            # Neither the service roof nor the steel canopy over the rods
            # should be filled up to the tips of the aerials.
            for offset, expected in ((-1.,105.92), (6.,104.24), (13.,98.26)):
                x, z = frontage+offset*inward
                self.assertAlmostEqual(max(ray(triangles,x,z,1)),expected,delta=.3)

    def test_new_century_hotel_is_on_the_door_axis_not_the_west_wing(self):
        lm = self.rows['new-century-grand-hotel']
        q = mapped(544319782,lm['lon'],lm['lat'])
        axis = unit(q[3]-q[2])
        back = np.array([-axis[1],axis[0]])
        # Use the two surveyed returns on the concave entry side rather
        # than importing the generator's computed tower location.
        center = (q[9]+q[10])*.5 + 20.59*back
        tris = mesh(DISTRICT/lm['file'])
        def top(u,v):
            return max(ray(tris,*(center+axis*u+back*v),1))
        self.assertEqual(lm['replacesOsmIds'],['544319782'])
        self.assertGreater(top(.1,.12),205)
        self.assertLess(top(-62,-6),28)
        self.assertLess(top(62,0),28)
        self.assertAlmostEqual(top(-2,-27),10.47,delta=.2)
        self.assertAlmostEqual(top(4,24),132.7,delta=.45)

    def test_nuode_split_is_complete_and_keeps_the_hotel_provisional(self):
        ids = ['581869889', '581869890', '1020171745']
        expected = ['nuode-wealth-center', 'nuode-wealth-center-nw', 'nuode-wealth-podium']
        rows = {expected[0]: dict(replacesOsmIds=ids)}
        with self.assertRaisesRegex(ValueError, 'both towers'):
            split_compounds(rows, [s for s in self.spec if s.id == expected[0]])
        self.assertIn(expected[0],rows)
        split_compounds(rows,self.spec)
        self.assertNotIn(expected[0],rows)
        for oid, slug in zip(ids,expected,strict=True):
            self.assertEqual(self.owners[oid], [slug])
            self.assertEqual(self.rows[slug]['replacesOsmIds'], [oid])
        self.assertEqual(self.rows[expected[1]]['floors'],12)
        self.assertFalse(self.rows[expected[1]]['photoVerified'])
        self.assertFalse(self.rows[expected[2]]['countsTowardBuildingCoverage'])
        tower = self.rows[expected[0]]
        core = sample(tower, tower, mesh(DISTRICT/tower['file']))
        self.assertLess(max(core),tower['heightM']-5)

    def test_agriculture_split_and_roof_grilles(self):
        from hangzhou_shixin import agriculture as ag
        base = ag.PODIUM
        legacy = {base: dict(replacesOsmIds=[str(ag.BASE), str(ag.EAST)],
                             qualityTier='procedural-footprint')}
        with self.assertRaisesRegex(ValueError, 'all three towers'):
            split_compounds(legacy, [s for s in self.spec if s.id == ag.NAMES[ag.EAST]])
        split_compounds(legacy, self.spec)
        self.assertEqual(legacy[base]['replacesOsmIds'], [str(ag.BASE)])
        podium = self.rows[base]
        self.assertFalse(podium['countsTowardBuildingCoverage'])
        self.assertAlmostEqual(podium['heightM'], 20.84)
        self.assertEqual(podium['floors'],4)
        mesh_base = mesh(DISTRICT/podium['file'])
        self.assertGreater(max(ray(mesh_base,-28.,12.,1)),19.1)
        self.assertLess(max(ray(mesh_base,-41.,12.,1)),15.)
        # At the upper level the skew grille carries real voids over the
        # recessed roof. It must not overlap any of the three towers.
        hits = [max(ray(mesh_base,-29.,z,1)) for z in np.linspace(12.,42.,91)]
        self.assertGreater(max(hits)-min(hits),1.17)
        q=mapped(ag.BASE,podium['lon'],podium['lat'])
        footprint,_,_=ag.pavilion_frame(ag.shops(q))
        for oid in ag.WINGS:
            self.assertTrue(footprint.disjoint(Polygon(mapped(oid,podium['lon'],podium['lat']))))
        # Check the delivered files. The two taller crests and lower south
        # corner must agree with the visible envelopes in the May panorama.
        enu = LocalENU(120.25, 30.18)
        for k,left,right,top in ((ag.NW,296,327,294),(ag.EAST,263,293,293),(ag.SOUTH,246,277,320)):
            lm = self.rows[ag.NAMES[k]]
            triangles = mesh(DISTRICT/lm['file'])
            self.assertEqual(lm['replacesOsmIds'], [str(k)])
            self.assertTrue(lm['heightEstimated'])
            self.assertAlmostEqual(max(sample(lm,lm,triangles)), ag.DECK[k]+1.361, delta=.02)
            roof = triangles.reshape(-1,3)
            roof = roof[roof[:,1] > ag.DECK[k]-.05]
            x,z = enu.to_xz(lm['lon'],lm['lat'])
            dx = 2061.47 - x - roof[:,0]
            dz = -5427.554 - z - roof[:,2]
            col = 766.2 + np.arctan2(dz,dx)*543
            row = 344.9 - np.arctan2(roof[:,1]-30.5,np.hypot(dx,dz))*543
            for actual,want in ((col.min(),left),(col.max(),right),(row.min(),top)):
                self.assertAlmostEqual(actual, want, delta=2.1)
            # A diagonal screen should expose both the beams and the deck.
            samples = [max(ray(triangles, x, -4.78, 1)) for x in np.linspace(-10.,10.,41)]
            self.assertGreater(max(samples)-min(samples), 1.28)

    def test_crown_and_vent_clearances(self):
        for oid in (581869885,581869886,920617150,920617151):
            lm = self.rows[self.owners[str(oid)][0]]
            shape = mesh(DISTRICT/lm['file'])
            # No box or duplicated low roof in the centre of a screened well.
            self.assertAlmostEqual(max(sample(lm,lm,shape)),lm['heightM']-7.5,delta=.3)
            self.assertGreater(shape[...,1].max(),lm['heightM']-.15)
        west,east = (self.rows[self.owners[str(k)][0]] for k in (581869886,581869885))
        self.assertEqual(west['floors'],28)
        self.assertEqual(east['floors'],28)
        self.assertFalse(len(sample(east,west,mesh(DISTRICT/west['file']))))
        self.assertFalse(len(sample(west,east,mesh(DISTRICT/east['file']))))

    def test_lofts_keep_folded_elevations_and_two_level_window_reveals(self):
        from hangzhou_shixin import jiajing as jj
        corners=[]
        for i,k in enumerate(jj.ORDER):
            lm=self.rows[jj.HOUSES[k]]
            self.assertEqual(lm['floors'],11)
            self.assertNotIn('tallBuildingRank',lm)
            self.assertTrue(lm['heightEstimated'])
            q=jj.plan(mapped(k,lm['lon'],lm['lat']),k)
            corners.append(np.sign(q[3,1]-q[2,1]))
            tri=mesh(DISTRICT/lm['file'])
            # Hit the short east end through a clear part of a bay. The white
            # ledge is continuous across both halves of one double-height room.
            p=q[4]+.21*(q[5]-q[4])
            def front(y):
                at=ray(tri,y,p[1],0)
                self.assertTrue(len(at),(k,y))
                return at[-1]
            for h in jj.ROWS[:-1]:
                outer=front(h)
                self.assertGreater(outer-front(h+1.436),.39)
                self.assertGreater(outer-front(h+4.266),.39)
            self.assertAlmostEqual(front(jj.ROWS[-3]+1.436)-front(jj.ROWS[-2]+1.436),
                                   1.413,delta=.08)
            self.assertLess(tri[:,:,1].max(),67.)
            self.assertTrue(all(not len(sample(self.rows[jj.HOUSES[other]],lm,tri))
                                for other in jj.ORDER if other!=k))
        self.assertEqual(corners,[1,-1,1,-1])

    def test_corridor_snapshot(self):
        report = read(DISTRICT.parent/'shixin-corridor.json')
        self.assertEqual(set(report['segments']),{'市心北路','市心中路','市心桥','市心南路'})
        self.assertTrue(all(road['segments'] for road in report['segments'].values()))
        rows = report['footprints']
        self.assertEqual(len({(r['sourceId'],r['part']) for r in rows}), len(rows))
        self.assertEqual(sum(r['candidate'] for r in rows),report['summary']['candidates'])
        seen = set()
        extra = report.get('supplemental', [])
        self.assertEqual(len(extra), report['summary']['supplementalModels'])
        self.assertFalse({r['landmarkId'] for r in rows} & {r['landmarkId'] for r in extra})
        for row in rows+extra:
            self.assertLessEqual(row['distanceM'],report['radiusM'])
            slug = row['landmarkId']
            if row['status']=='current' and row['candidate']:
                self.assertTrue(self.rows[slug].get('countsTowardBuildingCoverage',True))
                self.assertEqual(self.rows[slug]['heightM'],row['modelHeightM'])
                seen.add(slug)
        self.assertEqual(len(seen),report['summary']['currentModels'])
        self.assertIn('hz-xs-refined-232-581869885',seen)
        self.assertNotIn('zhaolonghui-d-park',seen)

    def test_huahong_shared_podium_does_not_fill_either_shaft(self):
        rows = [self.rows[self.owners[k][0]] for k in ('581869887','581869888')]
        combined, west = [mesh(DISTRICT/r['file']) for r in rows]
        # Only the SE GLB contains the public terrace. It stops at both drums.
        self.assertFalse(len(sample(rows[1],rows[0],combined)))
        self.assertFalse(len(sample(rows[0],rows[1],west)))
        for row,triangles in zip(rows,(combined,west),strict=True):
            heights = sample(row,row,triangles)
            self.assertLess(max(heights),row['heightM']-3.)
            self.assertGreater(max(heights),row['heightM']-8.)
            self.assertFalse(any(12 < h < 15 for h in heights))
        mid = {k:.5*(rows[0][k]+rows[1][k]) for k in ('lon','lat')}
        self.assertTrue(any(abs(h-14.42)<.1 for h in sample(mid,rows[0],combined)))

    def test_zhizun_service_wells_are_physically_recessed(self):
        for oid in (581869906, 581869907):
            lm = self.rows[self.owners[str(oid)][0]]
            triangles = mesh(DISTRICT/lm['file'])
            ring = mapped(oid, lm['lon'], lm['lat'])
            edge = (ring[4]+ring[5])*.5
            t = unit(ring[4]-ring[5])
            c = edge + np.array([-t[1],t[0]])*20.3
            x,z = c+t*1.15
            deck = ray(triangles, x, z, 1)
            self.assertTrue(len(deck))
            self.assertLess(max(deck), 73.)
            self.assertGreater(max(ray(triangles, *(c+t*15.), 1)), 74.4)

    def test_wangjing_recess_and_two_roof_heights(self):
        from shapely.geometry import Polygon
        from shapely import union_all
        from hangzhou_shixin.wangjing import split
        lm = self.rows[self.owners['581869902'][0]]
        q = mapped(581869902,lm['lon'],lm['lat'])
        west, east, connection = split(q)
        area = union_all([Polygon(p) for p in (west,east,connection)])
        self.assertLess(Polygon(q).symmetric_difference(area).area,.001)
        tris = mesh(DISTRICT/lm['file'])
        for p in (west,east):
            self.assertGreater(max(ray(tris,*p.mean(0),1)),148.)
        heights = ray(tris,*connection.mean(0),1)
        self.assertGreater(max(heights),16.)
        self.assertLess(max(heights),19.)

    def test_pierced_slab_and_tapered_crown(self):
        # Cast rays through the baked mesh in the surveyed basis. A dark
        # rectangle on an otherwise solid tower must fail this check.
        def local(oid):
            lm = self.rows[self.owners[str(oid)][0]]
            p = mapped(oid,lm['lon'],lm['lat'])
            x,z = unit(p[1]-p[0])
            return mesh(DISTRICT/lm['file']) @ np.array([[x,0,-z],[0,1,0],[z,0,x]])

        slab = local(604681800)
        for y in (51., 93., 131.):
            self.assertFalse(len(ray(slab,.1,y,2)), y)
            self.assertGreaterEqual(len(ray(slab,24.,y,2)), 2)
        for y in (32., 70., 112.):
            self.assertGreaterEqual(len(ray(slab,.1,y,2)), 2)
        crown = local(1011581689)
        for axis in (0,2):
            upper = crown[:,:,axis][crown[:,:,1] > 220.]
            mid = crown[:,:,axis][(crown[:,:,1]>99.) & (crown[:,:,1]<121.)]
            self.assertLess(np.ptp(upper), np.ptp(mid)-7.)

    def test_subordinate_heights_in_low_lod(self):
        origin = read(DISTRICT/'manifest.json')['origin']
        # The parent pivot can fall within the tower. Probe a point on the
        # annex itself and check the highest visible layer at each position.
        tests = [(581869894, [0,1,2,5], 21.4), (1020171732,[1,2,3,4],32.7),
                 (604681800,None,150.), (604681804,None,156.), (605314795,None,92.)]
        for path in (DISTRICT/'buildings/low.glb', DISTRICT.parent/'metro/districts/xiaoshan-low.glb'):
            low = mesh(path)
            for oid,idx,h in tests:
                lm = self.rows[self.owners[str(oid)][0]]
                p = mapped(oid,origin['lon'],origin['lat'])
                x,z = (p[idx] if idx else p).mean(0)
                tops = ray(low,x,z,1)
                self.assertTrue(len(tops),(oid,path))
                self.assertAlmostEqual(tops[-1]-lm['baseAltM'],h,delta=2.,msg=f'{oid}: {path}')

    def test_skylines_clear_of_speculative_roof_boxes(self):
        for s in self.spec:
            if not s.id.startswith('hangzhou-skp-'):
                continue
            lm = self.rows[s.id]
            tris = mesh(DISTRICT/lm['file'])
            height = sample(lm, lm, tris)
            self.assertLess(max(height), lm['heightM']-6.)
            self.assertGreater(max(height), lm['heightM']-13.)

    def test_benjing_envelopes_and_folded_corners(self):
        for oid,height,levels in [(605026701,180,43),(605026702,100,25),
                                  (605026698,150,40),(605026700,100,28),
                                  (605026697,197.65,43)]:
            lm = self.rows[self.owners[str(oid)][0]]
            group = mesh(DISTRICT/lm['file'])
            self.assertAlmostEqual(group[...,1].max(),height,delta=.04)
            self.assertAlmostEqual(max(sample(lm,lm,group)),height-.94,delta=.07)
            self.assertEqual(lm['floors'],levels)
            q = mapped(oid,lm['lon'],lm['lat'])
            if oid in (605026701,605026702):
                # A square backing prism would catch a vertical ray in
                # every one of these four deep recesses.
                turns = np.delete(q,10 if oid==605026701 else 4,axis=0)
                for corner in (1,4,7,10):
                    a = turns[corner]
                    p = a+unit(turns[corner-1]-a)*5.+unit(turns[corner+1]-a)*5.
                    self.assertFalse(len(ray(group,*p,1)),(oid,corner))
            if oid==605026697:
                for v in q:
                    # Each folded corner reaches full width only at
                    # intermediate levels, below the triangular head.
                    y = ray(group,*(v*.9),1)
                    self.assertTrue(len(y))
                    self.assertLess(y[-1],height-22)
                    self.assertGreater(y[-1],106.)
            if oid==605026700:
                self.assertFalse(lm['photoVerified'])
                self.assertNotIn('tallBuildingRank',lm)

    def test_individually_addressable_shixin_proxies(self):
        from hangzhou_shixin.silhouettes import PLANS, SITES, tile_sites
        city = DISTRICT.parent
        metro = read(city/'metro.json')
        stats = metro['districtLayers']['xiaoshan']['stats']
        expected = set(PLANS) | set(SITES)
        self.assertEqual(stats['landmarkSilhouettes'], len(expected))
        self.assertEqual(stats['silhouetteSourceCount'], sum(len(v[0]) for v in PLANS.values()))

        def proxies(path):
            return [mat['name'].split('__', 1)[1] for mat, _, _ in primitives(city/path)
                    if mat['name'].startswith('landmark_proxy__')]

        # Material suffixes are live viewer IDs, including when a single
        # model replaces multiple source parts. A shared suffix is not OK.
        for path in ('xiaoshan/buildings/low.glb', 'metro/districts/xiaoshan-low.glb'):
            self.assertCountEqual(proxies(path), expected)
        represented = []
        for tile in metro['contextTiles']:
            if tile['stats'].get('landmarkSilhouettes') or tile_sites(tile['bounds']):
                represented.extend(k for k in proxies(tile['layers']['buildings']['low']) if k in expected)
        self.assertCountEqual(represented, expected)

    def test_hangfachang_placement_and_open_crowns(self):
        from hangzhou_shixin.sites import SITES
        from hangzhou_shixin.silhouettes import tile_sites
        city = DISTRICT.parent
        district = read(DISTRICT/'manifest.json')
        targets = {'inlong-tower-a': (67.40, 73.), 'inlong-tower-b': (69.07, 70.3),
                   'wangjiaocheng-gold': (73.32, 73.8)}
        for key, (deck, _) in targets.items():
            lm, site = self.rows[key], SITES[key]
            self.assertEqual(lm['replacesOsmIds'], [])
            self.assertEqual(lm['footprintSource'], 'photo-estimate')
            self.assertAlmostEqual(lm['baseAltM'], site.grade, delta=.01)
            self.assertAlmostEqual(lm['metroBaseAltM'], site.city_grade, delta=.01)
            self.assertAlmostEqual(max(sample(lm, lm, mesh(DISTRICT/lm['file']))), deck, delta=.03)

        metro = read(city/'metro.json')
        variant = metro['districtLayers']['xiaoshan']
        layers = [(DISTRICT, district['layers']['buildings'], district['origin'], targets, 'baseAltM'),
                  (DISTRICT, variant['buildings'], district['origin'], targets, 'metroBaseAltM')]
        for tile in metro['contextTiles']:
            keys = set(tile_sites(tile['bounds'])) & targets.keys()
            if keys:
                layers.append((city, tile['layers']['buildings'], tile['origin'], keys, 'metroBaseAltM'))
        for root, layer, origin, keys, grade in layers:
            low = mesh(root/layer['low'])
            mid = mesh(root/layer['mid']) if layer['mid'] else None
            for key in keys:
                lm = self.rows[key]
                if mid is not None:
                    self.assertFalse(len(sample(lm, origin, mid)), (key, layer))
                self.assertAlmostEqual(max(sample(lm, origin, low)) - lm[grade],
                                       targets[key][1], delta=.06, msg=key)

    def test_residential_decks_and_entrances(self):
        from hangzhou_shixin.residence import frame
        city = DISTRICT.parent
        tile = next(t for t in read(city/'metro.json')['contextTiles'] if t['id']=='r2c4')
        terrain = mesh(city/tile['layers']['terrain']['mid'])
        for s in self.spec:
            if s.city_grade is None or s.category != 'residential':
                continue
            lm = self.rows[s.id]
            h = max(sample(lm, tile['origin'], terrain))
            self.assertAlmostEqual(lm['metroBaseAltM'], h, delta=.085, msg=s.id)
            lijin = s.id.startswith('jiangnan-lijin-')
            (x,z),(u,v),w,d = frame(mapped(s.oid,lm['lon'],lm['lat']),0 if lijin else 1)
            local = (mesh(DISTRICT/lm['file'])-[x,0,z]) @ [[u,0,-v],[0,1,0],[v,0,u]]
            if s.id.startswith('wanhe-residence-'):
                roof = s.height-4.63
                self.assertTrue(lm['heightEstimated'])
                self.assertAlmostEqual(max(ray(local, .21, -4., 1)), s.height, delta=.01)
                for sign in (-1., 1.):
                    self.assertAlmostEqual(max(ray(local, sign*5., 1.5, 1)), roof, delta=.01)
                    # Both loggias turn through 90 degrees, so the corner
                    # of the nominal envelope must be clear above grade.
                    self.assertTrue(len(ray(local, sign*13., 5.95, 1)) > lm['floors'])
                    self.assertLess(max(ray(local, sign*16., 7.81, 1)), 5.)
                continue
            deck = max(ray(local,.123,.11,1))
            self.assertLess(deck, s.height-1.7, s.id)
            if not lijin:
                continue
            self.assertAlmostEqual(deck, s.height-2.61, delta=.015, msg=s.id)
            for side in (-1,1):
                # At the abscissa of every support the overhang must be
                # the uppermost surface, including the two downhill ones.
                for x0 in (w-.872,w-4.052):
                    for z0 in (-.581,-4.67,-d+2.18):
                        cap = np.interp(z0, [-d+.15,-d+3.245,.432], [2.045,2.074,.998])
                        hits = ray(local, side*x0, -z0, 1)
                        self.assertAlmostEqual(max(hits), deck+cap+.24, delta=.008, msg=s.id)
                self.assertGreater(max(ray(local, side*(w+.622), .693, 1)), deck-6, s.id)

    def test_hemeijia_number_one_is_one_slab_with_two_wings(self):
        from hangzhou_shixin import hemeijia as hm
        from build_hangzhou_shixin import join_hemeijia
        slug = hm.identity(26)
        lm = self.rows[slug]
        self.assertEqual(self.owners[str(hm.WEST_WING)], [slug])
        self.assertNotIn(hm.identity(27), self.rows)
        self.assertEqual(self.rows[hm.identity(20)]['floors'], 34)
        for k in (19,24,25):
            self.assertFalse(self.rows[hm.identity(k)]['photoVerified'])
        q, west = [mapped(oid,lm['lon'],lm['lat']) for oid in (hm.EAST_WING,hm.WEST_WING)]
        joint = hm.hinge(q,west)
        for part in (q,west):
            self.assertGreater(Polygon(joint).intersection(Polygon(part)).area, 5.)
        group = mesh(DISTRICT/lm['file'])
        all_low = mesh(DISTRICT/'buildings/low.glb')
        mid = mesh(DISTRICT/'buildings/mid.glb')
        origin = read(DISTRICT/'manifest.json')['origin']
        pivot = LocalENU(origin['lon'], origin['lat']).to_xz(lm['lon'], lm['lat'])
        for ring in (q,west,joint):
            x,z = ring.mean(0)
            deck = max(ray(group,x,z,1))
            self.assertAlmostEqual(deck, hm.height(26)-hm.HEAD, delta=.92)
            x,z = pivot + ring.mean(0)
            self.assertFalse(len(ray(mid,x,z,1)))
            self.assertAlmostEqual(max(ray(all_low,x,z,1))-lm['baseAltM'], deck, delta=3.)
        # A rerun cannot drop a separately reviewed asset.
        rows = {hm.identity(27): dict(replacesOsmIds=[str(hm.WEST_WING)],photoVerified=True)}
        with self.assertRaises(ValueError):
            join_hemeijia(rows, self.spec)
        self.assertIn(hm.identity(27), rows)

    def test_ganghui_slotted_crowns_and_separate_podium(self):
        from hangzhou_shixin import ganghui as ge
        base = self.rows['ganghui-retail']
        shell = mesh(DISTRICT/base['file'])
        self.assertAlmostEqual(max(ray(shell, 0, 0, 1)), ge.BASE_TOP-.386, delta=.002)
        self.assertLessEqual(shell[..., 1].max(), ge.BASE_TOP+.015)
        for oid in (ge.NORTH, ge.SOUTH):
            tower = self.rows[self.owners[str(oid)][0]]
            self.assertFalse(len(sample(tower, base, shell)))
            facade = mesh(DISTRICT/tower['file'])
            self.assertAlmostEqual(facade[..., 1].max(), ge.CAP, delta=.002)
            self.assertAlmostEqual(max(ray(facade, 12.7, 6., 1)), ge.DECK, delta=.002)
            self.assertLess(max(ray(facade, 0, 0, 1)), ge.CAP-1.55)
            # A horizontal ray passes through both screens but must hit
            # the curtain glass immediately below the service deck.
            for x in (11.65, 13.85, 15.54):
                self.assertFalse(len(ray(facade, x, 174.15, 2)))
                self.assertEqual(len(ray(facade, x, 170.7, 2)), 2)

    def test_minshang_approach_is_clear_through_both_lods(self):
        from hangzhou_shixin import minshang
        lm = self.rows[minshang.SLUG]
        q = mapped(minshang.SOURCE, lm['lon'], lm['lat'])
        u,v = minshang.axis(q)
        model = mesh(DISTRICT/lm['file']) @ [[u,0,-v],[0,1,0],[v,0,u]]
        self.assertFalse(len(ray(model, -4., 16., 1)))
        self.assertLess(max(ray(model, -1.2, -24., 1)), minshang.CAP-.78)
        self.assertAlmostEqual(max(ray(model, -15.11, -18.2, 1)), minshang.DECK, delta=.005)
        for x in (-26.,19.):
            self.assertLess(max(ray(model, x, 8., 1)), 16.)
        manifest = read(DISTRICT/'manifest.json')
        far = mesh(DISTRICT/manifest['layers']['buildings']['low'])
        x,z = LocalENU(manifest['origin']['lon'], manifest['origin']['lat']).to_xz(lm['lon'], lm['lat'])
        self.assertFalse(len(ray(far, x-4*u-16*v, z-4*v+16*u, 1)))

    def test_yunzhen_gallery_and_recessed_roofs(self):
        city = DISTRICT.parent
        tile = next(t for t in read(city/'metro.json')['contextTiles'] if t['id']=='r2c4')
        district = read(DISTRICT/'manifest.json')
        grades = [(t['origin'], mesh(folder/t['layers']['terrain']['mid']), key)
                  for t, folder, key in ((district, DISTRICT, 'baseAltM'), (tile, city, 'metroBaseAltM'))]
        pair = [self.rows['yunzhen-'+name] for name in ('northwest', 'southeast')]
        for i, lm in enumerate(pair):
            for origin, terrain, key in grades:
                self.assertAlmostEqual(max(sample(lm, origin, terrain)), lm[key], delta=.04)
            self.assertTrue(lm['heightEstimated'])
            self.assertEqual(lm['floors'], 22)
            self.assertEqual(lm['replacesOsmIds'], [str(1089987752+i)])
            g = mesh(DISTRICT/lm['file'])
            other = pair[1-i]
            self.assertFalse(len(sample(other, lm, g)))
            enu = LocalENU(lm['lon'],lm['lat'])
            gap = np.array(enu.to_xz(other['lon'], other['lat']))*.5
            link = ray(g, *gap, 1)
            if i == 0:
                self.assertAlmostEqual(max(link), 12.43-.94, delta=.016)
            else:
                self.assertFalse(len(link))
            # The exposed deck beside each lift core is below the parapet.
            q = mapped(1089987752+i, lm['lon'], lm['lat'])
            u,v = unit(q[1] - q[0])
            local = g @ [[u,0,-v],[0,1,0],[v,0,u]]
            self.assertAlmostEqual(max(ray(local, 12.83, 2.84, 1)), 96.43, delta=.015)
            self.assertAlmostEqual(max(ray(local, -6.82, 0., 1)), 103., delta=.015)

    def test_wanhe_street_lettering_and_office_alignment(self):
        from hangzhou_shixin.residence import frame
        prefix = 'wanhe-residence-'
        for oid, direction in ((581869876, 'court'), (581869877, 'east'), (581869878, 'north')):
            lm = self.rows[prefix+direction]
            self.assertEqual(lm['replacesOsmIds'], [str(oid)])
            (x,z),(u,v),_,_ = frame(mapped(oid,lm['lon'],lm['lat']), 1)
            tris = mesh(DISTRICT/lm['file'])
            local = (tris-[x,0,z]) @ [[u,0,-v],[0,1,0],[v,0,u]]
            # Only the north slab has channel letters proud of the central pier.
            high = local.reshape(-1, 3)
            high = high[(abs(high[:,0]) < 2.3) & (high[:,1] > 63) & (high[:,1] < 95)]
            if direction == 'north':
                self.assertAlmostEqual(float(high[:,2].min()), -8.649, delta=.016)
            else:
                self.assertGreater(high[:,2].min(), 0.)
            for other in ('581869885', '581869886'):
                self.assertFalse(len(sample(self.rows[self.owners[other][0]], lm, tris)))

    def test_north_bank_occlusion(self):
        # Fit to the original 4240x2832 frame of minhe-north. The six
        # independent controls are the top centres of Shanshui A, Bodi C,
        # the Guili pair and the two Zhaolonghui frames. The fit is for
        # image identification, not a surveyed camera coordinate.
        yaw, pitch = .7418, .0118
        forward = np.array([np.cos(yaw),np.sin(yaw)])
        across = np.array([-forward[1],forward[0]])

        def project(oid):
            xz = mapped(oid,120.25,30.18)-[-2818.255,-8448.747]
            y = self.rows[self.owners[str(oid)][0]]['heightM']-92.976
            depth = xz@forward
            scale = 2836.08/(depth*np.cos(pitch)+y*np.sin(pitch))
            u = 2120+scale*(xz@across)
            v = 1416+scale*(depth*np.sin(pitch)-y*np.cos(pitch))
            return min(u),max(u),v.mean(),depth.mean()

        # Only a sliver of Boee A is visible. The 100 m Blossom B is
        # both farther away and behind the foreground frame on the left.
        left = project(920617151)[1]
        right = project(920617150)[0]
        self.assertLess(left,2042)
        self.assertGreater(right,2042)
        a,b,y,depth = project(605026702)
        self.assertLess(a,left)
        self.assertGreater(b,right)
        self.assertAlmostEqual(y,1441,delta=6)
        self.assertLess(project(605026700)[1],left)
        self.assertGreater(project(605026700)[3],depth+60)
        # In the overlapping silhouettes the bank rises above the
        # nearer rounded building, but sits behind its upper windows.
        for oid,x,top in [(605026698,1948,1394),(605026697,1951,1349),(605026701,1986,1365)]:
            a,b,y,d = project(oid)
            self.assertTrue(a<x<b)
            self.assertAlmostEqual(y,top,delta=15)
        self.assertGreater(project(605026697)[3],project(605026698)[3])


if __name__ == '__main__':
    unittest.main()
