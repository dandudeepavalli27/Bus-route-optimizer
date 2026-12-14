"""Deep links that hand a trip over to Google Maps or Apple Maps.

These links only OPEN the external app/website with the origin and destination
filled in. Routes, timings and availability shown there are computed by
Google / Apple, not by this application, and need an internet connection.
"""
from __future__ import annotations

from urllib.parse import urlencode


def _pt(lat, lon) -> str:
    return f"{lat:.6f},{lon:.6f}"


def google_maps_url(origin, destination, mode: str = "transit") -> str:
    """origin/destination: (lat, lon) tuple or free-text place name."""
    o = _pt(*origin) if isinstance(origin, tuple) else str(origin)
    d = _pt(*destination) if isinstance(destination, tuple) else str(destination)
    return "https://www.google.com/maps/dir/?" + urlencode(
        {"api": 1, "origin": o, "destination": d, "travelmode": mode})


_APPLE_FLAGS = {"transit": "r", "driving": "d", "walking": "w"}


def apple_maps_url(origin, destination, mode: str = "transit") -> str:
    o = _pt(*origin) if isinstance(origin, tuple) else str(origin)
    d = _pt(*destination) if isinstance(destination, tuple) else str(destination)
    return "https://maps.apple.com/?" + urlencode(
        {"saddr": o, "daddr": d, "dirflg": _APPLE_FLAGS.get(mode, "r")})
