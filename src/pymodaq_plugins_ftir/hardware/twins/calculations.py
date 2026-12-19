# -*- coding: utf-8 -*-
"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Input parameter for the spectrometer project with Raspberry Pi

"""

import numpy as np
from pymodaq_data import Q_, ureg

from pymodaq_plugins_ftir.hardware.twins.calibration_factory import CalibrationFactory
from pymodaq_plugins_ftir.hardware.twins.materials import ALPHA_BBO
from pymodaq_plugins_ftir.utils import get_config

# Hardware constants with units
ALPHA = Q_(get_config('hardware', 'alpha_deg'), 'deg')
WEDGE_MAX = Q_(get_config('hardware', 'd_max_mm'), 'mm')
STAGE_MAX = Q_(get_config('extension', 'stage_max_mm') - get_config('extension', 'stage_min_mm'), 'mm')
D_MAX = min(WEDGE_MAX, STAGE_MAX)
V_MAX = Q_(get_config('hardware', 'v_max_mm_s'), 'mm/s')
FE_MAX = Q_(get_config('hardware', 'fe_max_khz'), 'kHz')

# Compute (delta_x, v, T_acq, fe, N) from the 5 user input parameters.
def calculate_parameters(lambda_min : Q_, lambda_max : Q_, delta_lambda : Q_, T_acq : Q_, n_q : int )-> tuple:

    """Compute scan parameters and acquisition parameters from user spectral inputs.

        Parameters :
        lambda_min : Quantity : Minimum wavelength (in nm).
        lambda_max : Quantity : Maximum wavelength (in nm).
        delta_lambda : Quantity : Target spectral resolution (in nm).
        T_acq : Quantity : Desired acquisition time (in s).
        n_q :  integer : Oversampling factor (Shannon criterion).

        Returns :
        delta_x : Quantity : stage travel (mm)
        v : Quantity : velocity (mm/s)
        T_acq : Quantity : effective acquisition time (s)
        fe : Quantity : sampling frequency (Hz)
        N : integer : sample count"""

    # Input validation
    if lambda_min <= 0 or lambda_max <= lambda_min:
        raise ValueError("Il faut 0 < lambda_min < lambda_max.")
    if delta_lambda <= 0 or delta_lambda >= (lambda_max - lambda_min):
        raise ValueError("delta_lambda doit être > 0 et inférieur à la fenêtre spectrale.")
    if T_acq <= 0:
        raise ValueError("T_acq doit être strictement positif.")
    if n_q < 2:
        raise ValueError("Critère de Shannon non respecté : il faut n_q >= 2.")

    lambda_0 = (lambda_min + lambda_max) / 2
    delta_n_0 = ALPHA_BBO.delta_n(lambda_0.to('nm').magnitude)
    delta_x = ((lambda_0**2 / delta_lambda) / (delta_n_0 * np.tan(ALPHA))).to('mm')

    if delta_x > D_MAX:
        raise ValueError("Course trop grande (résolution spectrale trop petite ou fenêtre spectrale trop grande).")

    v = (delta_x / T_acq).to('mm/s')
    if v > V_MAX:
        v = V_MAX
        T_acq = (delta_x / v).to('s')

    # Maximum birefringence over [lambda_min, lambda_max] (normal dispersion: max at lambda_min)
    delta_n_max = ALPHA_BBO.delta_n(lambda_min.to('nm').magnitude)
    fe = (n_q * delta_n_max * np.tan(ALPHA) * v / lambda_min).to('Hz')
    if fe > FE_MAX:
        raise ValueError("fe dépasse la limite de la carte fe_max.")
    N = int(np.ceil((T_acq * fe).to('dimensionless').magnitude))

    return delta_x, v, T_acq, fe, N

# Convert the time-domain interferogram into a wavelength spectrum using our own FFT.
def spectrum_calculation(signal : np.ndarray, fe : Q_, v : Q_, lambda_min : Q_, lambda_max : Q_, calibration_name : str = 'Sellmeier')-> tuple:

    """Compute the calibrated wavelength spectrum from the time-domain interferogram.

        Parameters :
        signal : ndarray : Acquired time-domain interferogram (in V).
        fe : Quantity : Sampling frequency (in Hz).
        v : Quantity : Stage scan velocity (in mm/s).
        lambda_min : Quantity : Minimum wavelength (in nm).
        lambda_max : Quantity : Maximum wavelength (in nm).
        calibration_name : string : Name of the birefringence calibration model.

        Returns :
        wl_nm : Quantity : wavelength axis (nm)
        spectre : ndarray : calculated FFT spectrum amplitude
        """

    # Remove DC offset and apply a Hann window
    sig = np.asarray(signal, dtype=float)
    sig = (sig - np.mean(sig)) * np.hanning(len(sig))

    # Compute the real FFT and its temporal frequency axis (Hz)
    dt = (1 / fe).to('s').magnitude
    freq_hz = np.fft.rfftfreq(len(sig), d=dt)
    spec_f = np.abs(np.fft.rfft(sig))

    # Convert temporal frequency f = delta_n(lambda) * v * tan(alpha) / lambda to wavelength (nm)
    wl_nm = np.linspace(lambda_min.to('nm').magnitude, lambda_max.to('nm').magnitude, 2000)
    delta_n = CalibrationFactory.create(calibration_name).delta_n(wl_nm)
    f_ = delta_n * (v * np.tan(ALPHA)).to('nm/s').magnitude / wl_nm
    jacobian = np.abs(np.gradient(f_, wl_nm))
    spectre = np.interp(f_, freq_hz, spec_f, left=0.0, right=0.0) * jacobian

    return wl_nm * ureg.nm, spectre
