# SACFFM — User manual

SACFFM fits the measured UV-Vis-NIR transmittance of a thin film (or of a stack
of films) on a thick substrate and returns, for each layer, the thickness, the
refractive index n(λ), the extinction coefficient k(λ), the absorption
coefficient α(λ) and the band gap, each with a 1-sigma uncertainty. This manual
describes the structure of the program, its installation and its two ways of
use: the graphical interface and the command line.

## 1. Structure of the program

```
SACFFM/
├── main.py              graphical interface (entry point)
├── cli.py               command line
├── run_SACFFM.bat       Windows shortcut for main.py
├── core/                physics and fitting engines (no interface code)
├── data/                dispersion models, material library and n,k database
├── gui/                 windows of the graphical interface (PyQt5)
├── workers/             optimizer used by the manual fit
├── tests/               test suite (pytest)
├── example/             complete input/output examples
└── docs/                this manual
```

The program is organised in three levels:

1. **Physics** (`core/physics.py`, `core/substrate.py`). Dispersion models give
   the complex index N = n + ik of each layer: Cauchy, Wemple-DiDomenico,
   Tauc-Lorentz (analytic Kramers-Kronig), direct-gap Tauc-Lorentz (numerical
   Kramers-Kronig on a fixed grid) and a Drude term. The transmittance of the
   stack is computed with the characteristic-matrix (Abelès/Macleod) method at
   normal incidence for the coherent films, and the substrate is treated as a
   thick, incoherent and absorbing slab whose index and internal transmittance
   come from the measured bare-substrate spectrum.
2. **Fitting engines** (`core/fit_engine.py`, `core/multilayer_engine.py`).
   The fit runs on a grid uniform in photon energy (`core/preprocess.py`).
   A global search (differential evolution, several fixed seeds) is followed by
   a local trust-region refinement (`scipy.optimize.least_squares`). The
   Swanepoel pre-analysis (`core/pre_analysis.py`) provides the initial
   thickness, index and gap; the fringe spacing (`core/fringes.py`) gives a
   model-free total optical thickness that constrains the stack fit. The
   uncertainty (`core/uncertainty.py`) comes from the Jacobian at the solution,
   inflated by the correlation of the residuals.
3. **Interfaces.** The graphical interface (`main.py`, `gui/`) and the command
   line (`cli.py`) call the same engines and write the same JSON summary
   (`core/output.py`).

Materials for stacks come from the library (`core/library.py`):

- *measured single layers*: the LPP reference layers in
  `data/materials_library.json` (GaN and AlGaN, fitted by the program itself)
  and the layers registered by the user, stored in `biblioteca_usuario.json` in
  the user's application-data folder (`%APPDATA%\SACFFM` on Windows,
  `~/.config/SACFFM` elsewhere);
- *database*: tabulated n and k of reference materials
  (`data/horiba_database.json`, from the DeltaPsi2 library, Horiba).

## 2. Installation

Requirements: Python 3.9 or newer and the packages in `requirements.txt`
(numpy, scipy, matplotlib, PyQt5; pytest and tmm only for the tests).

```bash
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Linux / macOS
pip install -r requirements.txt
```

Check the installation by running the tests from the program folder:

```bash
python -m pytest tests
```

All 19 tests should pass (about 6 minutes).

## 3. Input files

A spectrum file is a text file (`.csv` or `.txt`) with:

- first column: wavelength in nm, or photon energy in eV (detected
  automatically from the values and converted to nm);
- second column: transmittance in % (values between 0 and 1 are detected and
  converted to %);
- optional third column: transmittance of the bare substrate, used when no
  separate substrate file is given.

Separators can be comma, semicolon, tab or space; the decimal separator can be
a point or a comma; header lines with text are skipped. A file with too few
numeric points is rejected with a message, and odd data (values above 100 %,
very few points) produce warnings.

Always measure the bare substrate in the same run as the film: the program
takes the substrate index from the region where it is transparent and its
absorption (UV cutoff, NIR loss) as an internal transmittance. A band gap above
the substrate cutoff cannot be determined by transmittance and is flagged.

## 4. Graphical interface

Start it with `python main.py` (or `run_SACFFM.bat` on Windows). A start guide
is shown at the first opening; it can be reopened from
**7. Advanced > Other tools > Getting started**, and the full help is in
**Other tools > Help (user guide)**. The interface is in English; Portuguese is
selected in **7. Advanced > Language / Idioma** (applies at the next start) or
with the environment variable `SACFFM_LANG=pt`.

The left panel is followed from top to bottom:

1. **Input data.** *Load film (.csv)* and *Load substrate (.csv)*.
2. **Substrate index.** *Derive from measured* (default when a substrate file is
   loaded) or *Glass / constant* with a given n.
3. **Sample stack.**
   - *Unknown sample (1 layer, tests the models)*: the program fits Cauchy,
     Tauc-Lorentz, direct-gap Tauc-Lorentz and Wemple-DiDomenico and keeps the
     model with the lowest error; a model with a gap is preferred when it fits
     within 15 % of the best RMS and its gap lies inside the measured range.
   - Known structure: untick the option, choose materials from the list and
     click *Add*, from the top layer (air side) to the substrate. The fit gives
     the thickness of each layer and, anchored to the library values, an index
     scale factor (±4 %) and the gap of each layer, plus a roughness
     (thickness non-uniformity) term.
   - *Register new layer (measured single layer)*: opens a window to load the
     spectrum of a single layer of a new material, fit it and save it in the
     library under a name. After a single-layer fit in the main window,
     *Save material to library* (panel 6) does the same.
4. **Fit.** *FIT* starts the fit in the background. A progress bar shows the
   elapsed time; the controls that would change the fit are locked until it
   ends. A single-layer fit takes about one minute; a two-layer stack, about
   three minutes.
5. **Results.** Thickness, gap, Tauc gap, n at 633 nm and RMS per region (edge,
   visible, NIR, total). Values shown in red, or marked `*` / `[!]` in the log,
   are at a search bound or not determined by the data and should be read as
   estimates. *+ Show all parameters* lists every fitted parameter.
6. **Export.** *Export fit data (.csv)* writes the wavelength, measured and
   fitted transmittance and n, k, α (single layer) or n and k of each layer
   (stack), together with a `_resumo.json` summary identical to the
   command-line output. *Export current plot (.png)* saves the plot as PNG or
   PDF.
7. **Advanced > Other tools.**
   - *Configure model / lock parameters* and *Manual fit (model + locks)*: fit
     with a chosen model, bounds and locked parameters.
   - *Error Map*: RMS as a function of two parameters around the fit, with 1D
     cuts. A narrow valley means a well-determined parameter; a wide or flat
     valley, a poorly determined one; a diagonal valley, correlated parameters.
   - *Virtual Lab*: transmittance, n, k and α of a layer on glass while the
     model parameters are moved with sliders.

The plot on the right has four views: *Transmittance*, *Index (n, k)*,
*Absorption (alpha)* and *Residual by region*. Stretches where the data do not
constrain n, k or α (opaque film, below the substrate cutoff) are drawn dotted.
The log at the bottom shows the progress, the model ranking, the parameters at
a search bound and the uncertainties.

## 5. Command line

```
python cli.py materials [--library FILE]
python cli.py fit   FILM [options]
python cli.py stack FILM --layers MATERIAL [MATERIAL ...] [--range LO HI ...] [options]
```

Common options of `fit` and `stack`:

| Option | Meaning |
|---|---|
| `--substrate FILE` | Transmittance of the bare substrate. Without it, a third column of the film file is used; without both, a constant index. |
| `--n-sub N` | Constant substrate index when there is no substrate spectrum (default 1.52). |
| `--column C` | Column of the film transmittance (default 1, i.e. the second column). |
| `--out FILE` | JSON file for the result (default: printed on screen). |
| `--curves FILE` | CSV file with the measured and fitted curves. |
| `-q`, `--quiet` | No progress log. |

Options of `stack`:

| Option | Meaning |
|---|---|
| `--layers` | Library materials, top layer (air side) first. A unique prefix of the name is accepted. `python cli.py materials` lists the names. |
| `--range LO HI` | Thickness search range in nm, one per layer, in layer order (default: the range stored in the library). |
| `--library FILE` | Use another material library JSON instead of the program library. |

### Output

`result.json` (single layer) contains:

| Key | Meaning |
|---|---|
| `model` | Selected dispersion model. |
| `rms_pct` | RMS error in %T per region: `edge`, `visible`, `NIR` and `total`. |
| `thickness_nm`, `n_633nm` | Thickness and refractive index at 633 nm. |
| `Eg_model_eV`, `Eg_model_source` | Gap parameter of the model with a gap. |
| `Eg_tauc_eV` | Direct Tauc gap from the (αE)² extrapolation. |
| `E04_eV` | Energy at which α = 10⁴ cm⁻¹. |
| `gap_undetermined_substrate_cutoff`, `substrate_cutoff_eV` | Whether the gap lies beyond the substrate cutoff, and the cutoff energy. |
| `at_search_bound` | Parameters that ended at a search bound. |
| `parameters` | All model parameters. |
| `model_ranking` | RMS of every model tested. |
| `uncertainty` | 1-sigma uncertainty of each parameter and of the derived thickness, n(633) and Tauc gap (`derived`). |

For a stack, `layers` gives, for each layer, the material, `thickness_nm`,
`n_scale`, `Eg_eV`, the library gap `Eg_library_eV`, and the flags
`at_search_bound` and `too_thin` (layer whose n and gap are not determined);
`roughness_fraction`, `roughness_nm` and
`fringe_optical_thickness_deviation_pct` follow, and `uncertainty` includes the
total thickness.

`curves.csv` has the columns `wavelength_nm`, `T_meas_pct`, `T_fit_pct` and,
for a single layer, `n`, `k` and `alpha_cm-1`.

## 6. Examples

`example/single_layer/` holds sample A10 of the accompanying paper
(Al0.07Ga0.93N on borosilicate glass): `A10.csv`, `glass.csv`, and the outputs
`result.json` and `curves.csv` obtained with

```bash
cd example/single_layer
python ../../cli.py fit A10.csv --substrate glass.csv --out result.json --curves curves.csv
```

`example/stack/` holds sample E2 (GaN on Al0.07Ga0.93N; the third column of
`E2.csv` is the bare substrate) and the outputs obtained with

```bash
cd example/stack
python ../../cli.py stack E2.csv --layers "GaN (S_0_60)" "Al0.07Ga0.93N (S_75_90)" --out result.json --curves curves.csv
```

The global search uses fixed seeds, so a run with the same package versions
reproduces these files (apart from the file path and the run time).
The program writes the absolute path of the input file in `film_file`; in the
files shipped here that path was replaced by the file name.

## 7. Notes and limits

- Normal incidence; isotropic, laterally homogeneous layers.
- In a stack, the total thickness is reliable; the split between layers of
  similar index is weakly determined and is reported with its uncertainty.
  Layers flagged `too_thin` should not be quoted.
- Gaps above the substrate cutoff (about 3.9–4.0 eV for borosilicate glass) are
  reported as not determinable.
- The database materials describe reference materials; a deposited film may
  differ. Prefer a measured single layer registered in the library.
