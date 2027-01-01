#!/usr/bin/env python3
"""Losslessly retain geometry while quantizing context RGB to core glTF RGBA8.

Only a tightly packed FLOAT VEC3 COLOR_0 accessor may change. Every other
buffer-view payload is asserted byte-identical, including positions, normals,
UVs, indices and any embedded image. There is no geometry reduction or Draco
dependency. The maximum change in each linear RGB component is 1/510.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import tempfile

import numpy as np

MAX_ERROR = 1 / 510


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack_glb(data):
    if len(data) < 28 or struct.unpack_from('<III', data) != (0x46546c67, 2, len(data)):
        raise ValueError('Expected a complete glTF 2 binary')
    length, kind = struct.unpack_from('<II', data, 12)
    if kind != 0x4e4f534a:
        raise ValueError('Expected the GLB JSON chunk first')
    doc = json.loads(data[20:20 + length])
    start = 20 + length
    size, kind = struct.unpack_from('<II', data, start)
    if kind != 0x004e4942 or start + 8 + size != len(data):
        raise ValueError('Only one JSON and one BIN chunk are supported')
    if len(doc.get('buffers', [])) != 1 or doc['buffers'][0].get('uri'):
        raise ValueError('Expected one embedded GLB buffer')
    blob = data[start + 8:]
    if doc['buffers'][0]['byteLength'] > len(blob):
        raise ValueError('Truncated GLB BIN buffer')
    views = []
    for view in doc.get('bufferViews', []):
        offset, count = view.get('byteOffset', 0), view['byteLength']
        if view.get('buffer', 0) != 0 or offset < 0 or count < 0 or offset + count > len(blob):
            raise ValueError('Invalid buffer view')
        views.append(blob[offset:offset + count])
    return doc, views


def pack_glb(doc, payloads):
    chunks, offset = [], 0
    for view, data in zip(doc['bufferViews'], payloads):
        view['byteOffset'], view['byteLength'] = offset, len(data)
        chunk = data + b'\0' * (-len(data) % 4)
        chunks.append(chunk)
        offset += len(chunk)
    blob = b''.join(chunks)
    doc['buffers'][0]['byteLength'] = len(blob)
    text = json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    text += b' ' * (-len(text) % 4)
    return (struct.pack('<III', 0x46546c67, 2, 28 + len(text) + len(blob))
            + struct.pack('<II', len(text), 0x4e4f534a) + text
            + struct.pack('<II', len(blob), 0x004e4942) + blob)


def compact_bytes(original):
    doc, payloads = unpack_glb(original)
    updated = copy.deepcopy(doc)
    color_accessors = {p['attributes']['COLOR_0']
                       for m in doc.get('meshes', []) for p in m.get('primitives', [])
                       if 'COLOR_0' in p.get('attributes', {})}
    non_colour_accessors = {accessor for mesh in doc.get('meshes', [])
                            for primitive in mesh.get('primitives', [])
                            for semantic, accessor in primitive.get('attributes', {}).items()
                            if semantic != 'COLOR_0'}
    non_colour_accessors.update(primitive['indices'] for mesh in doc.get('meshes', [])
                                for primitive in mesh.get('primitives', []) if 'indices' in primitive)
    for animation in doc.get('animations', []):
        for sampler in animation.get('samplers', []):
            non_colour_accessors.update((sampler['input'], sampler['output']))
    non_colour_accessors.update(skin['inverseBindMatrices'] for skin in doc.get('skins', [])
                                if 'inverseBindMatrices' in skin)
    if color_accessors & non_colour_accessors:
        raise ValueError('A colour accessor must not also supply geometry, skin or animation data')
    uses = {}
    for index, accessor in enumerate(doc.get('accessors', [])):
        if 'bufferView' in accessor:
            uses.setdefault(accessor['bufferView'], set()).add(index)
    images = {image['bufferView'] for image in doc.get('images', []) if 'bufferView' in image}
    new_payloads = list(payloads)
    changed, maximum = [], 0.
    for index in sorted(color_accessors):
        accessor = doc['accessors'][index]
        if accessor['count'] <= 0:
            raise ValueError('Colour accessor must contain vertices')
        view_id = accessor['bufferView']
        view = doc['bufferViews'][view_id]
        if accessor.get('sparse') or accessor.get('byteOffset', 0) or view.get('byteStride'):
            raise ValueError('Sparse, offset and interleaved colours are intentionally unsupported')
        if uses[view_id] != {index} or view_id in images:
            raise ValueError('A colour buffer view must not contain non-colour data')
        if (accessor['componentType'], accessor['type'], accessor.get('normalized', False)) == (5121, 'VEC4', True):
            values = np.frombuffer(payloads[view_id], dtype=np.uint8)
            if values.size != accessor['count'] * 4 or np.any(values.reshape(-1, 4)[:, 3] != 255):
                raise ValueError('Expected opaque normalized RGBA8 colours')
            continue
        if (accessor['componentType'], accessor['type'], accessor.get('normalized', False)) != (5126, 'VEC3', False):
            raise ValueError('Expected FLOAT VEC3 or normalized RGBA8 COLOR_0')
        values = np.frombuffer(payloads[view_id], dtype='<f4')
        if values.size != accessor['count'] * 3:
            raise ValueError('Colour accessor does not occupy its complete buffer view')
        values = values.reshape(-1, 3).astype(np.float64)
        if not np.isfinite(values).all() or np.any(values < 0) or np.any(values > 1):
            raise ValueError('Colour quantization requires finite RGB values within [0,1]')
        rgba = np.full((len(values), 4), 255, dtype=np.uint8)
        rgba[:, :3] = np.rint(values * 255).astype(np.uint8)
        error = float(np.max(np.abs(values - rgba[:, :3].astype(np.float64) / 255))) if len(values) else 0.
        if error > MAX_ERROR + 1e-15:
            raise AssertionError('Linear colour quantization exceeded 1/510')
        maximum = max(maximum, error)
        target = updated['accessors'][index]
        target.update(componentType=5121, type='VEC4', normalized=True)
        for bound, function in (('min', np.min), ('max', np.max)):
            if bound in target:
                target[bound] = function(rgba, axis=0).astype(int).tolist()
        new_payloads[view_id] = rgba.tobytes()
        changed.append({'accessor': index, 'bufferView': view_id, 'vertices': len(values), 'maximumLinearColorError': error})
    if not changed:
        return original, {'status': 'already-compact' if color_accessors else 'no-vertex-colours',
                          'convertedAccessors': [], 'maximumLinearColorError': None,
                          'nonColourBufferViewsUnchanged': True}
    changed_views = {row['bufferView'] for row in changed}
    converted = pack_glb(updated, new_payloads)
    checked_doc, checked = unpack_glb(converted)
    unchanged = []
    for index, (before, after) in enumerate(zip(payloads, checked)):
        if index in changed_views:
            continue
        if before != after:
            raise AssertionError(f'Non-colour buffer view {index} changed')
        unchanged.append({'bufferView': index, 'bytes': len(before), 'sha256': sha(before)})
    # Mesh topology and accessor references are exactly the original ones.
    if checked_doc.get('meshes') != doc.get('meshes') or checked_doc.get('nodes') != doc.get('nodes'):
        raise AssertionError('Geometry topology or node transforms changed')
    return converted, {'status': 'converted', 'convertedAccessors': changed,
                       'maximumLinearColorError': maximum, 'nonColourBufferViewsUnchanged': True,
                       'unchangedNonColourPayloads': unchanged}


def compact_file(path, *, dry_run=False):
    path = Path(path)
    original = path.read_bytes()
    converted, proof = compact_bytes(original)
    if converted != original and not dry_run:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(prefix=path.name + '.colour-', dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(converted)
            temporary.replace(path)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()
    return {**proof, 'inputSha256': sha(original), 'outputSha256': sha(converted),
            'inputBytes': len(original), 'outputBytes': len(converted),
            'bytesSaved': len(original) - len(converted)}


def context_paths(city, manifest):
    city = Path(city).resolve()
    paths = set()
    for tile in manifest['contextTiles']:
        layers = tile['layers']
        for key in ('terrain', 'buildings'):
            paths.update(city / uri for uri in layers.get(key, {}).values() if uri)
        paths.update(city / layers[key] for key in ('water', 'roads') if layers.get(key))
    for region, override in manifest.get('districtLayers', {}).items():
        folder = city / region.split('/')[-1]
        paths.update(folder / uri for uri in override.get('buildings', {}).values() if uri)
    for overlay in manifest.get('landmarkOverlays', []):
        folder = city / overlay['id'].split('/')[-1]
        paths.update(folder / uri for uri in overlay['layers'].get('buildings', {}).values() if uri)
    result = sorted({path.resolve() for path in paths})
    if any(not path.is_relative_to(city / 'metro') or path.suffix != '.glb' for path in result):
        raise ValueError('Only city-owned metro context GLBs may be compacted')
    return result


def compact_city_context(city, manifest, *, dry_run=False):
    city = Path(city).resolve()
    audit_path = city / 'metro/context-color-encoding.json'
    previous = json.loads(audit_path.read_text()) if audit_path.exists() else {}
    old_records = previous.get('artifacts', {})
    records = {}
    for path in context_paths(city, manifest):
        uri = path.relative_to(city).as_posix()
        record = compact_file(path, dry_run=dry_run)
        old = old_records.get(uri)
        # Preserve the original FLOAT-to-RGBA8 proof on idempotent refreshes.
        records[uri] = old if (old and old['outputSha256'] == record['outputSha256']
                              and record['status'] == 'already-compact') else record
    result = {'schemaVersion': 'theworld.context-colour-encoding/v1',
              'method': 'FLOAT RGB to core glTF normalized RGBA8, alpha 255. All non-colour buffer views and mesh topology are asserted byte-identical; no geometry or footprint is removed.',
              'maximumAllowedLinearColorError': MAX_ERROR,
              'maximumLinearColorError': max((r.get('maximumLinearColorError') or 0) for r in records.values()),
              'inputBytes': sum(r['inputBytes'] for r in records.values()),
              'outputBytes': sum(r['outputBytes'] for r in records.values()),
              'bytesSaved': sum(r['bytesSaved'] for r in records.values()), 'artifacts': records}
    if not dry_run:
        body = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        if not audit_path.exists() or audit_path.read_text() != body:
            audit_path.write_text(body)
    return result


def verify_compaction_audit(city, declaration):
    city = Path(city).resolve()
    audit_file = (city / declaration['file']).resolve()
    if not audit_file.is_relative_to(city / 'metro') or sha(audit_file.read_bytes()) != declaration['sha256']:
        raise ValueError('Context colour audit signature mismatch')
    audit = json.loads(audit_file.read_text())
    if (audit.get('schemaVersion') != 'theworld.context-colour-encoding/v1' or
            audit.get('maximumAllowedLinearColorError') != MAX_ERROR or
            audit.get('maximumLinearColorError', float('inf')) > MAX_ERROR + 1e-15):
        raise ValueError('Invalid context colour error bound')
    for uri, record in audit['artifacts'].items():
        path = (city / uri).resolve()
        if not path.is_relative_to(city / 'metro'):
            raise ValueError('Context colour proof refers outside metro assets')
        data = path.read_bytes()
        if sha(data) != record['outputSha256'] or len(data) != record['outputBytes']:
            raise ValueError(f'{uri}: context colour output signature mismatch')
        if record.get('nonColourBufferViewsUnchanged') is not True:
            raise ValueError(f'{uri}: missing geometry-preservation assertion')
        doc, payloads = unpack_glb(data)
        for proof in record.get('unchangedNonColourPayloads', []):
            payload = payloads[proof['bufferView']]
            if len(payload) != proof['bytes'] or sha(payload) != proof['sha256']:
                raise ValueError(f'{uri}: non-colour payload changed after quantization')
        for changed in record.get('convertedAccessors', []):
            accessor = doc['accessors'][changed['accessor']]
            if (accessor['componentType'], accessor['type'], accessor.get('normalized')) != (5121, 'VEC4', True):
                raise ValueError(f'{uri}: invalid normalized colour representation')
            rgba = np.frombuffer(payloads[changed['bufferView']], dtype=np.uint8).reshape(-1, 4)
            if np.any(rgba[:, 3] != 255) or changed['maximumLinearColorError'] > MAX_ERROR + 1e-15:
                raise ValueError(f'{uri}: colour proof violates opaque RGBA8 bounds')
    return {'artifacts': len(audit['artifacts']), 'bytesSaved': audit['bytesSaved'],
            'maximumLinearColorError': audit['maximumLinearColorError']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city-dir', type=Path, default=Path('asia/china/zhejiang/hangzhou'))
    parser.add_argument('--file', type=Path, action='append', help='Explicit file(s), useful for fixture validation')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.file:
        result = {str(path): compact_file(path, dry_run=args.dry_run) for path in args.file}
    else:
        result = compact_city_context(args.city_dir, json.loads((args.city_dir / 'metro.json').read_text()), dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
