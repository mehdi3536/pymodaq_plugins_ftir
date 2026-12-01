# -*- coding: utf-8 -*-
"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Main code for the spectrometer project with Raspberry Pi

"""
import sys
from qtpy import QtWidgets
from pymodaq_gui import utils as gutils
from pymodaq_gui.qt_utils import mkQApp
from pymodaq_gui.plotting.data_viewers.viewer1D import Viewer1D
from pymodaq.extensions.utils import CustomExt
from pymodaq.dashboard import DashBoard
from pymodaq_utils.logger import set_logger, get_module_name

# NOUVEAU : import de ta fonction depuis input_parameter.py
try:
    from pymodaq_plugins_ftir.extensions.input_parameter import calcul_parametres
except ImportError:
    from input_parameter import calcul_parametres

logger = set_logger(get_module_name(__file__))


class FTIRExtension(CustomExt):
    params = [
        {'title': 'Entrées utilisateur', 'name': 'entrees', 'type': 'group', 'children': [
            {'title': 'Lambda min (nm)', 'name': 'l_min', 'type': 'float', 'value': 400.0},
            {'title': 'Lambda max (nm)', 'name': 'l_max', 'type': 'float', 'value': 800.0},
            {'title': 'Résolution dLambda (nm)', 'name': 'dl', 'type': 'float', 'value': 5.0},
            {'title': 'Temps acquisition (s)', 'name': 't_acq', 'type': 'float', 'value': 3.0},
            {'title': 'Suréchantillonnage n_q', 'name': 'nq', 'type': 'int', 'value': 10},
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
        self.add_action('acquire', 'Acquérir', 'play', "Lancer l'acquisition FTIR",
                        checkable=True, toolbar=self.toolbar)
        logger.debug('actions set')

    def connect_things(self):
        '''
        subclass method from CustomExt
        '''
        logger.debug('connecting things')
        self.connect_action('quit', self.quit_fun)
        self.connect_action('acquire', self.acquire)
        logger.debug('connecting done')

    def value_changed(self, param):
        '''
        subclass method from CustomExt
        '''
        logger.debug(f'calling value_changed with param {param.name()}')
        if param.name() in ['l_min', 'l_max', 'dl', 't_acq', 'nq']:
            self.compute_parameters()

    # NOUVEAU : appelle ta fonction calcul_parametres avec conversions d'unités
    def compute_parameters(self):
        l_min = self.settings.child('entrees', 'l_min').value() * 1e-9
        l_max = self.settings.child('entrees', 'l_max').value() * 1e-9
        dl = self.settings.child('entrees', 'dl').value() * 1e-9
        t_acq = self.settings.child('entrees', 't_acq').value()
        nq = self.settings.child('entrees', 'nq').value()

        try:
            delta_x, v, t_acq_corr, fe, n_pts = calcul_parametres(l_min, l_max, dl, t_acq, nq)
        except ValueError as err:
            logger.warning(str(err))
            return

        if abs(t_acq_corr - t_acq) > 1e-6:
            self.settings.child('entrees', 't_acq').setValue(round(t_acq_corr, 4))

        self.settings.child('calculs', 'delta_x').setValue(round(delta_x * 1e3, 4))
        self.settings.child('calculs', 'vitesse').setValue(round(v * 1e3, 4))
        self.settings.child('calculs', 'fe').setValue(round(fe, 2))
        self.settings.child('calculs', 'n_pts').setValue(int(round(n_pts)))

    def quit_fun(self):
        self.mainwindow.close()

    def acquire(self, state: bool):
        logger.debug(f'Bouton Acquérir cliqué : état = {state}')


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