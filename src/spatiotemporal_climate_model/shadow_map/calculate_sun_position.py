"""Solar altitude/azimuth sampling and 1° grid construction for Magdeburg."""

import math
import pickle
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from loguru import logger
from suncalc import get_position

from spatiotemporal_climate_model.shadow_map.config import (
    ALT_MIN,
    LAT,
    LON,
    YEAR,
    get_settings,
)
from spatiotemporal_climate_model.shadow_map.logging_setup import configure_logging


def get_sun_position(dt: datetime, lon: float, lat: float) -> tuple[float, float]:
    """Return solar altitude and azimuth for a time and location.

    Uses :func:`suncalc.get_position`. Azimuth is converted from the suncalc
    convention to degrees clockwise from north in ``[0, 360)``.

    Parameters
    ----------
    dt :
        Observation time (timezone-aware preferred).
    lon :
        Longitude in degrees (WGS84).
    lat :
        Latitude in degrees (WGS84).

    Returns
    -------
    tuple of float
        ``(altitude_deg, azimuth_deg)``.
    """
    sun_pos = get_position(dt, lon, lat)
    alt = math.degrees(float(sun_pos["altitude"]))
    az = (math.degrees(float(sun_pos["azimuth"])) + 180) % 360
    return alt, az


def round_sun_position(alt: float, az: float) -> tuple[int, int]:
    """Snap a raw sun position to the 1-degree grid used for precomputed shadows.

    Parameters
    ----------
    alt :
        Solar altitude in degrees.
    az :
        Solar azimuth in degrees.

    Returns
    -------
    tuple of int
        ``(altitude_key, azimuth_key)`` where altitude is rounded to the
        nearest integer and azimuth is ``round(az) % 360``.
    """
    return round(alt), round(az) % 360


def calculate_min_max_range(sun_position_table):
    """Log min/max azimuth and altitude spans from a sun-position table.

    Parameters
    ----------
    sun_position_table :
        Mapping of datetime strings to ``(azimuth_deg, altitude_deg)`` pairs
        as produced by :func:`sample_year_positions`.

    Returns
    -------
    None
        Side effect: writes a loguru info line with ranges and spans.
    """
    all_az = [v[0] for v in sun_position_table.values()]
    all_alt = [v[1] for v in sun_position_table.values()]

    az_min, az_max = min(all_az), max(all_az)
    alt_min, alt_max = min(all_alt), max(all_alt)

    logger.info(
        "Ranges (above-horizon): azimuth {az_min:.4f}° → {az_max:.4f}° "
        "(span {az_span:.2f}°); altitude {alt_min:.4f}° → {alt_max:.4f}° "
        "(span {alt_span:.2f}°)",
        az_min=az_min,
        az_max=az_max,
        az_span=az_max - az_min,
        alt_min=alt_min,
        alt_max=alt_max,
        alt_span=alt_max - alt_min,
    )


def sample_year_positions(lat: float, lon: float, year: int, step_minutes: int = 1):
    """Sample sun positions over one calendar year above the altitude cutoff.

    Parameters
    ----------
    lat :
        Latitude in degrees.
    lon :
        Longitude in degrees.
    year :
        Calendar year to sample (UTC).
    step_minutes :
        Sampling interval in minutes (default 1).

    Returns
    -------
    dict[str, tuple[float, float]]
        Keys are ``"YYYY-MM-DD HH:MM"`` UTC strings; values are
        ``(azimuth_deg, altitude_deg)`` rounded to 4 decimal places. Only
        samples with altitude ``>= ALT_MIN`` are kept.

    Notes
    -----
    Also logs year coverage statistics and calls
    :func:`calculate_min_max_range`.
    """
    start = datetime(year, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    end = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    step = timedelta(minutes=step_minutes)

    # Table: datetime string: az, alt
    sun_position_table: dict[str, tuple[float, float]] = {}

    current = start
    while current < end:
        alt, az = get_sun_position(current, lon, lat)

        # Only saving for sun above horizon
        if alt >= ALT_MIN:
            sun_position_table[current.strftime("%Y-%m-%d %H:%M")] = (
                round(az, 4),
                round(alt, 4),
            )

        current += step

    total_minutes = 365 * 24 * 60
    above_horizon_minutes = len(sun_position_table)

    logger.info(
        "Year {year}: {total:,} minutes; above-horizon {above:,} ({pct:.1f}%)",
        year=year,
        total=total_minutes,
        above=above_horizon_minutes,
        pct=above_horizon_minutes / total_minutes * 100,
    )

    calculate_min_max_range(sun_position_table)
    return sun_position_table


def build_sun_position_grid(
    lat: float = LAT,
    lon: float = LON,
    year: int = YEAR,
    output_path=None,
) -> list[tuple[int, int]]:
    """Build and pickle the unique 1° sun-position grid cells for a year.

    Samples the year via :func:`sample_year_positions`, bins each sample to
    ``(round(az), round(alt))``, and writes the sorted list of unique keys.

    Parameters
    ----------
    lat :
        Latitude (default Magdeburg :data:`~.config.LAT`).
    lon :
        Longitude (default Magdeburg :data:`~.config.LON`).
    year :
        Calendar year (default :data:`~.config.YEAR`).
    output_path :
        Destination pickle path. Defaults to
        :attr:`Settings.sun_position_grid_path`.

    Returns
    -------
    list of tuple of int
        Unique ``(azimuth_deg, altitude_deg)`` grid keys suitable for
        :func:`~.precompute_shadows.precompute_shadows`.
    """
    # Create a dict to store 1°/1° grid sun position table
    # Key: azimuth and altitude rounded to nearest 1°
    # Value: list of all pairs (az, alt) that fall in this range
    if output_path is None:
        output_path = get_settings().sun_position_grid_path
    positions = sample_year_positions(lat, lon, year)
    grid_sun_position_table: dict[tuple[int, int], list[tuple[float, float, str]]] = (
        defaultdict(list)
    )

    for datetime_str, (az, alt) in positions.items():
        grid_key = (round(az), round(alt))
        grid_sun_position_table[grid_key].append((az, alt, datetime_str))

    n_cells = len(grid_sun_position_table)
    list_grid_pos = list(grid_sun_position_table.keys())
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "wb") as f:
        pickle.dump(list_grid_pos, f)

    logger.info("Wrote {n} sun-grid cells to {path}", n=n_cells, path=output_path)
    return list_grid_pos


if __name__ == "__main__":
    configure_logging()
    build_sun_position_grid()
