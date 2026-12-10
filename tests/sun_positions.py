"""Named sun-position keys shared by geometry tests and shadow GIFs.

Azimuth/altitude are degrees. Magdeburg values are rounded to the 1° grid used
by the shadow pipeline; analytic cardinals use alt=45° so offset length = height.
"""

from __future__ import annotations

# (name, azimuth_deg, altitude_deg)
ANALYTIC_CARDINALS: list[tuple[str, int, int]] = [
    ("cardinal_east_sun", 90, 45),  # shadow due west
    ("cardinal_south_sun", 180, 45),  # shadow due north
    ("cardinal_west_sun", 270, 45),  # shadow due east
    ("cardinal_north_sun", 0, 45),  # shadow due south
]

# Magdeburg 2026 extrema / seasonals at config LAT/LON (rounded).
MAGDEBURG_SEASONAL: list[tuple[str, int, int]] = [
    ("summer_max", 180, 61),
    ("summer_az_min", 53, 8),
    ("summer_az_max", 307, 4),
    ("winter_max", 180, 14),
    ("winter_az_min", 134, 4),
    ("winter_az_max", 226, 6),
    ("equinox_noon", 173, 37),
]

ALL_SUN_POSITIONS: list[tuple[str, int, int]] = ANALYTIC_CARDINALS + MAGDEBURG_SEASONAL

# Anti-sun bearing (degrees clockwise from north) for cast-shadow direction checks.
# Shadow offset uses (-sin(az), -cos(az)) in lon/lat scaling → opposite the sun.
SHADOW_BEARING_DEG = {
    90: 270,  # sun east → shadow west
    180: 0,  # sun south → shadow north
    270: 90,  # sun west → shadow east
    0: 180,  # sun north → shadow south
}
