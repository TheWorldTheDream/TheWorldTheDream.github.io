#!/usr/bin/env python3
"""Refresh the seven photo-refined Sydney tower dossiers without rebuilding base GIS layers."""
from pathlib import Path
import hashlib,json
from sync_building_provenance import inspect_glb_provenance
from build_sydney_town_hall_tower_registry import ymax

ROOT=Path(__file__).resolve().parents[1]
CITY=ROOT/'oceania/australia/new-south-wales/sydney'
DETAILS={
 'town-hall':{
    65:'Close actual facade photograph confirms slender recessed secondary metal window jambs between the substantial dark vertical piers and deep projecting white horizontal floor blades. The independent 3D jambs have physical depth.',
    133:'Elevated 2026 exterior photograph shows deeply angled modular precast openings. Each punched glazing aperture now has a separate solid projecting upper concrete hood, sloped soffit, triangular side profile and lower sill.',
 },
 'king-street-north':{
    61:'The real angular balcony ribbons are accompanied by distinct slender folded metal handrails and vertical glazing-mullion profiles, following the actual street/detail photographs.',
    98:'The observed fine square curtain-wall glazing pattern is resolved with independent recessed slender metal secondary mullions across each broad glazed bay.',
    106:'Actual 2017 street photograph shows a combination of wide spaced pale structural vertical piers, dark narrow glazing subdivisions and deep horizontal concrete floor bands. The geometry now models those independently recessed window mullions and projecting primary vertical piers.',
 },
 'pitt-street-sydney-tower':{
    88:'Close actual exterior photographs show the salmon-colored facade grid and multiple narrower glazing units inside each bay. Independent recessed dark metal jambs subdivide the blue glass within the original stone surround.',
    114:'Actual exterior photograph has broad central dark-blue glazing bounded by lighter pale spandrel zones at both side edges. Modeled recessed individual window jambs, side sill stripes, robust edge piers and the inset rooftop dark mechanical strip beneath the projecting crown rim.',
 },
}

def load(path):return json.loads(path.read_text())
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')

def main():
    for district,updates in DETAILS.items():
        region=CITY/district;regpath=region/'landmarks/registry.json';reg=load(regpath);raw=ROOT/'raw-sources/sydney'/district
        modeldetails=load(raw/'tower-model-details.json')
        for lm in reg['landmarks']:
            rank=lm.get('tallBuildingRank');note=updates.get(rank)
            if not note:continue
            g=inspect_glb_provenance(region/lm['file'])
            if not (25000<=g['triangles']<=160000 and g['bytes']<=8*1024*1024 and g['primitives']<=16):raise ValueError(f"Geometry budget for {lm['id']}: {g}")
            lm['stats']=g
            path=region/'building'/(lm['id']+'.json');d=load(path);a=d['architecturalAudit'];a['materialIds']=sorted(set(g['materialSlots']));bottom,peak=ymax(region/lm['file']);a['modelMaximumY']=peak;a['coordinateAudit']['lowestLocalY']=bottom
            m=next(v for v in modeldetails.values() if v['slug']==lm['id']);a['modelMassTiers']=m['modelTiers']
            if note not in a['keyFeaturesVerified']:a['keyFeaturesVerified'].append(note)
            save(path,d);print(district,rank,lm['id'],g['triangles'],g['bytes'],g['primitives'],g['sha256'][:12])
        save(regpath,reg)
        # Source compiler's exact content-addressed build identity. Keep compiled
        # base layers, terrain, footprint coverage and metadata byte-for-byte.
        digest=hashlib.sha256()
        for glb in sorted(region.glob('*/*.glb')):digest.update(glb.read_bytes())
        digest.update(regpath.read_bytes());manifest=load(region/'manifest.json');manifest['buildId']='v5-'+digest.hexdigest()[:12]
        save(region/'manifest.json',manifest)
        readme=region/'README.md';existing=readme.read_text();payload=sum(p.stat().st_size for p in region.glob('*/*.glb'))/1024**2
        summary='\nPhoto-detail refinement: '+', '.join(f'rank {n}' for n in updates)+' gained physical façade or rooftop components matched to the already inspected actual source images. Their updated models each have at least 25,000 triangles, fewer than 16 primitives and at most 8 MiB. Current total GLB payload: '+f'{payload:.2f} MiB.'+'\n'
        if 'Photo-detail refinement:' not in existing:readme.write_text(existing+summary)

if __name__=='__main__':main()
