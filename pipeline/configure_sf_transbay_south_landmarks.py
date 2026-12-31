#!/usr/bin/env python3
"""Audit and place the nine independent southern Transbay models."""
from pathlib import Path
import json,math
import numpy as np
from build_sf_transbay_south_landmarks import REGION,RAW,REF,SPECS,GENERATOR,load,write

AUDIT={
 'avery':('The Avery','OMA (Shohei Shigematsu and Jason Long); Fougeron Architecture podium.','56-storey sculpted reinforced-concrete residential tower with glazed envelope.',
 ['Dark blue reflective glass; opposite tapering faces pivot at the 33rd-floor datum.','Narrow projecting vertical fins and the recessed narrow glazed upper bays are visible; roof is a flat-topped angular screen.','Broad lower podium, blue/black glazing, silver window frames and street-base red cladding.'],
 ['https://www.oma.com/projects/the-avery','https://www.archdaily.com/919113/the-avery-mixed-use-building-oma'],
 ['Street-level eastern view shows deep blue glass angled facade, faceted upper mass, white projecting fins and lower dark glass/brick podium.']),
 'rincon':('One Rincon Hill South Tower','Solomon Cordwell Buenz; Magnusson Klemencic Associates.','Slender concrete core and floor-to-ceiling glass with outriggers and rooftop wind damper.',
 ['Curving end wall and opposite near-flat face match separate OSM south tower part.','Turquoise glazed wall, continuous pale horizontal spandrels, thick white vertical edge columns and stacks of projecting balconies.','Raised rounded mechanical penthouse and taller silhouette compared to North Tower; common hillside podium and townhouses allocated to this model.'],
 ['https://scb.com/project/one-rincon-hill/','https://www.conservation.ca.gov/cgs/documents/program-smi/seminar/smip12/P6_Paper_Huang_Others.pdf','https://www.enr.com/articles/33300-one-rincon-hill-townhomes'],
 ['2015 southern view, taller left-hand south tower identified against the visibly shorter north tower; crown cut-back, pale slab bands and narrow turquoise curtain wall.']),
 'harrison':('The Harrison (One Rincon Hill North Tower)','Solomon Cordwell Buenz.','Independent slender reinforced-concrete north tower with curved glass end wall, separate from South Tower above a common podium.',
 ['Blue-green reflective curtain wall, repeating pale horizontal bands and narrow balconies.','White structural piers frame rounded end wall. White rounded raised mechanical cap.','North tower has its own mapped OSM part and distinct location; common podium geometry is included by One Rincon Hill South Tower.'],
 ['https://scb.com/project/one-rincon-hill/','https://www.webcor.com/projects/the-harrison','https://commissions.sfplanning.org/cpcpackets/2012.0056X.pdf#page=41'],
 ['West-side street view confirms blue glass, pale horizontal slab lines, stacked balcony wells and curved cap.','East view confirms rounded end cap, vertical white pilasters and curved blue curtain wall.']),
 'mission':('555 Mission Street','Kohn Pedersen Fox; Heller Manus Architects.','Steel-framed office tower with glazed exterior, vertical glazed/metal fins and stepbacks.',
 ['Glass facade extends from the tall lobby to upper screening; slim dark blue-gray vertical mullions and accent fins.','Lower mass projects further; sculpted setback shoulder gives a distinct narrow principal shaft.','Roof parapet and screened mechanical structure are represented geometrically.'],
 ['https://www.kpf.com/project/555-mission-street','https://www.skyscrapercenter.com/building/555-mission-street/9085'],
 ['Elevated 2021 Salesforce Park photograph confirms angular setback mass, blue-gray glazing and close-spaced vertical fins.','January 2008 construction photograph confirms steel floor framing and the tiered crown; temporary crane is excluded.']),
 'fremont340':('340 Fremont Street','Handel Architects.','Residential tower with curved curtain wall contrasted against stiff precast concrete weave, atop a podium.',
 ['West side curving blue glass and true beveled crown line, opposite pale precast grid with dark punched windows.','Vertical stacks of private projecting glass-rail balconies on narrow edges.','Separate tall pale mechanical screen and lower volume aligned to OSM tower and podium.'],
 ['https://handelarchitects.com/project/340-fremont-street','https://sfyimby.com/2021/02/number-43-340-fremont-street-soma-san-francisco.html','https://commissions.sfplanning.org/hpcpackets/2004.0552E.pdf#page=12'],
 ['Southeast street photograph confirms the cream precast grid face, blue glazing, projecting balconies, flat screen crown.','Southwest street photograph reveals contrasting curved blue-glass face with a pale punched-window edge and upper roof screen.']),
 'folsom':('500 Folsom (Transbay Block 9)','Fougeron Architecture.','42-storey residential tower and nine-storey podium, sculpted as vertically stacked maisonettes with shade fins.',
 ['Four stacked tower segments separated by slim horizontal setbacks and bands; deep narrow exposed metal shading fins.','Narrow recesses on each group of floors form inset balconies, with red terracotta accent surfaces.','Lower podium has brick red, dark gray and glass volumes and has a separate mapped parent outline.'],
 ['https://www.fougeron.com/500-folsom','https://www.skyscrapercenter.com/building/500-folsom/16460'],
 ['Street view shows side loggias, pale thin fins across glazed facade, visible maisonette groups and red brick-toned podium.','Elevated 2025 Salesforce Tower photograph shows the flat roof deck inside the perimeter screen and grouped four tower masses; camera height above grade is unknown.','Side street photograph confirms strong vertical slats, horizontal dividing bands and reddish vertical recesses.']),
 'jasper':('Jasper (45 Lansing Street)','HKS / Swedroe Architects; Stanley Saitowitz interior design.','Residential reinforced concrete tower, post-tensioned floor slabs, partial glazed and precast envelope.',
 ['Predominant slender rectangular form, contrasting white/silver precast vertical piers and dark glazing.','Upper roofline has white raised screen and mechanical enclosures on one side; glass and aluminum roof screen from planning elevation.','Further balcony and dark-glazed bands on side elevations, articulated podium base.'],
 ['https://www.crsi.org/case-studies/jasper-45-lansing-street/','https://www.saitowitz.com/jasper-interior-45-lansing','https://default.sfplanning.org/meetingarchive/planning_dept/commissions.sfplanning.org/cpcpackets/2010.1044X.pdf#page=115'],
 ['2021 northward photo displays light vertical piers on the dark facade, slight roof crown step and basement podium.','2015 east-side view confirms glazing strips, balconies and dark shaft edge; temporary street construction excluded.']),
 'fremont399':('399 Fremont Street','Solomon Cordwell Buenz.','42-story residential tower over eight-story podium with floor-to-ceiling curtain wall.',
 ['Two diagonally opposite curved corners, blue reflective curtain wall, narrow balcony recesses running vertically.','Visible rounded/sloping crown and glazed screen rise above main occupied roof.','Source footprint records distinct rectangular podium and curving tower part.'],
 ['https://scb.com/project/399-fremont/','https://commissions.sfplanning.org/cpcpackets/2012.0645X.pdf#page=68','https://sfyimby.com/2021/03/number-43-399-fremont-street-soma-san-francisco.html'],
 ['Street-level photograph shows round corners, blue glazed bands, narrow vertical balcony recess and clean curve at crown.','View from Harrison and First Street confirms asymmetrically curved upper screen and the lower podium mass.']),
 'spera':('Spera SF (33 Tehama)','Arquitectonica.','35-storey glazed residential tower with a slender geometric meander in the patterned curtain wall.',
 ['Broad multi-bay green-blue facade with dark narrow vertical fields and white angular border following central inset.','Repeated edge balconies, pale slab edges, separate enclosed upper roof volumes.','Podium and tapered/stepped roof plan fit the actual rectangular site and elevated photo.'],
 ['https://arquitectonica.com/architecture/project/33-tehama/','https://www.skyscrapercenter.com/building/33-tehama/20613'],
 ['Street view confirms slate-green glass, stacked balconies, central dark strips and pale meander curling around vertical fields.','Elevated view from Salesforce Park confirms two roof-level volumes, vertical dark bands and white framing that crosses the facade in a squared-off line.']),
}


def main():
    data=load(REF)['geometry']
    photo=load(RAW/'south-tall/photos.json')
    original=load(RAW/'osm/tall.json')['buildings']
    tall={r['name']:r for r in original}
    names={'avery':'The Avery','rincon':'One Rincon Hill','harrison':'The Harrison','mission':'555 Mission Street',
           'fremont340':'340 Fremont Street','folsom':'500 Folsom','jasper':'Jasper','fremont399':'399 Fremont Street','spera':'Spera SF'}
    entries=[]
    for k,record in data.items():
        slug,name,en,h,floors,crown,*_=SPECS[k]
        r=tall[names[k]];nameoff,architect,structure,features,official,observations=AUDIT[k]
        refs=[*official,*r['references'],r['osmUrl'],'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json']
        if record['part']:refs.append('https://www.openstreetmap.org/way/'+str(record['part']))
        p=[]
        for im,obs in zip(photo[k],observations):
            assert im.get('source') and im.get('license'),(k,im)
            p.append(dict(author=im['author'],license=im['license'],url=im['source'],
                          imageUrl=im['source'].replace('/wiki/File:','/wiki/Special:FilePath/'),
                          date=im['date'],observation=obs,cameraView=f"Photo date {im['date']}; coordinates {', '.join(im['cameraCoordinates']) or 'unknown'}. Actual AGL unavailable.",
                          cameraHeightAGLM=None))
        model_notes=[
          'Geometry follows real OSM polygon and separately mapped tower part where available, with reconstructed approximate floor-level contours; specific photographs were downloaded and visually reviewed. Glazing refractive/reflective appearance, individual reveal depth, frame width, roof screen offset and balcony count are simulated from visual evidence, not fabrication drawings.',
          f"USGS CA_SanFrancisco_1_B23 local classified point-cloud relative-height quantiles (P20, P50, P75, P90, P95, P99, P99.9): {record['lidarQuantilesM']} m; local roof returns can include neighboring facade returns. NAVD88 bare-earth sampled origin ground {record['base']} m. Source shape, profile and sampled height statistics in building/references/south-tower-geometry.json.",
          'Night lighting is a restrained individual-window interior illumination simulation and standard project scene modes, with no claimed exact dynamic facade choreography; no exact nighttime operating pattern verified.',
          'No reference image pixels included; geometry and materials are original. Reference-only photo citation respects the listed source license.'
        ]
        if k=='fremont399':
            model_notes.append('The CVU tall list reports 121.9m, matching the occupied roof datum; OSM tower part records 134m and builder-derived 440ft/134.1m structural top includes the visible mechanical/screen crown. Model overall height is 134.1m, retains the rank 61 reference.')
        if k in ('rincon','harrison'):model_notes.append('Independent physical towers have separate OSM building:part IDs way/944990390 and way/944990391. The shared podium footprint way/260320982 is removed once from background and modeled by the south tower. Heights/floor counts vary with datum and podium counting; the published CVU tall list dimensions are used here.')
        if k=='rincon':model_notes.append('Architect descriptions use 641 ft including the different lowest ground reference; CVU 184.4m matches the upper hill base reference more closely and local point-cloud roof returns.')
        dossier=dict(architecturalAudit=dict(officialName=nameoff,architect=architect,architecturalHeightM=h,
                                           floors=floors,structuralSystem=structure,keyFeaturesVerified=features,
                                           modelAssumptions=model_notes,referenceSources=refs,photoReferences=p,
                                           nightLighting=dict(signature='Scenario-based selective window occupancy glow, warm entrance lighting. Actual lighting program unknown.',supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_glass_clear_structural','mat_led_accent_secondary'])))
        write(REGION/'building'/f'{slug}.json',dossier)
        parent=np.array(record['parent']);tower=np.array(record['tower'])
        extent=float(np.linalg.norm(parent if k!='harrison' else tower,axis=1).max()+2)
        entry=dict(id=slug,name=name,nameEn=en,category='tower',file=f'landmarks/{slug}.glb',
                   lon=record['lon'],lat=record['lat'],baseAltM=record['base'],yawDeg=0,scale=1.,
                   cutoutRadiusM=0,replacesOsmIds=[record['uid']],heightM=h,extentRadiusM=round(extent,2),
                   tallBuildingRank=r['rank'],focusDistanceM=round(h*2.15,1),focusYawDeg=35,
                   focusPitchDeg=8,description=name+'，真实建筑轮廓、分层屋冠、立体幕墙及独立夜间窗灯。',
                   descriptionEn='; '.join(features),author='TheWorld contributors (Codex)',generator=GENERATOR,license='CC-BY-4.0')
        if k in ('rincon','harrison'):entry['towerPartId']=f"way/{record['part']}"
        entries.append(entry)
    write(RAW/'wuhanbridge-entries.json',{'landmarks':entries})


if __name__=='__main__':main()
