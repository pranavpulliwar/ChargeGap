"""Distance helpers. Straight-line (haversine) distance is the first-pass measure.
Road-network travel distance is planned for the ArcGIS stage (Network Analyst service areas)."""

import numpy as np

EARTH_RADIUS_KM = 6371.0088


def haversine_matrix(lat1, lon1, lat2, lon2):
    """Return an (len(lat1), len(lat2)) matrix of great-circle distances in km."""
    lat1 = np.radians(np.asarray(lat1, dtype=float))[:, None]
    lon1 = np.radians(np.asarray(lon1, dtype=float))[:, None]
    lat2 = np.radians(np.asarray(lat2, dtype=float))[None, :]
    lon2 = np.radians(np.asarray(lon2, dtype=float))[None, :]
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def in_bbox(lat, lon, bbox):
    """bbox = [min_lat, min_lon, max_lat, max_lon]."""
    lat = np.asarray(lat)
    lon = np.asarray(lon)
    return (lat >= bbox[0]) & (lat <= bbox[2]) & (lon >= bbox[1]) & (lon <= bbox[3])
