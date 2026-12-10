"""Convenience API returning UTCI results as a plain dict."""

import numpy as np

from spatiotemporal_climate_model.thermal_comfort.thermal_comfort import ThermalComfort


def get_thermal_comfort(
    ta: float | np.ndarray,
    rh: float | np.ndarray,
    ws: float | np.ndarray,
    wbgt: float | np.ndarray | None = None,
    is_tg: bool = False,
    height: float = 3.5,
) -> dict:
    """Return UTCI and stress category for meteorological inputs.

    Parameters
    ----------
    ta :
        Air temperature [°C] (scalar or array).
    rh :
        Relative humidity [%] (scalar or array).
    ws :
        Wind speed [m/s] (scalar or array).
    wbgt :
        Wet Bulb Globe Temperature or Globe Temperature [°C]. Must not be
        ``None`` (raises).
    is_tg :
        If True, ``wbgt`` is interpreted as globe temperature. Default False.
    height :
        Measurement height of wind speed [m]. Default 3.5.

    Returns
    -------
    dict
        ``{"utci": float | list, "stress_category": str | list}``.
        Scalar UTCI is returned as ``float``; array UTCI as a Python list
        via ``.tolist()``.

    Raises
    ------
    ValueError
        If ``wbgt`` is ``None``, or if UTCI / stress category could not be
        computed.
    """
    if wbgt is None:
        raise ValueError("wbgt is None")

    tc = ThermalComfort(ta, rh, ws, wbgt, is_tg, height)
    if tc.utci is None:
        raise ValueError("tc.utci is None")

    if tc.category is None:
        raise ValueError("tc.category is None")

    return {
        "utci": float(tc.utci) if np.isscalar(tc.utci) else tc.utci.tolist(),
        "stress_category": tc.category,
    }
