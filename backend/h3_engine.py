"""Uber H3 Hexagonal Hierarchical Spatial Index (Resolutions 5-9) for BCS2050 Digital Twin."""

from __future__ import annotations

import csv
import io
import logging
import math
import sqlite3
import threading
from collections import Counter, OrderedDict
from typing import Any

import h3
from shapely.geometry import Point, Polygon, shape
from shapely.ops import unary_union
from shapely.prepared import prep

from backend.spatial_store import get_active_sqlite_path, load_layer_geojson

logger = logging.getLogger("bcs2050.h3_engine")

SUPPORTED_RESOLUTIONS = (5, 6, 7, 8, 9)
BCS_BOUNDS = (-116.5, 22.0, -108.5, 28.8)
DEFAULT_RES9_BBOX = (-110.38, 22.85, -109.65, 24.20)  # Los Cabos + La Paz urban corridors

_CACHE_LOCK = threading.Lock()
_HIERARCHY_CACHE: dict[str, dict[int, dict[str, dict[str, Any]]]] = {}
_RES9_LRU: OrderedDict[tuple[float, float, float, float, str | None, int], list[dict[str, Any]]] = OrderedDict()
_LAND_MASK_CACHE: tuple[Any, Any] | None = None
_MAX_RES9_CACHE = 24


def _get_bcs_land_mask() -> tuple[Any, Any] | None:
    """Return cached (land_union, prepared_land) from official INEGI municipal land polygons."""
    global _LAND_MASK_CACHE
    with _CACHE_LOCK:
        if _LAND_MASK_CACHE is not None:
            return _LAND_MASK_CACHE
    try:
        muns = load_layer_geojson("municipalities").get("features") or []
        geoms = [shape(f["geometry"]).simplify(0.0003, preserve_topology=True) for f in muns if f.get("geometry")]
        if not geoms:
            return None
        land_union = unary_union(geoms)
        prepared = prep(land_union)
        with _CACHE_LOCK:
            _LAND_MASK_CACHE = (land_union, prepared)
            return _LAND_MASK_CACHE
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to build INEGI coastline mask: %s", exc)
        return None


def _empty_acc() -> dict[str, Any]:
    return {
        "buildings_count": 0,
        "total_footprint_m2": 0.0,
        "total_gfa_m2": 0.0,
        "sum_height_m": 0.0,
        "max_height_m": 0.0,
        "sum_elev_m": 0.0,
        "solar_kwp": 0.0,
        "surge_exposed_count": 0,
        "population_2025": 0.0,
        "infill_homes_potential": 0.0,
        "kpi_weight": 0.0,
        "w_csi": 0.0,
        "w_city15": 0.0,
        "w_frac": 0.0,
        "w_harm": 0.0,
        "w_ent": 0.0,
        "w_car": 0.0,
        "w_dens": 0.0,
        "w_irs": 0.0,
        "mun_counts": Counter(),
        "city_counts": Counter(),
        "ageb_counts": Counter(),
    }


def _merge_acc(target: dict[str, Any], src: dict[str, Any]) -> None:
    target["buildings_count"] += src["buildings_count"]
    target["total_footprint_m2"] += src["total_footprint_m2"]
    target["total_gfa_m2"] += src["total_gfa_m2"]
    target["sum_height_m"] += src["sum_height_m"]
    target["max_height_m"] = max(target["max_height_m"], src["max_height_m"])
    target["sum_elev_m"] += src["sum_elev_m"]
    target["solar_kwp"] += src["solar_kwp"]
    target["surge_exposed_count"] += src["surge_exposed_count"]
    target["population_2025"] += src["population_2025"]
    target["infill_homes_potential"] += src["infill_homes_potential"]
    target["kpi_weight"] += src["kpi_weight"]
    target["w_csi"] += src["w_csi"]
    target["w_city15"] += src["w_city15"]
    target["w_frac"] += src["w_frac"]
    target["w_harm"] += src["w_harm"]
    target["w_ent"] += src["w_ent"]
    target["w_car"] += src["w_car"]
    target["w_dens"] += src["w_dens"]
    target["w_irs"] += src["w_irs"]
    target["mun_counts"].update(src["mun_counts"])
    target["city_counts"].update(src["city_counts"])
    target["ageb_counts"].update(src["ageb_counts"])


def _load_ageb_props_map() -> dict[str, dict[str, Any]]:
    try:
        fc = load_layer_geojson("agebs")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to load AGEB GeoJSON for H3 enrichment: %s", exc)
        return {}
    out: dict[str, dict[str, Any]] = {}
    for feat in fc.get("features") or []:
        props = dict(feat.get("properties") or {})
        cid = str(props.get("cvegeo_ageb") or "").strip()
        if cid:
            out[cid] = props
    return out


def _finalize_cell(
    h3_index: str,
    res: int,
    acc: dict[str, Any],
    ageb_map: dict[str, dict[str, Any]],
    land_mask: tuple[Any, Any] | None = None,
) -> dict[str, Any] | None:
    lat, lon = h3.cell_to_latlng(h3_index)
    area_km2 = float(h3.cell_area(h3_index, unit="km^2"))
    b_cnt = int(acc["buildings_count"])
    clipped_polygon: list[list[float]] | None = None

    if land_mask is not None:
        land_union, prep_land = land_mask
        boundary = h3.cell_to_boundary(h3_index)
        cell_coords = [(float(blon), float(blat)) for blat, blon in boundary]
        cell_poly = Polygon(cell_coords)
        if not prep_land.contains(cell_poly):
            if not prep_land.intersects(cell_poly):
                if b_cnt == 0:
                    return None
            else:
                clipped = cell_poly.intersection(land_union)
                if clipped.is_empty:
                    if b_cnt == 0:
                        return None
                else:
                    land_frac = max(0.02, min(1.0, clipped.area / max(cell_poly.area, 1e-12)))
                    if land_frac < 0.05 and b_cnt == 0:
                        return None
                    # Pick largest land polygon ring and ensure centroid sits strictly on land
                    polys = (
                        [clipped]
                        if clipped.geom_type == "Polygon"
                        else [g for g in getattr(clipped, "geoms", []) if g.geom_type == "Polygon" and not g.is_empty]
                    )
                    if polys:
                        largest = max(polys, key=lambda g: g.area)
                        clipped_polygon = [[round(float(x), 6), round(float(y), 6)] for x, y in largest.exterior.coords]
                        area_km2 = max(0.001, area_km2 * land_frac)
                        if not prep_land.contains(Point(lon, lat)):
                            rep = largest.representative_point()
                            lon, lat = float(rep.x), float(rep.y)
                    elif b_cnt == 0:
                        return None

    wt = max(acc["kpi_weight"], 1.0)
    dom_mun = acc["mun_counts"].most_common(1)[0][0] if acc["mun_counts"] else "03"
    dom_city = acc["city_counts"].most_common(1)[0][0] if acc["city_counts"] else ""
    dom_ageb = acc["ageb_counts"].most_common(1)[0][0] if acc["ageb_counts"] else ""

    if not dom_city and dom_ageb and dom_ageb in ageb_map:
        dom_city = str(ageb_map[dom_ageb].get("municipality_name") or "")

    surge_pct = (
        round(100.0 * acc["surge_exposed_count"] / b_cnt, 1)
        if b_cnt > 0
        else round(float((ageb_map.get(dom_ageb) or {}).get("surge_exposed_pct") or 0.0), 1)
    )
    built_density_pct = round(
        min(100.0, 100.0 * (acc["total_footprint_m2"] / 1_000_000.0) / max(area_km2, 1e-6)),
        2,
    )

    return {
        "h3_index": h3_index,
        "resolution": res,
        "lon": round(float(lon), 6),
        "lat": round(float(lat), 6),
        "area_km2": round(area_km2, 4),
        "mun_code": dom_mun,
        "city_name": dom_city or f"BCS Region {dom_mun}",
        "dominant_ageb": dom_ageb or None,
        "buildings_count": b_cnt,
        "total_footprint_m2": round(acc["total_footprint_m2"], 1),
        "total_gfa_m2": round(acc["total_gfa_m2"], 1),
        "built_density_pct": built_density_pct,
        "avg_height_m": round(acc["sum_height_m"] / b_cnt, 2) if b_cnt > 0 else 0.0,
        "max_height_m": round(acc["max_height_m"], 2),
        "avg_elev_m": round(acc["sum_elev_m"] / b_cnt, 1) if b_cnt > 0 else 0.0,
        "solar_mw": round(acc["solar_kwp"] / 1000.0, 3),
        "surge_exposed_count": int(acc["surge_exposed_count"]),
        "surge_exposed_pct": surge_pct,
        "population_2025": int(round(acc["population_2025"])),
        "infill_homes_potential": int(round(acc["infill_homes_potential"])),
        "city_science_index": round(acc["w_csi"] / wt, 1),
        "city15_score": round(acc["w_city15"] / wt, 1),
        "fractality_score": round(acc["w_frac"] / wt, 1),
        "harmony_score": round(acc["w_harm"] / wt, 1),
        "landuse_entropy_score": round(acc["w_ent"] / wt, 1),
        "carrying_resilience_score": round(acc["w_car"] / wt, 1),
        "density_hab_ha_2025": round(acc["w_dens"] / wt, 1),
        "irs_score_2025_eic_calibrated": round(acc["w_irs"] / wt, 2),
        **({"clipped_polygon": clipped_polygon} if clipped_polygon is not None else {}),
    }


def _build_res_buckets_from_rows(
    resolution: int,
    rows: list[tuple[Any, ...]],
    ageb_map: dict[str, dict[str, Any]],
    *,
    seed_empty_agebs: bool = False,
) -> dict[str, dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    ageb_to_cells: dict[str, Counter[str]] = {}
    ageb_totals: Counter[str] = Counter()

    for (
        lat,
        lon,
        mun_code,
        city_name,
        ageb_cvegeo,
        height_m,
        footprint_m2,
        gfa_m2,
        ground_elev_m,
        solar_kwp,
        surge_risk,
    ) in rows:
        if lat is None or lon is None:
            continue
        cell_id = h3.latlng_to_cell(float(lat), float(lon), resolution)
        acc = buckets.get(cell_id)
        if acc is None:
            acc = _empty_acc()
            buckets[cell_id] = acc

        h_m = float(height_m or 0.0)
        fp = float(footprint_m2 or 0.0)
        gfa = float(gfa_m2 or 0.0)
        elev = float(ground_elev_m or 0.0)
        skw = float(solar_kwp or 0.0)
        sr = int(surge_risk or 0)

        acc["buildings_count"] += 1
        acc["total_footprint_m2"] += fp
        acc["total_gfa_m2"] += gfa
        acc["sum_height_m"] += h_m
        if h_m > acc["max_height_m"]:
            acc["max_height_m"] = h_m
        acc["sum_elev_m"] += elev
        acc["solar_kwp"] += skw
        if sr >= 2:
            acc["surge_exposed_count"] += 1
        if mun_code:
            acc["mun_counts"][str(mun_code)] += 1
        if city_name:
            acc["city_counts"][str(city_name)] += 1
        if ageb_cvegeo:
            a_id = str(ageb_cvegeo)
            acc["ageb_counts"][a_id] += 1
            ageb_totals[a_id] += 1
            cell_counter = ageb_to_cells.get(a_id)
            if cell_counter is None:
                cell_counter = Counter()
                ageb_to_cells[a_id] = cell_counter
            cell_counter[cell_id] += 1

    # Seed AGEBs without SQLite buildings only at state-wide aggregation so no AGEB vanishes
    if seed_empty_agebs:
        for a_id, ap in ageb_map.items():
            if ageb_totals.get(a_id, 0) > 0:
                continue
            alat = ap.get("centroid_lat")
            alon = ap.get("centroid_lon")
            if alat is None or alon is None:
                continue
            cell_id = h3.latlng_to_cell(float(alat), float(alon), resolution)
            acc = buckets.get(cell_id)
            if acc is None:
                acc = _empty_acc()
                buckets[cell_id] = acc
            if ap.get("municipality_code"):
                acc["mun_counts"][str(ap["municipality_code"])] += 1
            if ap.get("municipality_name"):
                acc["city_counts"][str(ap["municipality_name"])] += 1
            acc["ageb_counts"][a_id] += 1
            ageb_totals[a_id] = 1
            ageb_to_cells[a_id] = Counter({cell_id: 1})

    # Apportion AGEB census/infill and accumulate KPI weights proportionally across member H3 cells
    for a_id, cell_counter in ageb_to_cells.items():
        ap = ageb_map.get(a_id)
        if not ap:
            continue
        tot = float(max(ageb_totals[a_id], 1))
        pop = float(ap.get("pobtot_2025_eic_calibrated") or 0.0)
        inf = float(ap.get("infill_homes_potential") or 0.0)
        csi = float(ap.get("city_science_index") or 0.0)
        c15 = float(ap.get("city15_score") or 0.0)
        frac = float(ap.get("fractality_score") or 0.0)
        harm = float(ap.get("harmony_score") or 0.0)
        ent = float(ap.get("landuse_entropy_score") or 0.0)
        car = float(ap.get("carrying_resilience_score") or 0.0)
        dens = float(ap.get("density_hab_ha_2025") or 0.0)
        irs = float(ap.get("irs_score_2025_eic_calibrated") or 0.0)

        for cid, cnt in cell_counter.items():
            acc = buckets[cid]
            share = cnt / tot
            w = float(cnt)
            acc["population_2025"] += pop * share
            acc["infill_homes_potential"] += inf * share
            acc["kpi_weight"] += w
            acc["w_csi"] += csi * w
            acc["w_city15"] += c15 * w
            acc["w_frac"] += frac * w
            acc["w_harm"] += harm * w
            acc["w_ent"] += ent * w
            acc["w_car"] += car * w
            acc["w_dens"] += dens * w
            acc["w_irs"] += irs * w

    return buckets


def _ensure_hierarchy_loaded() -> dict[int, dict[str, dict[str, Any]]]:
    sqlite_path = get_active_sqlite_path()
    cache_key = str(sqlite_path.resolve()) if sqlite_path.exists() else "empty"

    with _CACHE_LOCK:
        if cache_key in _HIERARCHY_CACHE:
            return _HIERARCHY_CACHE[cache_key]

    ageb_map = _load_ageb_props_map()
    rows: list[tuple[Any, ...]] = []
    if sqlite_path.exists():
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT centroid_lat, centroid_lon, mun_code, city_name, ageb_cvegeo, "
                "height_m, footprint_m2, gfa_m2, ground_elev_m, solar_kwp, surge_risk "
                "FROM buildings"
            ).fetchall()
        finally:
            con.close()

    buckets_8 = _build_res_buckets_from_rows(8, rows, ageb_map, seed_empty_agebs=True)

    # Exact bottom-up hierarchical parent roll-up: Res 8 -> Res 7 -> Res 6 -> Res 5
    buckets_by_res: dict[int, dict[str, dict[str, Any]]] = {8: buckets_8, 7: {}, 6: {}, 5: {}}
    for res in (7, 6, 5):
        child_buckets = buckets_by_res[res + 1]
        parent_buckets: dict[str, dict[str, Any]] = {}
        for child_id, acc in child_buckets.items():
            p_id = h3.cell_to_parent(child_id, res)
            p_acc = parent_buckets.get(p_id)
            if p_acc is None:
                p_acc = _empty_acc()
                parent_buckets[p_id] = p_acc
            _merge_acc(p_acc, acc)
        buckets_by_res[res] = parent_buckets

    land_mask = _get_bcs_land_mask()
    finalized: dict[int, dict[str, dict[str, Any]]] = {}
    for res, b_dict in buckets_by_res.items():
        res_out: dict[str, dict[str, Any]] = {}
        for cid, acc in b_dict.items():
            c_obj = _finalize_cell(cid, res, acc, ageb_map, land_mask=land_mask)
            if c_obj is not None:
                res_out[cid] = c_obj
        finalized[res] = res_out

    with _CACHE_LOCK:
        _HIERARCHY_CACHE.clear()
        _HIERARCHY_CACHE[cache_key] = finalized

    logger.info(
        "Uber H3 hierarchy built: R5=%d R6=%d R7=%d R8=%d cells",
        len(finalized[5]),
        len(finalized[6]),
        len(finalized[7]),
        len(finalized[8]),
    )
    return finalized


def _query_res9_cells(
    *,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
    mun_code: str | None = None,
    limit: int = 3500,
) -> list[dict[str, Any]]:
    cache_key = (round(minx, 3), round(miny, 3), round(maxx, 3), round(maxy, 3), mun_code, limit)
    with _CACHE_LOCK:
        cached = _RES9_LRU.get(cache_key)
        if cached is not None:
            _RES9_LRU.move_to_end(cache_key)
            return cached

    sqlite_path = get_active_sqlite_path()
    if not sqlite_path.exists():
        return []

    sql = (
        "SELECT b.centroid_lat, b.centroid_lon, b.mun_code, b.city_name, b.ageb_cvegeo, "
        "b.height_m, b.footprint_m2, b.gfa_m2, b.ground_elev_m, b.solar_kwp, b.surge_risk "
        "FROM buildings b "
        "JOIN buildings_rtree r ON b.id = r.id "
        "WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ? "
    )
    params: list[Any] = [minx, maxx, miny, maxy]
    if mun_code and len(mun_code) == 5:
        sql += "AND b.mun_code = ? "
        params.append(mun_code)
    sql += "LIMIT 65000"

    con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        rows = con.execute(sql, params).fetchall()
    finally:
        con.close()

    ageb_map = _load_ageb_props_map()
    land_mask = _get_bcs_land_mask()
    buckets_9 = _build_res_buckets_from_rows(9, rows, ageb_map, seed_empty_agebs=False)
    cells = [c for cid, acc in buckets_9.items() if (c := _finalize_cell(cid, 9, acc, ageb_map, land_mask=land_mask)) is not None]
    cells.sort(key=lambda c: (c["buildings_count"], c["solar_mw"]), reverse=True)
    trimmed = cells[:limit]

    with _CACHE_LOCK:
        _RES9_LRU[cache_key] = trimmed
        while len(_RES9_LRU) > _MAX_RES9_CACHE:
            _RES9_LRU.popitem(last=False)

    return trimmed


def _clamp_bcs_bbox(
    minx: float | None,
    miny: float | None,
    maxx: float | None,
    maxy: float | None,
) -> tuple[float, float, float, float] | None:
    if not all(v is not None and math.isfinite(float(v)) for v in (minx, miny, maxx, maxy)):
        return None
    bx0, by0, bx1, by1 = BCS_BOUNDS
    x0 = max(bx0, min(float(minx), float(maxx)))
    x1 = min(bx1, max(float(minx), float(maxx)))
    y0 = max(by0, min(float(miny), float(maxy)))
    y1 = min(by1, max(float(miny), float(maxy)))
    if x0 >= x1 or y0 >= y1:
        return None
    return (x0, y0, x1, y1)


def get_h3_grid(
    *,
    resolution: int = 7,
    minx: float | None = None,
    miny: float | None = None,
    maxx: float | None = None,
    maxy: float | None = None,
    mun_code: str | None = None,
    limit: int = 5000,
) -> dict[str, Any]:
    """Return Uber H3 cells with multi-metric urban, solar, surge, and City Science aggregations."""
    res = int(resolution)
    if res not in SUPPORTED_RESOLUTIONS:
        raise ValueError(f"Unsupported H3 resolution {resolution}. Valid: {SUPPORTED_RESOLUTIONS}")

    clamped_bbox = _clamp_bcs_bbox(minx, miny, maxx, maxy)

    if res == 9:
        if clamped_bbox is None or (clamped_bbox[2] - clamped_bbox[0]) > 2.2 or (clamped_bbox[3] - clamped_bbox[1]) > 2.2:
            x0, y0, x1, y1 = DEFAULT_RES9_BBOX
        else:
            x0, y0, x1, y1 = clamped_bbox
        cells = _query_res9_cells(minx=x0, miny=y0, maxx=x1, maxy=y1, mun_code=mun_code, limit=limit)
    else:
        hierarchy = _ensure_hierarchy_loaded()
        all_cells = list(hierarchy[res].values())
        if mun_code and len(mun_code) == 5:
            all_cells = [c for c in all_cells if c["mun_code"] == mun_code]
        if clamped_bbox is not None:
            x0, y0, x1, y1 = clamped_bbox
            # Statewide views still return statewide grid cells without empty clipping
            is_statewide_view = (x1 - x0) >= 6.5 and (y1 - y0) >= 5.0
            if not is_statewide_view:
                pad = 0.25 if res == 5 else (0.10 if res == 6 else (0.04 if res == 7 else 0.015))
                all_cells = [
                    c
                    for c in all_cells
                    if (x0 - pad) <= c["lon"] <= (x1 + pad) and (y0 - pad) <= c["lat"] <= (y1 + pad)
                ]
        all_cells.sort(key=lambda c: (c["buildings_count"], c["population_2025"]), reverse=True)
        cells = all_cells[:limit]

    avg_area = round(float(h3.average_hexagon_area(res, unit="km^2")), 4)
    avg_edge = round(float(h3.average_hexagon_edge_length(res, unit="km")), 3)

    return {
        "index_engine": "uber_h3_v4",
        "resolution": res,
        "hex_avg_area_km2": avg_area,
        "hex_avg_edge_km": avg_edge,
        "count": len(cells),
        "total_buildings": sum(c["buildings_count"] for c in cells),
        "total_solar_mw": round(sum(c["solar_mw"] for c in cells), 2),
        "cells": cells,
    }


def get_h3_cell_detail(h3_index: str) -> dict[str, Any]:
    """Inspect a specific Uber H3 cell alongside parent hierarchy and k=1 ring neighbors."""
    idx = str(h3_index or "").strip()
    if not h3.is_valid_cell(idx):
        raise ValueError(f"Invalid H3 index '{h3_index}'")

    res = int(h3.get_resolution(idx))
    lat, lon = h3.cell_to_latlng(idx)
    hierarchy = _ensure_hierarchy_loaded()

    cell_data: dict[str, Any] | None = None
    if res in hierarchy and idx in hierarchy[res]:
        cell_data = hierarchy[res][idx]
    elif res == 9:
        nearby = _query_res9_cells(minx=lon - 0.015, miny=lat - 0.015, maxx=lon + 0.015, maxy=lat + 0.015, limit=500)
        for c in nearby:
            if c["h3_index"] == idx:
                cell_data = c
                break

    if cell_data is None:
        cell_data = {
            "h3_index": idx,
            "resolution": res,
            "lon": round(float(lon), 6),
            "lat": round(float(lat), 6),
            "area_km2": round(float(h3.cell_area(idx, unit="km^2")), 4),
            "buildings_count": 0,
            "total_footprint_m2": 0.0,
            "total_gfa_m2": 0.0,
            "built_density_pct": 0.0,
            "avg_height_m": 0.0,
            "max_height_m": 0.0,
            "avg_elev_m": 0.0,
            "solar_mw": 0.0,
            "surge_exposed_count": 0,
            "surge_exposed_pct": 0.0,
            "population_2025": 0,
            "infill_homes_potential": 0,
            "city_science_index": 0.0,
            "city15_score": 0.0,
        }

    disk = [n for n in h3.grid_disk(idx, 1) if n != idx]
    neighbor_cells: list[dict[str, Any]] = []
    res_lookup = hierarchy.get(res, {})
    if res == 9:
        nearby = _query_res9_cells(minx=lon - 0.02, miny=lat - 0.02, maxx=lon + 0.02, maxy=lat + 0.02, limit=600)
        res_lookup = {c["h3_index"]: c for c in nearby}

    for n_id in disk:
        if n_id in res_lookup:
            neighbor_cells.append(res_lookup[n_id])

    parents = {
        f"res{p}": h3.cell_to_parent(idx, p)
        for p in range(5, res)
        if p in SUPPORTED_RESOLUTIONS
    }
    ring1_csi_vals = [n["city_science_index"] for n in neighbor_cells if n.get("city_science_index", 0) > 0]
    ring1_avg_csi = round(sum(ring1_csi_vals) / len(ring1_csi_vals), 1) if ring1_csi_vals else None

    return {
        "h3_index": idx,
        "resolution": res,
        "cell": cell_data,
        "parents": parents,
        "k_ring_1_ids": disk,
        "neighbors_populated_count": len(neighbor_cells),
        "ring1_avg_csi": ring1_avg_csi,
        "ring1_total_buildings": sum(n["buildings_count"] for n in neighbor_cells),
        "neighbors": neighbor_cells,
    }


def inspect_point_h3(lon: float, lat: float) -> dict[str, Any]:
    """Return Uber H3 hierarchical indices (Res 5-9) and Res 8 KPIs for a point click."""
    indices = {
        f"h3_res{r}": h3.latlng_to_cell(float(lat), float(lon), r)
        for r in SUPPORTED_RESOLUTIONS
    }
    h8 = indices["h3_res8"]
    detail = get_h3_cell_detail(h8)
    return {
        **indices,
        "cell_res8": detail["cell"],
        "ring1_avg_csi": detail["ring1_avg_csi"],
        "ring1_buildings_count": detail["ring1_total_buildings"],
        "ring1_neighbors_count": detail["neighbors_populated_count"],
    }


def export_h3_grid(
    *,
    resolution: int = 7,
    fmt: str = "geojson",
    minx: float | None = None,
    miny: float | None = None,
    maxx: float | None = None,
    maxy: float | None = None,
    mun_code: str | None = None,
    limit: int = 3000,
) -> tuple[bytes, str, str]:
    """Export Uber H3 hexagonal cells with metrics as GeoJSON polygons or CSV."""
    grid = get_h3_grid(
        resolution=resolution,
        minx=minx,
        miny=miny,
        maxx=maxx,
        maxy=maxy,
        mun_code=mun_code,
        limit=limit,
    )
    cells = grid["cells"]
    fmt_clean = str(fmt or "geojson").strip().lower()
    if fmt_clean == "csv":
        buf = io.StringIO()
        fieldnames = [
            "h3_index",
            "resolution",
            "lon",
            "lat",
            "area_km2",
            "mun_code",
            "city_name",
            "buildings_count",
            "total_gfa_m2",
            "built_density_pct",
            "avg_height_m",
            "solar_mw",
            "surge_exposed_pct",
            "population_2025",
            "infill_homes_potential",
            "city_science_index",
            "city15_score",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for c in cells:
            writer.writerow(c)
        return (
            buf.getvalue().encode("utf-8"),
            "text/csv; charset=utf-8",
            f"bcs2050_h3_res{grid['resolution']}.csv",
        )

    import json

    features: list[dict[str, Any]] = []
    for c in cells:
        boundary_latlon = h3.cell_to_boundary(c["h3_index"])
        ring = [[round(float(lng), 6), round(float(lat), 6)] for lat, lng in boundary_latlon]
        if ring and ring[0] != ring[-1]:
            ring.append(ring[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": c,
            }
        )
    fc = {
        "type": "FeatureCollection",
        "name": f"bcs2050_uber_h3_res{grid['resolution']}",
        "metadata": {
            "index_engine": "uber_h3_v4",
            "resolution": grid["resolution"],
            "count": len(features),
            "total_buildings": grid["total_buildings"],
        },
        "features": features,
    }
    return (
        json.dumps(fc, ensure_ascii=False).encode("utf-8"),
        "application/geo+json; charset=utf-8",
        f"bcs2050_h3_res{grid['resolution']}.geojson",
    )


def warmup_h3_hierarchy_async() -> None:
    """Pre-warm the H3 Res 5-8 hierarchy in a background thread after startup."""

    def _run() -> None:
        try:
            _ensure_hierarchy_loaded()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Background H3 warmup skipped cleanly: %s", exc)

    t = threading.Thread(target=_run, name="h3-warmup", daemon=True)
    t.start()
