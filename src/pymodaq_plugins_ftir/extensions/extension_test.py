# -*- coding: utf-8 -*-

"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Dashboard Extension
""
"""
import sys
import numpy as np
from qtpy import QtWidgets
from pymodaq_gui import utils as gutils
from pymodaq_gui.qt_utils import mkQApp
from pymodaq_gui.plotting.data_viewers.viewer1D import Viewer1D
from pymodaq_data.data import DataCalculated, Axis
from pymodaq.extensions.utils import CustomExt
from pymodaq.dashboard import DashBoard
from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq_plugins_ftir.hardware.twins.calculations import (
    calcul_parametres,
    calcul_spectre,
    Q_,
)

logger = set_logger(get_module_name(__file__))


class FTIRExtension(CustomExt):
    params = [
        {'title': 'Entrées utilisateur', 'name': 'entrees', 'type': 'group', 'children': [
            {'title': 'Lambda min (nm)', 'name': 'l_min', 'type': 'float', 'value': 400.0},
            {'title': 'Lambda max (nm)', 'name': 'l_max', 'type': 'float', 'value': 800.0},
            {'title': 'Résolution dLambda (nm)', 'name': 'dl', 'type': 'float', 'value': 5.0},
            {'title': 'Temps acquisition (s)', 'name': 't_acq', 'type': 'float', 'value': 3.0},
            {'title': 'Suréchantillonnage n_q', 'name': 'nq', 'type': 'int', 'value': 10},
            {'title': 'Calibration FFT', 'name': 'calibration', 'type': 'str', 'value': 'Sellmeier'},
        ]},
        {'title': 'Paramètres calculés', 'name': 'calculs', 'type': 'group', 'children': [
            {'title': 'Course Delta_x (mm)', 'name': 'delta_x', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Vitesse v (mm/s)', 'name': 'vitesse', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Fréquence fe (Hz)', 'name': 'fe', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Nombre de points N', 'name': 'n_pts', 'type': 'int', 'value': 0, 'readonly': True},
        ]},
    ]

    def __init__(self, dockarea, dashboard):
        super().__init__(dockarea, dashboard)
        self._scan_state = 'idle'       # 'idle', 'moving_to_start' ou 'scanning'
        self._stage_connected = False
        self.setup_ui()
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
        self.modules_manager.det_done_signal.connect(self.on_grab_done)
        logger.debug('connecting done')

    def value_changed(self, param):
        '''
        subclass method from CustomExt
        '''
        logger.debug(f'calling value_changed with param {param.name()}')
        if param.name() in ['l_min', 'l_max', 'dl', 't_acq', 'nq']:
            self.compute_parameters()

    def compute_parameters(self) -> bool:
        '''
        Calcule les grandeurs physiques avec Pint (Q_) et met à jour l'interface.
        '''
        self.lambda_min = Q_(self.settings.child('entrees', 'l_min').value(), 'nm')
        self.lambda_max = Q_(self.settings.child('entrees', 'l_max').value(), 'nm')
        delta_lambda = Q_(self.settings.child('entrees', 'dl').value(), 'nm')
        t_acq = Q_(self.settings.child('entrees', 't_acq').value(), 's')
        n_q = self.settings.child('entrees', 'nq').value()

        try:
            self.delta_x, self.v, self.T_acq, self.fe, self.N = calcul_parametres(
                self.lambda_min, self.lambda_max, delta_lambda, t_acq, n_q
            )
        except ValueError as err:
            logger.warning(str(err))
            return False

        t_acq_s = self.T_acq.to('s').magnitude
        if abs(t_acq_s - t_acq.to('s').magnitude) > 1e-6:
            self.settings.child('entrees', 't_acq').setValue(round(t_acq_s, 4))

        self.settings.child('calculs', 'delta_x').setValue(round(self.delta_x.to('mm').magnitude, 4))
        self.settings.child('calculs', 'vitesse').setValue(round(self.v.to('mm/s').magnitude, 4))
        self.settings.child('calculs', 'fe').setValue(round(self.fe.to('Hz').magnitude, 2))
        self.settings.child('calculs', 'n_pts').setValue(int(round(self.N)))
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

        walk(module.settings)

    def grab(self, state: bool):
        '''
        Étape 1 du scan : configure la platine (en µm/s) et la carte d'acquisition,
        puis envoie la platine au point de départ -delta_x / 2.
        '''
        actuators = self.modules_manager.actuators
        detectors = self.modules_manager.detectors

        if not state:
            self._scan_state = 'idle'
            if actuators:
                actuators[0].stop_motion()
            self.modules_manager.stop_grab()
            logger.info('Acquisition FTIR interrompue.')
            return

        if not self.compute_parameters():
            self.set_action_checked('grab', False)
            return

        if not actuators or not detectors:
            logger.warning("Ajoute d'abord FTIRStageSim (Actuator) et FTIRCardSim (1D Viewer) dans le DashBoard.")
            self.set_action_checked('grab', False)
            return

        stage = actuators[0]
        card = detectors[0]

        if not self._stage_connected:
            stage.move_done_signal.connect(self.on_stage_move_done)
            self._stage_connected = True

        # Conversions dans les unités du simulateur (µm, µm/s, Hz)
        delta_x_um = float(self.delta_x.to('um').magnitude)
        v_um_s = float(self.v.to('um/s').magnitude)
        fe_hz = float(self.fe.to('Hz').magnitude)
        n_samples = int(round(self.N))

        # Configuration de la vitesse de la platine et des paramètres de la carte MCC 128
        self._set_module_param(stage, ['velocity_um_s', 'velocity', 'speed'], v_um_s)
        self._set_module_param(card, ['rate_hz', 'sampling_rate', 'frequency', 'fe'], fe_hz)
        self._set_module_param(card, ['n_samples', 'samples', 'n_pts'], n_samples)
        self._set_module_param(card, ['channel', 'channels'], 'diff')

        # Positionnement initial en -delta_x / 2 (balayage symétrique autour de x0 = 0 µm)
        self._start_um = -delta_x_um / 2.0
        self._stop_um = +delta_x_um / 2.0
        self._scan_state = 'moving_to_start'

        logger.info(f'Positionnement au départ : {self._start_um:.1f} µm à {v_um_s:.1f} µm/s')
        stage.move_abs(self._start_um)

    def on_stage_move_done(self, position):
        '''
        Étape 2 du scan : déclenchée dès que la platine atteint -delta_x / 2.
        Lance simultanément le mouvement continu vers +delta_x / 2 et l'acquisition carte.
        '''
        if self._scan_state != 'moving_to_start':
            return

        self._scan_state = 'scanning'
        stage = self.modules_manager.actuators[0]
        pos_val = float(np.squeeze(position.value())) if hasattr(position, 'value') else float(np.squeeze(position))

        logger.info(f'Départ atteint ({pos_val:.1f} µm). Lancement du scan vers {self._stop_um:.1f} µm...')
        stage.move_abs(self._stop_um)
        self.modules_manager.grab_datas()

    def on_grab_done(self, dte):
        '''
        Étape 3 du scan : appelée lorsque la carte a fini d'acquérir les N échantillons.
        Extrait la voie diff, affiche I(t) puis calcule et affiche le spectre I(lambda).
        '''
        if self._scan_state != 'scanning':
            return
        self._scan_state = 'idle'

        dwa_1d = dte.get_data_from_dim('Data1D')
        if not dwa_1d:
            logger.warning('Aucune donnée 1D reçue depuis FTIRCardSim.')
            self.set_action_checked('grab', False)
            return

        dwa = dwa_1d[0]
        # Si le viewer renvoie les 3 voies (monitor_plus, monitor_minus, diff), on prend la 3e ('diff')
        if len(dwa.data) >= 3:
            signal = np.asarray(dwa.data[2], dtype=float)
        else:
            signal = np.squeeze(np.asarray(dwa.data[0], dtype=float))

        # 1. Tracé de l'interférogramme I(t)
        t_s = (np.arange(len(signal)) / self.fe).to('s').magnitude
        data_interf = DataCalculated(
            'Interférogramme',
            data=[signal],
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
            axes=[Axis(label="Longueur d'onde", units='nm', data=wl_nm, index=0)],
        )
        self.viewer_spec.show_data(data_spec)

        self.set_action_checked('grab', False)
        logger.info('Scan FTIR et calcul du spectre terminés.')

    def quit_fun(self):
        self.mainwindow.close() ""


def main():
    app = mkQApp('FTIR')

    # Fenêtre 1 : le DashBoard PyMoDAQ
    win_dash = QtWidgets.QMainWindow()
    area_dash = gutils.DockArea()
    win_dash.setCentralWidget(area_dash)
    dashboard = DashBoard(area_dash)
    win_dash.show()

    # Fenêtre 2 : ton extension FTIR
    win_ext = QtWidgets.QMainWindow()
    area_ext = gutils.DockArea()
    win_ext.setCentralWidget(area_ext)
    win_ext.setWindowTitle('FTIR Spectrometer')
    ext = FTIRExtension(area_ext, dashboard)
    win_ext.show()

    sys.exit(app.exec_())


if __name__ == '__main__':
    main()