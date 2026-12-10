"""Thermal comfort calculations: WBGT, globe temperature, MRT, and UTCI."""

import math

import numpy as np
from pythermalcomfort.models import utci
from pythermalcomfort.utilities import mean_radiant_tmp, wet_bulb_tmp
from thermofeel import calculate_wbgt_simple, celsius_to_kelvin, kelvin_to_celsius


class ThermalComfort:
    """Compute UTCI and related intermediates from meteorological inputs.

    On construction, resolves globe temperature (``tg``) from WBGT or Tg,
    estimates missing WBGT via thermofeel when needed, then computes MRT and
    UTCI.

    Parameters
    ----------
    ta :
        Air temperature [°C] (scalar or array).
    rh :
        Relative humidity [%] (scalar or array).
    ws :
        Wind speed at ``height`` [m/s] (scalar or array).
    wbgt :
        Wet Bulb Globe Temperature [°C], or Globe Temperature if
        ``is_tg`` is True. May contain NaNs (filled via simple WBGT
        estimate). May be ``None`` only when ``is_tg`` handling / estimation
        paths apply as implemented in ``__init__``.
    is_tg :
        If True, ``wbgt`` is already globe temperature (Tg). If False,
        Tg is derived from WBGT (or WBGT is estimated when missing/NaN).
    height :
        Measurement height of wind speed [m] (used for 10 m conversion).

    Attributes
    ----------
    ta, rh, ws, wbgt, height, is_tg :
        Stored constructor inputs (``wbgt`` may be filled/estimated).
    ws_10m :
        Wind speed converted to 10 m [m/s].
    tg :
        Globe temperature [°C].
    mrt :
        Mean radiant temperature [°C].
    utci :
        Universal Thermal Climate Index [°C], rounded to 2 decimals.
    category :
        UTCI stress category string(s).
    """

    def __init__(
        self,
        ta: float | np.ndarray,  # Air Temperature            [°C]
        rh: float | np.ndarray,  # Relative Humidity          [%]
        ws: float | np.ndarray,  # Wind Speed                 [m/s]
        wbgt: float | np.ndarray,  # Wet Bulb Globe Temperature [°C]
        is_tg: bool,  # False: calculate Tg, True: value is already Tg
        height: float,  # Height of the station      [m]
    ):
        self.ta = ta
        self.rh = rh
        self.ws = ws
        self.wbgt = wbgt

        self.height = height
        self.ws_10m = self.convert_wind_speed_to_10m()
        self.is_tg = is_tg

        self.tg: float | np.ndarray | None = None
        self.mrt: float | np.ndarray | None = None
        self.utci: float | np.ndarray | None = None
        self.category: str | list[str] | None = None

        # When self.wbgt is the Globe Temperature (Tg)
        if is_tg:
            self.tg = self.wbgt

        # Estimate the WBGT with Temperature and Humidity for when WBGT is not provided
        elif wbgt is None:
            self.wbgt = self.calculate_wbgt_simple_thermofeel()
            self.tg = self.wbgt  # Experimental

        else:
            # Check if wbgt contains nan values
            nan_mask = np.isnan(self.wbgt)

            # Estimate WBGT for nan values and include them in self.wbgt
            if nan_mask.any():
                estimated_wbgt = self.calculate_wbgt_simple_thermofeel()
                self.wbgt = np.where(nan_mask, estimated_wbgt, self.wbgt)
                self.tg = self.wbgt

            # Calculate Tg from WBGT
            else:
                self.calculate_tg_from_wbgt()

        self.calculate_mrt_from_globe_temperature()
        self.calculate_utci_pythermalcomfort()

    # -------------------- MRT Calculation --------------------
    def calculate_wbgt_simple_thermofeel(self):
        """Estimate simple WBGT from air temperature and humidity (thermofeel).

        Uses ``self.ta`` [°C] and ``self.rh`` [%]. Result is floored at
        ``self.ta`` so Tg/WBGT is never below air temperature.

        Returns
        -------
        float or numpy.ndarray
            Estimated Wet Bulb Globe Temperature [°C].
        """
        ta_K = celsius_to_kelvin(self.ta)
        wbgt_K = calculate_wbgt_simple(ta_K, self.rh)
        wbgt = kelvin_to_celsius(wbgt_K)
        wbgt = np.maximum(wbgt, self.ta)  # Tg can not be less than Ta
        return wbgt

    def calculate_tg_from_wbgt(self):
        """Derive globe temperature from WBGT via wet-bulb temperature.

        References: Stull (2011) for Tw; Minard (1961)
        ``Tg = (WBGT - 0.7 Tw - 0.1 Ta) / 0.2``.

        When ``ta < 20`` and the derived ``tg > ta``, falls back to
        ``wbgt`` as Tg.

        Returns
        -------
        float or numpy.ndarray
            Globe temperature [°C]; also stored on ``self.tg``.
        """
        tw = wet_bulb_tmp(self.ta, self.rh)
        tg = (self.wbgt - (0.7 * tw) - (0.1 * self.ta)) / 0.2

        # physical conditions: (self.ta < 20) & (tg > self.ta)
        self.tg = np.where((self.ta < 20) & (tg > self.ta), self.wbgt, tg)
        return self.tg

    def calculate_mrt_from_globe_temperature(
        self, d=0.15, emissivity=0.95, standard="Mixed Convection"
    ):
        """Compute mean radiant temperature from globe temperature.

        Uses :func:`pythermalcomfort.utilities.mean_radiant_tmp`
        (ISO 7726 / Thorsson et al. 2007). Operates on ``self.tg``,
        ``self.ta``, and ``self.ws``.

        Parameters
        ----------
        d :
            Globe diameter [m] (default 0.15).
        emissivity :
            Globe emissivity (default 0.95).
        standard :
            Convection standard string for pythermalcomfort
            (default ``"Mixed Convection"``).

        Returns
        -------
        float or numpy.ndarray
            Mean radiant temperature [°C]; also stored on ``self.mrt``.
        """
        self.mrt = mean_radiant_tmp(self.tg, self.ta, self.ws, d, emissivity, standard)
        return self.mrt

    # -------------------- UTCI Calculation --------------------
    def calculate_utci_pythermalcomfort(self):
        """Compute UTCI and stress category via pythermalcomfort.

        Uses 10 m wind speed (floored at 0.5 m/s). Requires ``self.mrt``.

        Returns
        -------
        tuple
            ``(utci, category)`` where ``utci`` is rounded to 2 decimals
            [°C] and ``category`` is the stress category string(s).

        Raises
        ------
        ValueError
            If ``self.mrt`` is ``None``.
        """
        if self.mrt is None:
            raise ValueError("mrt is None")

        utci_index = utci(
            tdb=self.ta,  # Dry bulb air temperature: Celsius
            tr=self.mrt,  # Mean radiant temperature: Celsius
            v=np.maximum(self.ws_10m, 0.5),  # Wind speed 10m:           m/s
            rh=self.rh,  # Relative humidity:        %
            round_output=False,
        )
        self.utci = np.round((utci_index.utci), 2)
        self.category = utci_index.stress_category
        return self.utci, self.category

    # -------------------- Utility Functions --------------------
    def convert_wind_speed_to_10m(self, z_0=0.1):
        """Convert wind speed from measurement height to 10 m (log profile).

        Parameters
        ----------
        z_0 :
            Surface roughness length [m] (default 0.1, roughly open terrain).

        Returns
        -------
        float or numpy.ndarray
            Wind speed at 10 m [m/s]. Returns ``self.ws`` unchanged if
            ``self.height == 10``.

        Notes
        -----
        Logarithmic profile after Stull (1988); roughness guidance from
        Davenport et al. (2000) and Stewart & Oke (2012).
        """
        if self.height != 10:
            ws_10m = self.ws * (math.log(10 / z_0) / math.log(self.height / z_0))
            return ws_10m
        else:
            return self.ws
