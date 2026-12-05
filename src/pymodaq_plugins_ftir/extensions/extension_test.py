# -*- coding: utf-8 -*-

"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Dashboard Extension for the TWINS FTIR spectrometer.
"""
import math
import sys
from typing import TYPE_CHECKING, Optional
import numpy as np
from qtpy import QtWidgets
from pymodaq_gui import utils as gutils
from pymodaq_gui.qt_utils import mkQApp
from pymodaq_gui.plotting.data_viewers.viewer1D import Viewer1D
from pymodaq_gui.utils.status_palette import Status
from pymodaq_data.data import DataCalculated, Axis
from pymodaq.utils.custom_ext import CustomExt
from pymodaq.utils.data import DataActuator
from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq_plugins_ftir.hardware.twins.calculations import (
    V_MAX,
    calcul_parametres,
    calcul_spectre,
    Q_,
)

if TYPE_CHECKING:
    from pymodaq.dashboard import DashBoard

logger = set_logger(get_module_name(__file__))

EXTENSION_NAME = 'FTIR Spectrometer'
CLASS_NAME = 'FTIRExtension'


class FTIRExtension(CustomExt):
    params = [
        {'title': 'Entrées utilisateur', 'name': 'entrees', 'type': 'group', 'children': [
            {'title': 'Lambda min (nm)', 'name': 'l_min', 'type': 'float', 'value': 400.0},
            {'title': 'Lambda max (nm)', 'name': 'l_max', 'type': 'float', 'value': 800.0},
            {'title': 'Résolution dLambda (nm)', 'name': 'dl', 'type': 'float', 'value': 5.0},
            {'title': 'Temps acquisition (s)', 'name': 't_acq', 'type': 'float', 'value': 3.0},
            {'title': 'Suréchantillonnage n_q', 'name': 'nq', 'type': 'int', 'value': 10},
            {'title': 'Calibration FFT', 'name': 'calibration', 'type': 'list',
             'limits': ['Sellmeier', 'Single point'], 'value': 'Sellmeier'},
        ]},
        {'title': 'Paramètres calculés', 'name': 'calculs', 'type': 'group', 'children': [
            {'title': 'État', 'name': 'etat', 'type': 'multistate_led',
             'limits': 'status', 'value': Status.IDLE, 'readonly': True},
            {'title': 'Statut', 'name': 'statut', 'type': 'str',
             'value': 'Prêt', 'readonly': True},
            {'title': 'Course Delta_x (mm)', 'name': 'delta_x', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Vitesse v (mm/s)', 'name': 'vitesse', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Fréquence fe (Hz)', 'name': 'fe', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Nombre de points N', 'name': 'n_pts', 'type': 'int', 'value': 0, 'readonly': True},
        ]},
    ]

    def __init__(self, dockarea: gutils.DockArea, dashboard: 'DashBoard'):
        super().__init__(dockarea, dashboard, add_toolbar_break=False)
        self._scan_state = 'idle'  # 'idle', 'moving_to_start' ou 'scanning'
        self._connected_stage = None
        self._updating_params = False
        self._params_valid = False
        self._start_mm = 0.0
        self._stop_mm = 0.0
        self.setup_ui()
        self._sync_modules()
        self.compute_parameters()

    def setup_docks_and_widgets(self):
        '''
        subclass method from CustomExt
        '''
        logger.debug('setting docks')
        self.dock_settings = gutils.Dock('Paramètres FTIR', size=(350, 350))
        self.dockarea.addDock(self.dock_settings, 'left')
        self.dock_settings.addWidget(self.settings_tree, 10)

        self.dock_interf = gutils.Dock('Interférogramme I(t)', size=(600, 300))
        self.dockarea.addDock(self.dock_interf, 'right')
        widget_interf = QtWidgets.QWidget()
        self.viewer_interf = Viewer1D(widget_interf)
        self.dock_interf.addWidget(widget_interf)

        self.dock_spec = gutils.Dock('Spectre I(lambda)', size=(600, 300))
        self.dockarea.addDock(self.dock_spec, 'bottom', self.dock_interf)
        widget_spec = QtWidgets.QWidget()
        self.viewer_spec = Viewer1D(widget_spec)
        self.dock_spec.addWidget(widget_spec)
        logger.debug('docks are set')

    def setup_menus_and_toolbars(self, menubar: QtWidgets.QMenuBar = None):
        '''
        subclass method from CustomExt
        '''
        logger.debug('settings menu')
        file_menu = self.add_menu('file', 'File')
        file_menu.addSeparator()
        self.create_dashboard_toolbar(add_break=False)
        logger.debug('menu set')

    def setup_actions(self):
        '''
        subclass method from ActionManager
        '''
        logger.debug('setting actions')
        self.add_action('quit', 'Quit', 'close2', "Quitter l'extension",
                        toolbar=self.toolbar, menu='file')
        self.add_action('grab', 'Grab', 'play', "Lancer l'acquisition FTIR",
                        checkable=True, toolbar=self.toolbar)
        logger.debug('actions set')

    def connect_things(self):
        '''
        subclass method from CustomExt
        '''
        logger.debug('connecting things')
        self.connect_action('quit', self.quit_fun)
        self.connect_action('grab', self.grab)
        if self.modules_manager is not None:
            self.modules_manager.det_done_signal.connect(self.on_grab_done)
        logger.debug('connecting done')

    def _sync_modules(self):
        '''
        Synchronise la liste des modules du DashBoard et sélectionne par défaut
        l'actionneur et le détecteur 1D si aucun n'est encore sélectionné.
        '''
        if self.modules_manager is None:
            return
        if self.dashboard is not None and getattr(self.dashboard, 'modules_manager', None) is not None:
            dash_mm = self.dashboard.modules_manager
            if not self.modules_manager.actuators_all and dash_mm.actuators_all:
                self.modules_manager.actuators_all = dash_mm.actuators_all
            if not self.modules_manager.detectors_all and dash_mm.detectors_all:
                self.modules_manager.detectors_all = dash_mm.detectors_all

        if not self.modules_manager.actuators and self.modules_manager.actuators_name:
            self.modules_manager.selected_actuators_name = [self.modules_manager.actuators_name[0]]

        if not self.modules_manager.detectors and self.modules_manager.detectors_all:
            det_1d = [
                det.title for det in self.modules_manager.detectors_all
                if str(getattr(det, 'viewer_type', '')).endswith('Data1D')
            ]
            chosen = det_1d[0] if det_1d else self.modules_manager.detectors_name[0]
            self.modules_manager.selected_detectors_name = [chosen]

    def do_things_after_experiment_set(self, experiment_name: str, show_dashboard: Optional[bool] = None) -> None:
        super().do_things_after_experiment_set(experiment_name, show_dashboard)
        self._sync_modules()

    def do_things_after_modules_added(self) -> None:
        super().do_things_after_modules_added()
        self._sync_modules()

    def _set_status(self, message: str, state: Status = Status.IDLE, wait_time: int = 8000):
        '''
        Met à jour l'indicateur visuel, le champ Statut et la barre d'état.
        '''
        prev = self._updating_params
        self._updating_params = True
        try:
            self.settings.child('calculs', 'etat').setValue(state)
            self.settings.child('calculs', 'statut').setValue(message)
        finally:
            self._updating_params = prev
        self.update_status(message, wait_time=wait_time)

    def value_changed(self, param):
        '''
        subclass method from CustomExt
        '''
        if self._updating_params:
            return
        logger.debug(f'calling value_changed with param {param.name()}')
        if param.name() in ['l_min', 'l_max', 'dl', 't_acq', 'nq']:
            self.compute_parameters()

    def compute_parameters(self) -> bool:
        '''
        Calcule les grandeurs physiques avec Pint (Q_) et met à jour l'interface.
        '''
        lambda_min = Q_(float(self.settings.child('entrees', 'l_min').value()), 'nm')
        lambda_max = Q_(float(self.settings.child('entrees', 'l_max').value()), 'nm')
        delta_lambda = Q_(float(self.settings.child('entrees', 'dl').value()), 'nm')
        t_acq = Q_(float(self.settings.child('entrees', 't_acq').value()), 's')
        n_q = int(self.settings.child('entrees', 'nq').value())

        try:
            delta_x, v, t_acq_calc, fe, n_pts = calcul_parametres(
                lambda_min, lambda_max, delta_lambda, t_acq, n_q
            )
        except (ValueError, TypeError) as err:
            self._params_valid = False
            logger.warning(str(err))
            self._updating_params = True
            try:
                self.settings.child('calculs', 'delta_x').setValue(0.0)
                self.settings.child('calculs', 'vitesse').setValue(0.0)
                self.settings.child('calculs', 'fe').setValue(0.0)
                self.settings.child('calculs', 'n_pts').setValue(0)
            finally:
                self._updating_params = False
            self._set_status(f'Erreur : {err}', state=Status.ERROR, wait_time=10000)
            return False

        self.lambda_min = lambda_min
        self.lambda_max = lambda_max
        self.delta_x = delta_x
        self.v = v
        self.T_acq = t_acq_calc
        self.fe = fe
        self.N = int(n_pts)
        self._params_valid = True

        self._updating_params = True
        try:
            t_acq_s = self.T_acq.to('s').magnitude
            clamped = abs(t_acq_s - t_acq.to('s').magnitude) > 1e-6
            if clamped:
                # Arrondi par excès à 1e-4 s pour éviter 0.0 s et garantir v <= V_MAX
                t_acq_ui = math.ceil(t_acq_s * 1e4) / 1e4
                self.settings.child('entrees', 't_acq').setValue(t_acq_ui)

            self.settings.child('calculs', 'delta_x').setValue(round(self.delta_x.to('mm').magnitude, 4))
            self.settings.child('calculs', 'vitesse').setValue(round(self.v.to('mm/s').magnitude, 4))
            self.settings.child('calculs', 'fe').setValue(round(self.fe.to('Hz').magnitude, 2))
            self.settings.child('calculs', 'n_pts').setValue(self.N)
        finally:
            self._updating_params = False

        if clamped:
            msg = f"Vitesse bridée à {V_MAX:~} : T_acq ajusté à {t_acq_s:.4f} s."
            logger.warning(msg)
            self._set_status(msg, state=Status.WARNING, wait_time=10000)
        else:
            self._set_status('Paramètres valides', state=Status.IDLE, wait_time=4000)
        return True

    def _set_module_param(self, module, candidate_names: list[str], value):
        '''
        Parcourt l'arbre des paramètres d'un module du DashBoard et met à jour
        le paramètre correspondant à candidate_names.
        '''
        def walk(param):
            if param.name() in candidate_names:
                try:
                    param.setValue(value)
                    return True
                except Exception:
                    pass
            for child in param.children():
                if walk(child):
                    return True
            return False

        return walk(module.settings)

    def grab(self, state: bool):
        '''
        Étape 1 du scan : configure la platine (en mm/s) et la carte d'acquisition (Hz, N),
        puis envoie la platine au point de départ -delta_x / 2 (en mm).
        '''
        self._sync_modules()
        actuators = self.modules_manager.actuators
        detectors = self.modules_manager.detectors

        if not state:
            self._scan_state = 'idle'
            if actuators:
                actuators[0].stop_motion()
            if detectors:
                detectors[0].stop_grab()
            logger.info('Acquisition FTIR interrompue.')
            self._set_status('Acquisition FTIR interrompue.', state=Status.IDLE)
            return

        if not self.compute_parameters():
            self.set_action_checked('grab', False)
            return

        if not actuators or not detectors:
            msg = "Ajoute d'abord FTIRStageSim (Actuator) et FTIRCardSim (1D Viewer) dans le DashBoard."
            logger.warning(msg)
            self._set_status(msg, state=Status.WARNING)
            self.set_action_checked('grab', False)
            return

        stage = actuators[0]
        card = detectors[0]

        if self._connected_stage is not stage:
            if self._connected_stage is not None:
                try:
                    self._connected_stage.move_done_signal.disconnect(self.on_stage_move_done)
                except (TypeError, RuntimeError):
                    pass
            stage.move_done_signal.connect(self.on_stage_move_done)
            self._connected_stage = stage

        # Conversions dans les unités des plugins PyMoDAQ (mm, mm/s, Hz)
        delta_x_mm = float(self.delta_x.to('mm').magnitude)
        v_mm_s = float(self.v.to('mm/s').magnitude)
        fe_hz = float(self.fe.to('Hz').magnitude)
        n_samples = int(self.N)

        # Configuration de la vitesse de la platine et des paramètres de la carte
        self._set_module_param(stage, ['velocity', 'speed'], v_mm_s)
        self._set_module_param(card, ['rate', 'rate_hz', 'sampling_rate', 'frequency', 'fe'], fe_hz)
        self._set_module_param(card, ['n_samples', 'samples', 'n_pts'], n_samples)
        self._set_module_param(card, ['diff'], True)

        timeout_ms = max(10000, int((self.T_acq.to('s').magnitude + 5.0) * 1000))
        if self.modules_manager.detector_timeout < timeout_ms:
            self.modules_manager.detector_timeout = timeout_ms

        # Positionnement initial en -delta_x / 2 (balayage symétrique autour de x0 = 0 mm)
        self._start_mm = -delta_x_mm / 2.0
        self._stop_mm = +delta_x_mm / 2.0
        self._scan_state = 'moving_to_start'

        logger.info(f'Positionnement au départ : {self._start_mm:.4f} mm à {v_mm_s:.4f} mm/s')
        self._set_status(f'Positionnement au départ ({self._start_mm:.3f} mm)...', state=Status.RUNNING)
        try:
            stage.move_abs(DataActuator(data=self._start_mm, units='mm'))
        except Exception as err:
            self._scan_state = 'idle'
            self.set_action_checked('grab', False)
            logger.exception(f'Erreur lors du positionnement initial : {err}')
            self._set_status(f'Erreur platine : {err}', state=Status.ERROR)

    def on_stage_move_done(self, position):
        '''
        Étape 2 du scan : déclenchée dès que la platine atteint -delta_x / 2.
        Lance simultanément le mouvement continu vers +delta_x / 2 et l'acquisition carte.
        '''
        if self._scan_state != 'moving_to_start':
            return

        self._scan_state = 'scanning'
        stage = self.modules_manager.actuators[0]
        pos_val = (float(np.squeeze(position.value('mm')))
                   if hasattr(position, 'value') else float(np.squeeze(position)))

        logger.info(f'Départ atteint ({pos_val:.4f} mm). Lancement du scan vers {self._stop_mm:.4f} mm...')
        self._set_status(f'Scan en cours ({self._start_mm:.3f} -> {self._stop_mm:.3f} mm)...', state=Status.RUNNING)
        try:
            stage.move_abs(DataActuator(data=self._stop_mm, units='mm'))
            self.modules_manager.grab_data()
        except Exception as err:
            self._scan_state = 'idle'
            stage.stop_motion()
            self.set_action_checked('grab', False)
            logger.exception(f"Erreur pendant l'acquisition FTIR : {err}")
            self._set_status(f'Erreur acquisition : {err}', state=Status.ERROR)
            return

        if self._scan_state == 'scanning':
            self._scan_state = 'idle'
            stage.stop_motion()
            self.set_action_checked('grab', False)
            msg = "L'acquisition FTIR ne s'est pas terminée correctement (timeout ou annulation)."
            logger.warning(msg)
            self._set_status(msg, state=Status.ERROR)

    def _extract_diff_signal(self, dte):
        if dte is None:
            return None
        dwa_diff = dte.get_data_from_name('Amplified difference')
        if dwa_diff is not None and len(dwa_diff.data) > 0:
            return np.squeeze(np.asarray(dwa_diff.data[0], dtype=float))

        dwa_1d = dte.get_data_from_dim('Data1D')
        if not dwa_1d:
            return None

        for dwa in dwa_1d:
            labels = [lbl.lower() for lbl in getattr(dwa, 'labels', [])]
            for idx, lbl in enumerate(labels):
                if 'diff' in lbl and idx < len(dwa.data):
                    return np.squeeze(np.asarray(dwa.data[idx], dtype=float))

        dwa = dwa_1d[0]
        if len(dwa.data) >= 3:
            return np.squeeze(np.asarray(dwa.data[2], dtype=float))
        return np.squeeze(np.asarray(dwa.data[0], dtype=float))

    def on_grab_done(self, dte):
        '''
        Étape 3 du scan : appelée lorsque la carte a fini d'acquérir les N échantillons.
        Extrait la voie diff, affiche I(t) puis calcule et affiche le spectre I(lambda).
        '''
        if self._scan_state != 'scanning':
            return
        self._scan_state = 'idle'

        try:
            if not self._params_valid:
                msg = 'Paramètres FTIR invalides : calcul du spectre annulé.'
                logger.warning(msg)
                self._set_status(msg, state=Status.ERROR)
                return

            signal = self._extract_diff_signal(dte)
            if signal is None or signal.ndim != 1 or len(signal) < 2:
                msg = 'Aucune donnée 1D exploitable reçue depuis FTIRCardSim.'
                logger.warning(msg)
                self._set_status(msg, state=Status.ERROR)
                return

            # 1. Tracé de l'interférogramme I(t)
            t_s = (np.arange(len(signal)) / self.fe).to('s').magnitude
            data_interf = DataCalculated(
                'Interférogramme',
                data=[signal],
                labels=['Différence amplifiée'],
                units='V',
                axes=[Axis(label='Temps', units='s', data=t_s, index=0)],
            )
            self.viewer_interf.show_data(data_interf)

            # 2. Calcul de la FFT via calculations.py et tracé du spectre I(lambda)
            cal_name = self.settings.child('entrees', 'calibration').value()
            wl_qty, spectre = calcul_spectre(
                signal, self.fe, self.v, self.lambda_min, self.lambda_max, cal_name
            )
            wl_nm = wl_qty.to('nm').magnitude
            data_spec = DataCalculated(
                'Spectre',
                data=[np.asarray(spectre, dtype=float)],
                labels=['Spectre'],
                axes=[Axis(label="Longueur d'onde", units='nm', data=wl_nm, index=0)],
            )
            self.viewer_spec.show_data(data_spec)
            logger.info('Scan FTIR et calcul du spectre terminés.')
            self._set_status('Scan FTIR et calcul du spectre terminés.', state=Status.IDLE)
        except Exception as err:
            logger.exception(f'Erreur lors du traitement du spectre FTIR : {err}')
            self._set_status(f'Erreur calcul spectre : {err}', state=Status.ERROR)
        finally:
            self.set_action_checked('grab', False)

    def _quit_fun(self) -> bool:
        if self._scan_state != 'idle':
            msg = "Arrêtez l'acquisition FTIR avant de quitter l'extension."
            logger.warning(msg)
            self._set_status(msg, state=Status.WARNING)
            return False
        return True


def main():
    from pymodaq.dashboard import load_dashboard_with_arguments
    from pymodaq.utils.gui_utils.loader_utils import create_extension

    app = mkQApp('FTIR')
    win, dashboard, _ = load_dashboard_with_arguments(show_dashboard=False, load_extension=False)
    win.mainwindow.setVisible(False)
    create_extension(dashboard, FTIRExtension, show_extension=True)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
