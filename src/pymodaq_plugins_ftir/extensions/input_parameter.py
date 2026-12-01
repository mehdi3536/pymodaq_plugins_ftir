# -*- coding: utf-8 -*-
"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Input parameter for the spectrometer project with Raspberry Pi

"""
import numpy as np

# Constantes physiques et matérielles
c = 3e8                  # Vitesse de la lumière (m/s)
delta_n = 0.118          # Biréfringence du cristal
alpha = np.deg2rad(15)   # Angle du wedge (rad)
D = 25e-3                # deplacement max du wedge (m)
v_min = 0.01e-3          # Vitesse min (m/s)
v_max = 5e-3             # Vitesse max (m/s)


def calcul_parametres(lambda_min, lambda_max, delta_lambda, T_acq, n_q):
    # 1. Résolution spectrale centrée sur lambda_0 -> Course Delta_x et borne D
    lambda_0 = (lambda_min + lambda_max) / 2
    delta_x = (lambda_0**2 / delta_lambda) * (1 / (delta_n * np.sin(alpha)))

    if delta_x > D:
        raise ValueError("Erreur : Delta_x dépasse la longueur maximale D.")

    # 2. Fréquence d'échantillonnage, vitesse (avec bornes) et nombre de points
    fe = (n_q * c) / lambda_min
    v = delta_x / T_acq

    if v > v_max:
        v = v_max
        T_acq = delta_x / v_max
    elif v < v_min:
        v = v_min
        T_acq = delta_x / v_min

    N = T_acq * fe

    return delta_x, v, T_acq, fe, N