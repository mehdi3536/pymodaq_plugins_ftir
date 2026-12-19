# Installation and User Guide — FTIR TWINS Spectrometer

## 1. Requirements and Supported Versions

- **Python**: **3.10 to 3.13** (tested with **Python 3.12**, e.g. with Miniforge / Conda).
- **Qt backend**: **PyQt6** (recommended; PySide6 or PyQt5 also work).
- **PyMoDAQ**: **`pymodaq >= 5.3.16`** and **`pymodaq_gui >= 5.3.16`** (required for `q_from_param` and `param_from_q`), along with `pymodaq_data >= 5.3.16`, `pymodaq_utils`, and `numpy`.
- **This package**: `pymodaq_plugins_ftir` installed in the same Python environment (tested on Windows against the simulated `FTIRStageSim` and `FTIRCardSim` plugins; no hardware driver required for simulation).

---

## 2. Step-by-Step Installation

1. **Create and activate a clean Python environment** (example using Conda / Miniforge):
   ```bash
   conda create -n pymodaq_env python=3.12 -y
   conda activate pymodaq_env
   ```

2. **Install the Qt backend and the latest PyMoDAQ packages**:
   ```bash
   pip install pyqt6
   pip install --upgrade pymodaq pymodaq_gui pymodaq_data pymodaq_utils
   ```

3. **Install `pymodaq_plugins_ftir`** (from the root of the cloned repository):
   ```bash
   cd path/to/pymodaq_plugins_ftir
   pip install -e .
   ```

---

## 3. Initial Instrument Setup (One-Time Configuration)

The `FTIR TWINS Spectrometer` extension drives two DashBoard control modules whose exact names are defined in `resources/config_template.toml` (`[extension]` section):
- **`stage`** for the actuator (delay stage)
- **`card`** for the 1D detector (acquisition card)

> **Important:** Do not add the modules manually with the `AddModule` button, as it assigns random names (`ActWithID_94`, `DetWithID_984`, etc.). Instead, create a saved **Experiment** once:

1. Launch the PyMoDAQ DashBoard from your terminal:
   ```bash
   dashboard
   ```
2. In the top toolbar, click the **blue triangle icon** (*Experiment Manager*).
3. Click the **green `+` button** (*New Experiment*, `Ctrl+N`) and name the experiment **`ftir`**.
4. Next to **`Actuators:`**, click **`Add`** and select **`FTIRStageSim`**:
   - Expand the added item and set **`Name:`** to **`stage`** (lowercase).
   - Make sure **`Init?:`** (under `Info:`) is checked.
5. Next to **`Detectors:`**, click **`Add`** and select **`DAQ1D` → `FTIRCardSim`**:
   - Expand the added item and set **`Name:`** to **`card`** (lowercase).
   - Make sure **`Init?:`** (under `Info:`) is checked.
6. Click the **blue save icon** (*Save Experiment*, `Ctrl+S`), then close the *Experiment Manager* window.

---

## 4. Running an FTIR Measurement

1. **Open the DashBoard**: run `dashboard` in your terminal.
2. **Load the instruments**: in the top toolbar (next to the blue triangle icon), select **`ftir`** in the dropdown list and click the **arrow button** right next to it to load and initialize `stage` and `card`.
3. **Launch the FTIR extension**: once the experiment is loaded, go to the extension dropdown in the top-right of the DashBoard toolbar (displaying **`Scanner`** by default), select **`FTIR TWINS Spectrometer`**, and click the **arrow button** next to it (or use the top menu bar: **Extensions → FTIR TWINS Spectrometer**).
4. **Set scan parameters**: in the **FTIR Parameters** panel on the left, adjust your spectral inputs (`Lambda min`, `Lambda max`, `Resolution dLambda`, `Acquisition time`, `Oversampling n_q`, `Start position`, `FFT calibration`). The calculated physical scan parameters (`Delta_x`, `v`, `fs`, `N`) update automatically below.
5. **Start acquisition**: click **Grab** (play icon) in the toolbar. The `stage` actuator moves to `Start position` and scans continuously while `card` acquires the time-domain interferogram $I(t)$ (displayed top-right), after which the calibrated wavelength spectrum $I(\lambda)$ is computed and displayed (bottom-right).

---

## 5. Troubleshooting (Common Startup Errors)

- **`AttributeError: 'FTIRExtension' object has no attribute 'q_from_param'` (or `'param_from_q'`)**:
  Your `pymodaq` / `pymodaq_gui` installation is too old (`q_from_param` requires `pymodaq_gui >= 5.3.13`, tested with `5.3.16`). Run:
  ```bash
  pip install --upgrade pymodaq pymodaq_gui pymodaq_data pymodaq_utils
  pip install -e .
  ```
- **Parameter initialization fails (`None` values) or uses outdated defaults after a `git pull`**:
  PyMoDAQ creates a local copy named `config_ftir.toml` on first run (typically in `C:\ProgramData\.pymodaq\config\` on Windows or `~/.pymodaq/config/` on Linux/macOS). Delete that local `config_ftir.toml` file so PyMoDAQ regenerates it cleanly from `resources/config_template.toml`.
- **`FTIR TWINS Spectrometer` does not appear in the DashBoard extension list**:
  Make sure you ran `pip install -e .` from the root of this repository inside the same Python environment used to launch `dashboard`.
