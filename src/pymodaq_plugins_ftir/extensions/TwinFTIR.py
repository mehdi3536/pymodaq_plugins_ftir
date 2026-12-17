# -*- coding: utf-8 -*-
"""DashBoard extension for the TWINS FTIR spectrometer (Mehdi Danhiez & Jules Cochin)."""

import sys
from qtpy import QtWidgets
from pymodaq_gui import utils as gutils
from pymodaq_gui.qt_utils import mkQApp
from pymodaq_gui.plotting.data_viewers.viewer1D import Viewer1D
from pymodaq_gui.utils.status_palette import Status
from pymodaq_data import Q_
from pymodaq_data.data import DataCalculated, DataToExport, Axis
from pymodaq.utils.custom_ext import CustomExt
from pymodaq.utils.data import DataActuator
from pymodaq.utils.managers.modules.utils import ModuleType

from pymodaq_plugins_ftir.utils import get_config

from pymodaq_plugins_ftir.hardware.twins.calculations import calculate_parameters, spectrum_calculation


EXTENSION_NAME = 'FTIR TWINS Spectrometer'
CLASS_NAME = 'FTIRExtension'

class FTIRExtension(CustomExt):
    params = [
        {'title': 'User Inputs', 'name': 'entries', 'type': 'group', 'children': [
            {'title': 'Lambda min', 'name': 'l_min', 'type': 'float',
            'value': get_config('extension', 'l_min_nm'), 'min': 1.0, 'suffix': 'nm'},
            {'title': 'Lambda max', 'name': 'l_max', 'type': 'float',
            'value': get_config('extension', 'l_max_nm'), 'min': 2.0, 'suffix': 'nm'},
            {'title': 'Resolution dLambda', 'name': 'dl', 'type': 'float',
            'value': get_config('extension', 'dl_nm'), 'min': 0.1, 'suffix': 'nm'},
            {'title': 'Acquisition time', 'name': 't_acq', 'type': 'float',
            'value': get_config('extension', 't_acq_s'), 'min': 0.01, 'suffix': 's'},
            {'title': 'Oversampling n_q', 'name': 'nq', 'type': 'int',
            'value': get_config('extension', 'nq'), 'min': 2},
            {'title': 'Start position', 'name': 'start_pos', 'type': 'float',
            'value': get_config('extension', 'start_position_mm'),
            'min': get_config('extension', 'stage_min_mm'),
            'max': get_config('extension', 'stage_max_mm'), 'suffix': 'mm'},
            {'title': 'FFT calibration', 'name': 'calibration', 'type': 'list',
            'limits': ['Sellmeier', 'Single point'],
            'value': get_config('extension', 'calibration')},
        ]},

        {'title': 'Calculated Parameters', 'name': 'calculated', 'type': 'group', 'children': [
            {'title': 'State', 'name': 'state', 'type': 'multistate_led',
            'limits': 'status', 'value': Status.IDLE},
            {'title': 'Travel range Delta_x', 'name': 'delta_x', 'type': 'float', 'value': 0.0, 'readonly': True,
            'suffix': 'mm'},
            {'title': 'Velocity v', 'name': 'velocity', 'type': 'float', 'value': 0.0, 'readonly': True,
            'suffix': 'mm/s'},
            {'title': 'Sampling frequency fs', 'name': 'fs', 'type': 'float', 'value': 0.0, 'readonly': True,
            'suffix': 'Hz'},
            {'title': 'Number of points N', 'name': 'n_pts', 'type': 'int', 'value': 0, 'readonly': True},
        ]},
    ]
    # Initialize the FTIR extension user interface and compute initial scan parameters.
    def __init__(self, dockarea, dashboard):
        super().__init__(dockarea, dashboard, add_toolbar_break=False)
        self.setup_ui()
        self.compute_parameters()

    # Create and lay out the parameter tree dock alongside the 1D interferogram and spectrum viewers.
    def setup_docks_and_widgets(self):
        dock_settings = gutils.Dock('FTIR Parameters', size=(350, 350))
        self.dockarea.addDock(dock_settings, 'left')
        dock_settings.addWidget(self.settings_tree)
        self.tree.addParameters(self.modules_manager.settings.child('actuators'))
        self.tree.addParameters(self.modules_manager.settings.child('detectors'))

        dock_interf = gutils.Dock('Interferogram I(t)', size=(600, 300))
        self.dockarea.addDock(dock_interf, 'right')
        self.viewer_interf = Viewer1D(QtWidgets.QWidget())
        dock_interf.addWidget(self.viewer_interf.parent)

        dock_spec = gutils.Dock('Spectrum I(lambda)', size=(600, 300))
        self.dockarea.addDock(dock_spec, 'bottom', dock_interf)
        self.viewer_spec = Viewer1D(QtWidgets.QWidget())
        dock_spec.addWidget(self.viewer_spec.parent)

    # Set up the File menu and attach the shared DashBoard toolbar.
    def setup_menus_and_toolbars(self, menubar=None):
        self.add_menu('file', 'File')
        self.create_dashboard_toolbar(add_break=False)

    # Register the checkable Grab action in the toolbar.
    def setup_actions(self):
        self.add_action('grab', 'Grab', 'play', 'Start FTIR acquisition', checkable=True, toolbar=self.toolbar)

    # Connect UI actions to their handler slots.
    def connect_things(self):
        self.connect_action('grab', self.grab)

    # Update the status LED and the bottom status bar message.
    def _set_status(self, message, state=Status.IDLE, wait_time=8000):
        self.settings.child('calculated', 'state').setValue(state)
        self.update_status(message, wait_time=wait_time)

    # Recompute the scan and acquisition parameters whenever a user input value is modified.
    def value_changed(self, param):
        if param.name() in ('l_min', 'l_max', 'dl', 't_acq', 'nq', 'start_pos'):
            self.compute_parameters()

    # Calculate physical scan parameters and display them in the settings tree.
    def compute_parameters(self):
        self.lambda_min = self.q_from_param('entries', 'l_min')
        self.lambda_max = self.q_from_param('entries', 'l_max')
        dl = self.q_from_param('entries', 'dl')
        t_acq = self.q_from_param('entries', 't_acq')
        n_q = self.settings['entries', 'nq']
        self.start_pos = self.q_from_param('entries', 'start_pos')

        self.delta_x, self.v, self.T_acq, self.fs, self.N = calculate_parameters(
            self.lambda_min, self.lambda_max, dl, t_acq, n_q)
        self.stop_pos = self.start_pos + self.delta_x

        stage_min = Q_(get_config('extension', 'stage_min_mm'), 'mm')
        stage_max = Q_(get_config('extension', 'stage_max_mm'), 'mm')
        if self.start_pos < stage_min or self.stop_pos > stage_max:
            raise ValueError(f'Scan [{self.start_pos:.3f~}, {self.stop_pos:.3f~}] out of stage bounds '
                             f'[{stage_min:.3f~}, {stage_max:.3f~}].')

        self.param_from_q(self.T_acq, 'entries', 't_acq')
        self.param_from_q(self.delta_x, 'calculated', 'delta_x')
        self.param_from_q(self.v, 'calculated', 'velocity')
        self.param_from_q(self.fs, 'calculated', 'fs')
        self.settings.child('calculated', 'n_pts').setValue(self.N)
        self._set_status('Valid parameters')

    # Stop actuator motion and detector acquisition, reset the Grab button, and report the status.
    def _abort_scan(self, message, state=Status.IDLE):
        self.set_action_checked('grab', False)
        mm = self.modules_manager
        if len(mm.selected_actuators_name) == 1:
            mm.get_mod_from_name(mm.selected_actuators_name[0], ModuleType.Actuator).stop_motion()
        if len(mm.selected_detectors_name) == 1:
            mm.get_mod_from_name(mm.selected_detectors_name[0], ModuleType.Detector).stop_grab()
        self._set_status(message, state=state)

    # Configure the selected stage and acquisition card and move the stage to the scan start position.
    def grab(self, state):
        if not state:
            self._abort_scan('FTIR acquisition aborted.')
            return
        self.compute_parameters()

        mm = self.modules_manager
        if len(mm.selected_actuators_name) != 1 or len(mm.selected_detectors_name) != 1:
            self._abort_scan('Select exactly one actuator and one detector in the FTIR Parameters panel.',
                             state=Status.WARNING)
            return

        stage = mm.get_mod_from_name(mm.selected_actuators_name[0], ModuleType.Actuator)
        card = mm.get_mod_from_name(mm.selected_detectors_name[0], ModuleType.Detector)

        stage.settings.child('actuator_settings', 'velocity').setValue(self.v.to('mm/s').magnitude)
        card.settings.child('detector_settings', 'rate').setValue(self.fs.to('Hz').magnitude)
        card.settings.child('detector_settings', 'n_samples').setValue(self.N)
        card.settings.child('detector_settings', 'channels', 'diff').setValue(True)

        start_mm = self.start_pos.to('mm').magnitude
        self._set_status(f'Moving to start position ({start_mm:.3f} mm)...', state=Status.RUNNING)
        mm.move_actuators_with_callback(
            DataToExport('actuators', data=[DataActuator(stage.title, data=start_mm, units='mm')]),
            callback=self.on_stage_move_done,)
        mm.actuators_timeout_timer.stop()

    # Launch the continuous stage scan to the end position concurrently with the detector acquisition.
    def on_stage_move_done(self, dte_act):
        if not self.is_action_checked('grab'):
            return
        mm = self.modules_manager
        stage = mm.get_mod_from_name(mm.selected_actuators_name[0], ModuleType.Actuator)
        start_mm = self.start_pos.to('mm').magnitude
        stop_mm = self.stop_pos.to('mm').magnitude
        self._set_status(f'Scanning ({start_mm:.3f} -> {stop_mm:.3f} mm)...', state=Status.RUNNING)
        stage.move_abs(DataActuator(data=stop_mm, units='mm'))
        mm.grab_data_with_callback(callback=self.on_grab_done)
        mm.detectors_timeout_timer.stop()

    # Plot the acquired time-domain interferogram from the selected detector and compute and display the FTIR spectrum.
    def on_grab_done(self, dte):
        if not self.is_action_checked('grab'):
            return
        self.set_action_checked('grab', False)
        dwa = dte.get_data_from_name('Amplified difference')
        self.viewer_interf.show_data(dwa)

        wl, spectrum = spectrum_calculation(
            dwa.data[0], self.fs, self.v, self.lambda_min, self.lambda_max, self.settings['entries', 'calibration'])
        self.viewer_spec.show_data(DataCalculated('Spectrum', data=[spectrum], axes=[Axis('Wavelength', units='nm', data=wl.to('nm').magnitude)]))
        self._set_status('FTIR scan and spectrum calculation completed.')

    # Allow closing the extension only when no FTIR acquisition is currently running.
    def _quit_fun(self):
        if self.is_action_checked('grab'):
            self._set_status('Stop the FTIR acquisition before closing the extension.', state=Status.WARNING)
            return False
        return True

# Launch a hidden DashBoard and open the standalone FTIR Spectrometer extension window.
def main():
    from pymodaq.dashboard import load_dashboard_with_arguments
    from pymodaq.utils.gui_utils.loader_utils import create_extension

    app = mkQApp('FTIR')
    win, dashboard, _ = load_dashboard_with_arguments(show_dashboard=False, load_extension=False)
    win.mainwindow.setVisible(False)
    win_ext, ext = create_extension(dashboard, FTIRExtension, show_extension=True)
    sys.exit(app.exec())

if __name__ == '__main__':
    main()