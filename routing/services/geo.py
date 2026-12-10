"""Small geometry helpers. Everything is in miles."""

import numpy as np

EARTH_RADIUS_MILES = 3958.8
METERS_PER_MILE = 1609.344


def unit_vectors(lats, lons):
    """Turn lat/lon arrays into 3D points on a unit sphere.

    The dot product of two such points is the cosine of the angle between them,
    so "how far apart are these N points and those M points" becomes one matrix
    multiplication.
    """
    lat, lon = np.radians(lats), np.radians(lons)
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def miles_from_dot(dot):
    return EARTH_RADIUS_MILES * np.arccos(np.clip(dot, -1.0, 1.0))


def cumulative_miles(vectors):
    """Distance from the first point to each point, following the line."""
    # Chord length is used because arccos loses precision for points this close together.
    chords = np.linalg.norm(np.diff(vectors, axis=0), axis=1)
    steps = 2 * EARTH_RADIUS_MILES * np.arcsin(np.clip(chords / 2, 0, 1))
    return np.concatenate(([0.0], np.cumsum(steps)))
