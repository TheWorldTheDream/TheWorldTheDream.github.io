"""Continuous Chongqing river levels and separate OSM lakes (EGM2008 metres).

Use the profiles emitted by prepare_chongqing_raster.py --profiles. Build ONE
surface for the whole scene BEFORE clipping the OSM water polygons into tiles:

    surface = RiverSurface(profile_path, features=water, dem=dem, cover=lc, ground=ground)
    level = surface.level                  # scalar or broadcast arrays (lon, lat)
    heights = surface.levels(lon_lat_pairs)  # (..., 2) WGS84 array

With only a profile path the object evaluates the two rivers, including on
nearby land. To distinguish lakes, pass global GeoJSON features and RasterGrid
inputs. These heights describe an edited DSM, not a water gauge or a forecast.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from build_region import LocalENU


class RiverSurface:
    def __init__(self, profiles, *, features=None, dem=None, cover=None, ground=None):
        if isinstance(profiles, (str, Path)):
            profiles = json.loads(Path(profiles).read_text(encoding="utf-8"))
        w, s, e, n = profiles["bounds"]
        frame = LocalENU((w + e) / 2, (s + n) / 2)
        self._origin = np.array([frame.lon0, frame.lat0])
        self._scale = np.array([frame.m_per_lon, frame.m_per_lat])
        self._tree = None
        self.water_bodies = []
        self._lines = []
        spans = []
        for name in ("长江", "嘉陵江"):
            stations = profiles["rivers"][name]["stations"]
            ll = np.array([(p["lon"], p["lat"]) for p in stations])
            h = np.array([p["dsmP10P50P90M"][1] for p in stations])
            if (len(h) < 2 or not np.isfinite(ll).all() or not np.isfinite(h).all()
                    or np.any(np.diff([p["chainageM"] for p in stations]) <= 0)):
                raise ValueError(f"Invalid channel observations for {name}")
            xy = self._project(ll)
            self._lines.append(xy)
            xyz = np.column_stack((xy, h))
            spans.append(np.column_stack((xyz[:-1], np.diff(xyz, axis=0))))
        self._x, self._y, self._h, self._dx, self._dy, self._dh = np.vstack(spans).T
        lengths2 = self._dx**2 + self._dy**2
        if np.any(lengths2 <= 0):
            raise ValueError("Duplicate consecutive river stations")
        self._inverse = 1.0 / lengths2

        # The Jialing terminates at the Yangtze. Shared observations must
        # agree there, otherwise a smooth join would conceal a datum error.
        join = self._lines[1][-1]
        upper = spans[0]
        t = np.clip(((join-upper[:, :2]) * upper[:, 3:5]).sum(axis=1)
                    * self._inverse[:len(upper)], 0, 1)
        projected = upper[:, :3] + t[:, None]*upper[:, 3:]
        k = np.argmin(np.linalg.norm(projected[:, :2]-join, axis=1))
        self.confluence_level = float(projected[k, 2])
        if abs(self.confluence_level - h[-1]) > 0.01:
            raise ValueError("Inconsistent Jialing and Yangtze levels at the confluence")
        if features is not None:
            if dem is None:
                raise ValueError("Independent water bodies require an aligned DSM")
            self._prepare_bodies(features, dem, cover, ground)

    def _project(self, lonlat):
        return (lonlat - self._origin) * self._scale

    def _channel_levels(self, xy):
        """Project on each finite centreline segment, then interpolate both endpoints."""
        result = np.empty(len(xy), dtype=float)
        for start in range(0, len(xy), 512):
            chunk = xy[start:start+512]
            x = chunk[:, :1] - self._x
            y = chunk[:, 1:] - self._y
            t = np.clip((x*self._dx + y*self._dy) * self._inverse, 0, 1)
            distance2 = (x - t*self._dx)**2 + (y - t*self._dy)**2
            best = distance2.min(axis=1, keepdims=True)
            # At a bend, two nonadjacent projections can be equally near.
            # Blend only nearly tied segments; the window shrinks to zero
            # on the centreline, retaining every measured station height.
            width2 = np.clip(0.16 * best, 1e-8, 160.0**2)
            weights = np.maximum(0, 1 - (distance2-best)/width2)**2
            result[start:start+len(chunk)] = (
                (weights * (self._h + t*self._dh)).sum(axis=1) / weights.sum(axis=1)
            )
        return result

    def _prepare_bodies(self, features, dem, cover, ground):
        """Resolve connected OSM water at city scale, including ponds smaller than a DSM cell."""
        import shapely as sh
        from shapely.geometry import shape

        for grid in (cover, ground):
            if grid is not None and (grid.arr.shape != dem.arr.shape or
                                     not np.allclose(grid.sample_bounds, dem.sample_bounds, rtol=0, atol=1e-10)):
                raise ValueError("DSM, land cover and ground must share a grid")
        self._ground = ground if ground is not None else dem
        extent = sh.box(*dem.bounds)
        lines = sh.MultiLineString(self._lines)
        main, extra, streams = [], [], []
        for feature in features:
            body = shape(feature["geometry"])
            if not body.intersects(extent):
                continue
            body = sh.transform(body.intersection(extent), self._project)
            if body.area <= 0:
                continue
            tags = feature.get("properties", {})
            kind = tags.get("water", tags.get("waterway", ""))
            if kind in ("river", "riverbank", "") and body.intersects(lines):
                main.append(body)
            else:
                extra.append(body)
                if kind in ("river", "riverbank", "stream", "canal"):
                    streams.append(body)
        if not extra:
            return
        self._main = sh.union_all(main)
        tributaries = sh.union_all(streams)
        bodies = sh.get_parts(sh.union_all(extra))
        self._bodies = [body for body in bodies if body.area > 0]
        self._tree = sh.STRtree(self._bodies)
        self._lake_levels = np.full(len(self._bodies), np.nan)
        for i, body in enumerate(self._bodies):
            p = sh.get_coordinates(body.representative_point())[0] / self._scale + self._origin
            info = {"lon": round(p[0], 7), "lat": round(p[1], 7), "areaM2": round(body.area, 2)}
            if body.intersects(tributaries):
                info["method"] = "tributary-ground"
            else:
                h, method, count = self._lake(body, p, dem, cover)
                self._lake_levels[i] = h
                info.update({"method": method, "sampleCount": count, "levelM": round(h, 4)})
            self.water_bodies.append(info)

    def _lake(self, body, point, dem, cover):
        """One flat stage per connected lake. Flag fallbacks when water cannot be resolved."""
        import shapely as sh

        bounds = np.array(body.bounds).reshape(2, 2) / self._scale + self._origin
        w, s, e, n = dem.sample_bounds
        dx, dy = (e-w)/dem.w, (n-s)/dem.h
        ix = np.arange(max(0, int((bounds[0, 0]-w)/dx)), min(dem.w, int((bounds[1, 0]-w)/dx)+1))
        iy = np.arange(max(0, int((n-bounds[1, 1])/dy)), min(dem.h, int((n-bounds[0, 1])/dy)+1))
        x = (w + (ix+0.5)*dx - self._origin[0]) * self._scale[0]
        y = (n - (iy+0.5)*dy - self._origin[1]) * self._scale[1]
        inside = sh.contains_xy(body, x[None, :], y[:, None])
        index = np.ix_(iy, ix)
        wet = inside if cover is None else inside & (cover.arr[index] == 80)
        if wet.any():
            method = "water-dsm-median" if cover is not None else "interior-dsm-median"
            return float(np.median(dem.arr[index][wet])), method, int(wet.sum())
        if inside.any():
            # Unresolved shoreline pixels may contain tree crowns or roofs.
            return float(np.percentile(self._ground.arr[index][inside], 25)), "ground-quartile", int(inside.sum())
        return self._ground.sample(*point), "subpixel-ground", 1

    def _apply_bodies(self, xy, ll, result):
        import shapely as sh

        points = sh.points(xy)
        # Float32 reprojection and the compiler's 0.65 m boundary
        # simplification can move a vertex just outside its OSM polygon.
        q, b = self._tree.query(points, predicate="dwithin", distance=1.0)
        if not q.size:
            return
        distance = sh.distance(points[q], np.take(self._bodies, b))
        order = np.lexsort((b, distance, q))
        winners = order[np.r_[True, np.diff(q[order]) != 0]]
        q, b = q[winners], b[winners]
        stage = self._lake_levels[b]
        lake = np.isfinite(stage)
        result[q[lake]] = stage[lake]
        idx = q[~lake]
        if idx.size:
            # Minor streams have no along-channel observations. Follow the
            # estimated ground, easing into the main stem near each mouth.
            local = np.array([self._ground.sample(*p) for p in ll[idx]])
            if not self._main.is_empty:
                distance = sh.distance(points[idx], self._main)
                t = np.clip((distance - 1.0) / 150, 0, 1)
                local = result[idx] + (local-result[idx]) * t*t*(3-2*t)
            result[idx] = local

    def levels(self, lonlat):
        """Return EGM2008 heights for an (..., 2) array of lon, lat pairs."""
        coords = np.asarray(lonlat, dtype=float)
        if coords.ndim < 1 or coords.shape[-1] != 2 or not np.isfinite(coords).all():
            raise ValueError("Expected finite (..., 2) lon, lat coordinates")
        ll = coords.reshape(-1, 2)
        xy = self._project(ll)
        heights = self._channel_levels(xy)
        if self._tree is not None:
            self._apply_bodies(xy, ll, heights)
        return heights.reshape(coords.shape[:-1])

    def level(self, lon, lat):
        """Scalar or broadcastable longitude and latitude arrays in degrees."""
        values = self.levels(np.stack(np.broadcast_arrays(lon, lat), axis=-1))
        return float(values) if values.ndim == 0 else values

    __call__ = level
