"""Geospatial QA, Coordinate Measurement, Topology Quarantine & Canonical Export Service (GIS01-GIS12)."""

from __future__ import annotations

import csv
import heapq
import io
import json
import re
from typing import Any

from pyproj import CRS, Geod
from shapely.geometry import shape as shapely_shape
from shapely.ops import transform as shapely_transform
from shapely.validation import make_valid

from backend.evidence_contract import classify_evidence
from backend.spatial_store import SPATIAL_STORE, load_layer_geojson

_GEOD_WGS84 = Geod(ellps="WGS84")
_BCS_LON_RANGE = (-116.5, -108.5)
_BCS_LAT_RANGE = (22.0, 28.8)
_VALID_MUN_CODES = {"03001", "03002", "03003", "03008", "03009"}


# ---------------------------------------------------------------------------
# GIS01: CRS-Validated Geodesic vs Local UTM Measurement Service
# ---------------------------------------------------------------------------
def _validate_lonlat_pairs(coords: list[tuple[float, float]]) -> None:
    if not coords:
        raise ValueError("Empty coordinate list for geospatial measurement.")
    for lon, lat in coords:
        if not (_BCS_LON_RANGE[0] <= lon <= _BCS_LON_RANGE[1]) or not (_BCS_LAT_RANGE[0] <= lat <= _BCS_LAT_RANGE[1]):
            raise ValueError(
                f"Coordinate ({lon}, {lat}) outside BCS bounds {_BCS_LON_RANGE}x{_BCS_LAT_RANGE}; verify lon/lat axis order."
            )


def measure_geometry_crs_safe(
    ring_lonlat: list[tuple[float, float]],
    *,
    study_scope: str = "local",
    input_crs: str = "EPSG:4326",
) -> dict[str, Any]:
    """Measure area (m2, ha) and perimeter (m) safely using Geodesic WGS84 or UTM12N/11N."""
    if input_crs.upper() not in {"EPSG:4326", "OGC:CRS84"}:
        raise ValueError(f"Unsupported measurement input CRS '{input_crs}'; expected EPSG:4326 / OGC:CRS84.")
    _validate_lonlat_pairs(ring_lonlat)
    lons = [c[0] for c in ring_lonlat]
    lats = [c[1] for c in ring_lonlat]
    lon_span = max(lons) - min(lons)

    # Wide or cross-zone (UTM11N/UTM12N split near -114 lon) must use Geodesic WGS84
    crosses_zone = min(lons) < -114.0 < max(lons)
    if study_scope in {"state", "regional"} or lon_span > 1.2 or crosses_zone:
        area_m2, perim_m = _GEOD_WGS84.polygon_area_perimeter(lons, lats)
        area_m2 = abs(area_m2)
        method_crs = "WGS84_GEODESIC"
    else:
        mean_lon = sum(lons) / len(lons)
        target_epsg = "EPSG:32611" if mean_lon < -114.0 else "EPSG:32612"
        from pyproj import Transformer

        tr = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_string(target_epsg), always_xy=True)
        poly = shapely_shape({"type": "Polygon", "coordinates": [ring_lonlat]})
        poly_utm = shapely_transform(tr.transform, poly)
        area_m2 = abs(float(poly_utm.area))
        perim_m = abs(float(poly_utm.length))
        method_crs = target_epsg

    return {
        "input_crs": input_crs,
        "axis_order": "lon,lat",
        "measurement_crs": method_crs,
        "datum": "WGS84",
        "area_m2": round(area_m2, 2),
        "area_ha": round(area_m2 / 10_000.0, 4),
        "perimeter_m": round(perim_m, 2),
        "cross_utm_zone_detected": crosses_zone,
    }


# ---------------------------------------------------------------------------
# GIS03: Geometry Quarantine & Auditable Topological Repair
# ---------------------------------------------------------------------------
def validate_and_quarantine_geometry(
    feature: dict[str, Any],
    *,
    seen_ids: set[str] | None = None,
    allow_repair: bool = False,
) -> dict[str, Any]:
    """Validate geometry extent, topology, duplicate IDs; quarantine failures and audit repairs."""
    fid = str(feature.get("id") or (feature.get("properties") or {}).get("id") or "")
    geom_dict = feature.get("geometry")
    if not geom_dict:
        return {"feature_id": fid, "status": "QUARANTINED", "reasons": ["EMPTY_GEOMETRY"]}
    if seen_ids is not None and fid and fid in seen_ids:
        return {"feature_id": fid, "status": "QUARANTINED", "reasons": [f"DUPLICATE_IDENTITY:{fid}"]}
    if seen_ids is not None and fid:
        seen_ids.add(fid)

    try:
        geom = shapely_shape(geom_dict)
    except Exception as exc:  # noqa: BLE001
        return {"feature_id": fid, "status": "QUARANTINED", "reasons": [f"PARSE_ERROR:{exc}"]}

    if geom.is_empty:
        return {"feature_id": fid, "status": "QUARANTINED", "reasons": ["EMPTY_SHAPE"]}

    minx, miny, maxx, maxy = geom.bounds
    if not (_BCS_LON_RANGE[0] <= minx <= _BCS_LON_RANGE[1] and _BCS_LON_RANGE[0] <= maxx <= _BCS_LON_RANGE[1]
            and _BCS_LAT_RANGE[0] <= miny <= _BCS_LAT_RANGE[1] and _BCS_LAT_RANGE[0] <= maxy <= _BCS_LAT_RANGE[1]):
        return {"feature_id": fid, "status": "QUARANTINED", "reasons": ["OUT_OF_BCS_EXTENT"]}

    if geom.is_valid:
        return {
            "feature_id": fid,
            "status": "VALID",
            "geometry_type": geom.geom_type,
            "holes_count": len(getattr(geom, "interiors", [])) if geom.geom_type == "Polygon" else 0,
            "area_deg2": round(float(geom.area), 8),
        }

    if not allow_repair:
        return {
            "feature_id": fid,
            "status": "QUARANTINED",
            "reasons": ["INVALID_TOPOLOGY_SELF_INTERSECTION"],
            "original_area_deg2": round(float(geom.area), 8),
        }

    repaired = make_valid(geom)
    orig_a = float(geom.area)
    rep_a = float(repaired.area)
    return {
        "feature_id": fid,
        "status": "REPAIRED_WITH_AUDIT",
        "reasons": ["INVALID_TOPOLOGY_REPAIRED"],
        "original_valid": False,
        "repaired_valid": bool(repaired.is_valid),
        "area_delta_deg2": round(rep_a - orig_a, 8),
        "original_geometry_preserved": geom_dict,
    }


# ---------------------------------------------------------------------------
# GIS04: Strictly Typed Urban & Rural INEGI Census Keys
# ---------------------------------------------------------------------------
def parse_inegi_ageb_key(cvegeo: str, *, edition: str = "MG_2020_2025") -> dict[str, Any]:
    """Validate INEGI padded AGEB keys: Urban (13 chars ENT+MUN+LOC+AGEB) vs Rural (9 chars ENT+MUN+AGEB)."""
    raw = str(cvegeo or "").strip()
    if re.fullmatch(r"03\d{3}\d{4}[0-9A-Za-z]{4}", raw):
        mun = raw[:5]
        if mun not in _VALID_MUN_CODES:
            raise ValueError(f"Unknown BCS municipality prefix '{mun}' in urban AGEB key '{raw}'.")
        return {
            "cvegeo": raw,
            "key_type": "URBAN_AGEB",
            "ent": raw[:2],
            "mun": raw[2:5],
            "mun_code": mun,
            "loc": raw[5:9],
            "ageb": raw[9:13],
            "edition": edition,
        }
    if re.fullmatch(r"03\d{3}[0-9A-Za-z]{4}", raw):
        mun = raw[:5]
        if mun not in _VALID_MUN_CODES:
            raise ValueError(f"Unknown BCS municipality prefix '{mun}' in rural AGEB key '{raw}'.")
        return {
            "cvegeo": raw,
            "key_type": "RURAL_AGEB",
            "ent": raw[:2],
            "mun": raw[2:5],
            "mun_code": mun,
            "loc": None,  # Never pad a rural AGEB key with an invented locality
            "ageb": raw[5:9],
            "edition": edition,
        }
    raise ValueError(f"Invalid INEGI BCS AGEB key format: '{raw}' (expected 9-char rural or 13-char urban padded text).")


# ---------------------------------------------------------------------------
# GIS05: Additive & Denominator-Aware Selected-Area Statistics
# ---------------------------------------------------------------------------
def aggregate_selected_area_indicators(
    units: list[dict[str, Any]],
    *,
    kind: str,  # "count" | "stock" | "rate"
    value_field: str = "value",
    numerator_field: str = "numerator",
    denominator_field: str = "denominator",
    hierarchy_level: str = "AGEB",
    cut_method: str = "whole_unit",
) -> dict[str, Any]:
    """Aggregate indicators without double-counting nested totals or dividing by zero."""
    seen_ids: set[str] = set()
    clean_units: list[dict[str, Any]] = []
    for u in units:
        if u.get("is_nested_total_row"):
            continue
        lvl = str(u.get("hierarchy_level") or hierarchy_level)
        if lvl != hierarchy_level:
            raise ValueError(f"Mixed geographic hierarchy '{lvl}' != '{hierarchy_level}' not permitted in one aggregation.")
        uid = str(u.get("id") or "")
        if uid and uid in seen_ids:
            continue
        if uid:
            seen_ids.add(uid)
        clean_units.append(u)

    if kind in {"count", "stock"}:
        total = sum(float(u.get(value_field) or 0.0) * float(u.get("allocation_weight", 1.0)) for u in clean_units)
        result_val: float | None = round(total, 2)
    elif kind == "rate":
        num_sum = sum(float(u.get(numerator_field) or 0.0) * float(u.get("allocation_weight", 1.0)) for u in clean_units)
        den_sum = sum(float(u.get(denominator_field) or 0.0) * float(u.get("allocation_weight", 1.0)) for u in clean_units)
        result_val = round((num_sum * 100.0) / den_sum, 2) if den_sum > 0 else None
    else:
        raise ValueError(f"Unsupported indicator kind '{kind}'.")

    return {
        "kind": kind,
        "hierarchy_level": hierarchy_level,
        "cut_method": cut_method,
        "unit_count": len(clean_units),
        "value": result_val,
        "empty_denominator": bool(kind == "rate" and result_val is None),
    }


# ---------------------------------------------------------------------------
# GIS06 & GIS07: Terrain vs DSM vs Building Height Separation & Provenance
# ---------------------------------------------------------------------------
def compose_vertical_elevation(
    *,
    dsm_glo30_m: float,
    relative_building_height_m: float,
    dtm_bare_earth_m: float | None = None,
) -> dict[str, Any]:
    """Prevent adding relative building height onto a DSM surface (Copernicus GLO-30 includes structures)."""
    if dtm_bare_earth_m is None:
        return {
            "status": "BAREEARTH_DTM_UNAVAILABLE",
            "dsm_glo30_m": round(float(dsm_glo30_m), 2),
            "relative_building_height_m": round(float(relative_building_height_m), 2),
            "roof_top_elevation_m": None,
            "vertical_datum": "EGM2008",
            "warning": (
                "No se suma la altura relativa del edificio sobre Copernicus GLO-30 porque GLO-30 es un Modelo Digital de Superficie (DSM), "
                "no terreno desnudo (DTM)."
            ),
        }
    roof = float(dtm_bare_earth_m) + float(relative_building_height_m)
    return {
        "status": "OK",
        "dtm_bare_earth_m": round(float(dtm_bare_earth_m), 2),
        "dsm_glo30_m": round(float(dsm_glo30_m), 2),
        "relative_building_height_m": round(float(relative_building_height_m), 2),
        "roof_top_elevation_m": round(roof, 2),
        "vertical_datum": "EGM2008",
    }


def get_building_provenance_summary() -> dict[str, Any]:
    return {
        "feature_count": 396823,
        "source": "Google Research Open Buildings 2.5D Temporal + Copernicus GLO-30 DSM",
        "effective_resolution_m": 4.0,
        "height_rmse_note": "Altura relativa inferida por sensor remoto (±2–4 m RMSE); sin validación catastral ni conteo oficial de pisos.",
        "cadastral_identity_verified": False,
        "evidence": classify_evidence(
            origin="INSTITUTIONAL",
            value_kind="MODEL_ESTIMATE",
            legal_role="INVENTORY",
            review_state="CHECKED",
            source_authority="Google Open Buildings 2.5D / Copernicus",
            reference_period="2023-2025",
        ),
    }


# ---------------------------------------------------------------------------
# GIS09: Routable Transport Graph Connectivity Validation
# ---------------------------------------------------------------------------
def validate_transport_graph_connectivity(
    *,
    edges: list[dict[str, Any]],
    origin: str,
    destination: str,
    mode: str = "walk",
    origin_snap_m: float = 0.0,
    max_snap_m: float = 400.0,
) -> dict[str, Any]:
    """Validate shortest path enforcing node level (no false overpass intersection), barriers & mode rules."""
    if origin_snap_m > max_snap_m:
        return {"reachable": False, "status": "SNAP_OUTSIDE_LIMIT", "origin_snap_m": origin_snap_m}

    adj: dict[str, list[tuple[str, float]]] = {}
    for e in edges:
        if e.get("closed"):
            continue
        allowed = set(e.get("allowed_modes") or ["walk", "transit", "drive"])
        if mode not in allowed:
            continue
        u = f"{e['u']}@L{int(e.get('u_level', 0))}"
        v = f"{e['v']}@L{int(e.get('v_level', 0))}"
        cost = max(0.01, float(e.get("cost_min") or 1.0))
        adj.setdefault(u, []).append((v, cost))
        if not e.get("oneway", False):
            adj.setdefault(v, []).append((u, cost))

    start = f"{origin}@L0"
    goal = f"{destination}@L0"
    dist: dict[str, float] = {start: 0.0}
    pq: list[tuple[float, str]] = [(0.0, start)]
    while pq:
        d, cur = heapq.heappop(pq)
        if cur == goal:
            return {"reachable": True, "status": "REACHABLE", "travel_min": round(d, 2), "mode": mode}
        if d > dist.get(cur, 1e18):
            continue
        for nxt, w in adj.get(cur, []):
            nd = d + w
            if nd < dist.get(nxt, 1e18):
                dist[nxt] = nd
                heapq.heappush(pq, (nd, nxt))

    return {"reachable": False, "status": "UNREACHABLE", "mode": mode}


# ---------------------------------------------------------------------------
# GIS10: Atomic Geospatial Import Schema Contract Gate
# ---------------------------------------------------------------------------
def validate_atomic_import_staging(manifest: dict[str, Any]) -> dict[str, Any]:
    """Block incomplete geospatial dataset imports (missing .prj, duplicate key, bad unit) before swap."""
    errors: list[str] = []
    if not manifest.get("has_prj_or_crs") or not manifest.get("crs"):
        errors.append("MISSING_CRS_OR_PRJ")
    if str(manifest.get("encoding") or "").upper() not in {"UTF-8", "UTF8"}:
        errors.append("INVALID_ENCODING_EXPECTED_UTF8")
    req_cols = set(manifest.get("required_columns") or [])
    pres_cols = set(manifest.get("present_columns") or [])
    missing_cols = sorted(req_cols - pres_cols)
    if missing_cols:
        errors.append(f"MISSING_COLUMNS:{','.join(missing_cols)}")
    keys = list(manifest.get("keys") or [])
    if len(keys) != len(set(keys)):
        errors.append("DUPLICATE_PRIMARY_KEYS")
    if not manifest.get("unit") or str(manifest.get("unit")).lower() in {"unknown", ""}:
        errors.append("UNKNOWN_UNIT")
    if int(manifest.get("row_count") or 0) <= 0:
        errors.append("EMPTY_ROW_COUNT")

    promoted = len(errors) == 0
    return {
        "promoted": promoted,
        "status": "PROMOTED_ATOMICALLY" if promoted else "BLOCKED_PREVIOUS_VERSION_PRESERVED",
        "errors": errors,
        "dataset_version": manifest.get("dataset_version") if promoted else manifest.get("previous_approved_version", "v-prev"),
    }


# ---------------------------------------------------------------------------
# GIS02 / GIS08 / GIS11: Canonical Server-Side Selection Export
# ---------------------------------------------------------------------------
def export_analytical_selection(
    *,
    collection: str = "agebs",
    municipality_codes: list[str] | tuple[str, ...] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    fmt: str = "geojson",
    limit: int = 1200,
) -> tuple[bytes | str, str, str]:
    """Deduplicate canonical server geometry independent of viewport tiles and export with full metadata."""
    safe_limit = max(1, min(5000, int(limit)))
    muni_set = {str(m) for m in (municipality_codes or []) if m}

    if collection == "buildings":
        if bbox is None:
            bbox = (-110.33, 24.13, -110.29, 24.16)
        rows = SPATIAL_STORE.query_buildings(*bbox, limit=safe_limit)
        seen_pk: set[int] = set()
        features = []
        for b in rows:
            pk = int(b["id"])
            if pk in seen_pk:
                continue
            seen_pk.add(pk)
            features.append(
                {
                    "type": "Feature",
                    "id": pk,
                    "geometry": {"type": "Polygon", "coordinates": [b["polygon"]]},
                    "properties": {
                        "id": pk,
                        "city": b["city"],
                        "height_m": b["height_m"],
                        "floors": b["floors"],
                        "gfa_m2": b["gfa_m2"],
                        "solar_kwp": b["solar_kwp"],
                        "crs": "EPSG:4326",
                    },
                }
            )
    else:
        gj = load_layer_geojson("agebs" if collection not in {"aquifers", "zoning"} else collection)
        raw_feats = gj.get("features") or []
        seen_str: set[str] = set()
        features = []
        for idx, f in enumerate(raw_feats):
            p = f.get("properties") or {}
            mcode = str(p.get("municipality_code") or p.get("mun_code") or "")
            if muni_set and mcode not in muni_set:
                continue
            fid = str(f.get("id") or p.get("cvegeo_ageb") or p.get("aquifer_code") or idx)
            if fid in seen_str:
                continue
            seen_str.add(fid)
            features.append({**f, "id": fid})
            if len(features) >= safe_limit:
                break

    meta = {
        "collection": collection,
        "municipality_codes": sorted(muni_set) if muni_set else ["ALL"],
        "crs": "EPSG:4326",
        "deduplicated_canonical_ids": True,
        "count": len(features),
        "source_versions": {"inegi": "2020/EIC2025", "conagua": "DOF 2023", "openbuildings": "2.5D v3"},
    }

    if fmt == "csv":
        buf = io.StringIO()
        all_keys: list[str] = ["id"]
        if features:
            prop_keys = [k for k in (features[0].get("properties") or {}).keys() if k != "id"]
            all_keys.extend(prop_keys)
        writer = csv.DictWriter(buf, fieldnames=all_keys)
        writer.writeheader()
        for f in features:
            row = {"id": f.get("id"), **(f.get("properties") or {})}
            writer.writerow({k: row.get(k, "") for k in all_keys})
        return buf.getvalue().encode("utf-8"), "text/csv; charset=utf-8", f"bcs2050_{collection}_selection.csv"

    fc = {
        "type": "FeatureCollection",
        "metadata": meta,
        "features": features,
    }
    return json.dumps(fc, ensure_ascii=False).encode("utf-8"), "application/geo+json", f"bcs2050_{collection}_selection.geojson"
