# SACFFM

**Software for the Analysis and Characterization of Multilayer Thin Films**
(Software de Análise e Caracterização de Filmes Finos Multicamadas)

SACFFM extracts the thickness, the refractive index n, the extinction
coefficient k, the absorption coefficient and the band gap of thin films from a
single UV-Vis-NIR transmittance spectrum. It handles single layers of unknown
composition and stacks of several layers, and it reports what the transmittance
can and cannot determine (parameters at a search bound, regions where n, k and
alpha are extrapolated, gaps beyond the substrate cutoff). Every fitted
parameter comes with a 1-sigma uncertainty.

It was developed at the Laboratório de Plasmas e Processos (LPP), Instituto
Tecnológico de Aeronáutica (ITA), Brazil, and validated on GaN and AlGaN films
grown by reactive magnetron sputtering.

License: MIT (see `LICENSE`). Program language: Python 3.

## Contents of this package

| File / folder | Description |
|---|---|
| `README.md` | This file: contents, installation, running, example and tests. |
| `LICENSE` | MIT license. |
| `requirements.txt` | Python packages needed by the program (numpy, scipy, matplotlib, PyQt5) and by the test suite (pytest, tmm). |
| `main.py` | Entry point of the graphical interface (`python main.py`). |
| `run_SACFFM.bat` | Windows shortcut that runs `python main.py` from the program folder. |
| `cli.py` | Command-line interface: single-layer fit, stack fit and material list, with JSON/CSV output. No graphical interface needed. |
| `docs/USER_MANUAL.md` | User manual: structure of the program, installation, the graphical interface, the command line, input and output formats. |
| `core/` | Physics and fitting engines (no interface code). |
| `core/physics.py` | Dispersion models (Cauchy, Wemple-DiDomenico, Tauc-Lorentz, direct-gap Tauc-Lorentz, Drude) and the transfer matrix of a film stack on a thick substrate. |
| `core/fit_engine.py` | Automatic single-layer fit: tests the dispersion models and keeps the one with the lowest error; Urbach tail, thickness spread and optional index gradient. |
| `core/multilayer_engine.py` | Fit of a known stack built from library materials (thickness of each layer, anchored index scale and gap, roughness). |
| `core/pre_analysis.py` | Swanepoel envelope pre-analysis: initial thickness, index and gap without user input. |
| `core/fringes.py` | Model-free total optical thickness from the fringe spacing (constraint for the stack fit). |
| `core/substrate.py` | Thick, incoherent and absorbing substrate derived from the measured bare-substrate spectrum. |
| `core/preprocess.py` | Resampling of the spectrum on a grid uniform in photon energy. |
| `core/uncertainty.py` | Covariance and SVD of the Jacobian at the solution; 1-sigma uncertainties. |
| `core/reader.py` | Reading and validation of spectrum files (CSV/TXT, nm or eV, decimal point or comma). |
| `core/output.py` | Fit result as a dictionary for the JSON output (shared by the command line and the interface export). |
| `core/language.py` | Portuguese/English translation table of the interface and messages. |
| `core/library.py` | Material library: LPP reference layers, layers registered by the user and the n,k database. |
| `data/materials.py` | Parameters, default values and bounds of each dispersion model. |
| `data/materials_library.json` | Calibrated library of the LPP reference single layers (GaN and AlGaN). |
| `data/horiba_database.json` | Tabulated n and k of reference materials (DeltaPsi2 library, Horiba). |
| `data/tools/build_horiba_database.py` | Script that generated `horiba_database.json` from the DeltaPsi2 `.ref` files (not needed to run the program). |
| `gui/` | Graphical interface (PyQt5 + matplotlib). |
| `gui/main_window.py` | Main window: data loading, substrate, sample stack, fit, results, plots and export. |
| `gui/layer_registration.py` | Window to register a measured single layer in the user library. |
| `gui/layer_editor.py` | Layer editor (model, parameter bounds and locks) for the manual fit. |
| `gui/error_map.py` | 2D error map with 1D cuts around the fitted point. |
| `gui/simulator.py` | Virtual laboratory: transmittance, n, k and alpha of a layer as the parameters are moved with sliders. |
| `gui/help_dialog.py` | Help window (user guide inside the program). |
| `gui/start_guide.py` | Start guide shown when the program opens. |
| `gui/spectrum_loader.py` | Spectrum loading with on-screen warnings. |
| `gui/language_qt.py` | Applies the translation to the Qt widgets and plots. |
| `gui/banner_lpp.png` | Banner image of the start guide. |
| `workers/optimizer.py` | Generic optimizer used by the manual fit (differential evolution + TRF). |
| `tests/` | Test suite (pytest). |
| `tests/test_forward_model.py` | Forward model: analytic cases, comparison with the independent `tmm` package (1 to 4 layers), numerical Kramers-Kronig against the closed form. |
| `tests/test_library.py` | Material library, user registration and use of a database layer in a stack fit. |
| `tests/test_cli_language.py` | File reading, translation and an end-to-end command-line fit of a synthetic spectrum. |
| `example/single_layer/` | Complete single-layer example: input `A10.csv` (Al0.07Ga0.93N film on glass) and `glass.csv` (bare substrate); output `result.json` and `curves.csv`. |
| `example/stack/` | Complete stack example: input `E2.csv` (GaN on Al0.07Ga0.93N; third column = bare substrate); output `result.json` and `curves.csv`. |

## Installation

Requires Python 3.9 or newer (tested with Python 3.13 on Windows 11).

```bash
python -m venv venv
# Windows:  venv\Scripts\activate      Linux/macOS:  source venv/bin/activate
pip install -r requirements.txt
```

Versions used in the tests of this package: numpy 2.5.5, scipy 1.18.1,
matplotlib 3.11.2, PyQt5 5.15.11, pytest 9.2.0, tmm 0.2.0.

## Running

Graphical interface (from the program folder):

```bash
python main.py
```

On Windows, double-clicking `run_SACFFM.bat` does the same. The interface opens
in English; Portuguese is selected in **7. Advanced > Language / Idioma** or with
the environment variable `SACFFM_LANG=pt`.

Command line:

```bash
python cli.py materials
python cli.py fit  film.csv --substrate glass.csv --out result.json --curves curves.csv
python cli.py stack stack.csv --layers "GaN (S_0_60)" "Al0.07Ga0.93N (S_75_90)" --out result.json
python cli.py --help
```

See `docs/USER_MANUAL.md` for the full description.

## Test run (example input and output)

Single layer (sample A10 of the paper, about 1 min):

```bash
cd example/single_layer
python ../../cli.py fit A10.csv --substrate glass.csv --out result.json --curves curves.csv
```

Expected result (`result.json`): Tauc-Lorentz model, thickness 790.4 ± 12.7 nm,
n(633 nm) = 2.211 ± 0.035, Tauc gap 3.626 ± 0.023 eV, total RMS 0.92 %T.
The search is seeded, so the same numbers are obtained on every run with the
package versions above.

Stack (sample E2, GaN on Al0.07Ga0.93N, about 3 min):

```bash
cd example/stack
python ../../cli.py stack E2.csv --layers "GaN (S_0_60)" "Al0.07Ga0.93N (S_75_90)" --out result.json --curves curves.csv
```

The third column of `E2.csv` is the bare substrate, so `--substrate` is not needed.

## Tests

```bash
python -m pytest tests
```

19 tests; about 6 minutes on a laptop (the end-to-end and stack tests run real fits).

## Input data format

Two numeric columns: wavelength in nm (or photon energy in eV) and
transmittance in % (0-1 is detected and converted). Comma, semicolon, tab or
space separators, decimal point or comma, and text header lines are accepted.
A third column, if present, is taken as the bare-substrate transmittance.
