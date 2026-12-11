[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![PyPI](https://img.shields.io/pypi/v/mmg-dataviewer.svg)](https://pypi.org/project/mmg-dataviewer/)
[![Tests](https://github.com/DiamondLightSource/mmg_dataviewer/actions/workflows/tests.yml/badge.svg)](https://github.com/DiamondLightSource/mmg_dataviewer/actions/workflows/tests.yml)

# DataViewer for mmg_toolbox
Simple dataviewers for NeXus files from beamlines at Diamond Light Source in
the Magnetic Materials Group, built on [mmg_toolbox](https://github.com/DiamondLightSource/mmg_toolbox).

The package has two GUIs:
- `dataviewer-qt`: a simpler and more modern PySide6 rewrite of the original windows, with light and dark themes,
  plus an MSMapper window for reciprocal space mapping (`msmapper-qt`).
- `dataviewer`: the original tkinter viewer.

![Qt Data Viewer](docs/images/mmg_qt_dataviewer/data_viewer.png)

Source          | <https://github.com/DiamondLightSource/mmg_dataviewer>
:---:           | :---:
PyPI            | <https://pypi.org/project/mmg-dataviewer/>
mmg_toolbox     | <https://github.com/DiamondLightSource/mmg_toolbox>
Documentation   | <https://diamondlightsource.github.io/mmg_toolbox>


### Installation
*Requires:* Python >=3.11, h5py, matplotlib, pillow, mmg_toolbox, PySide6
```bash
python -m pip install mmg-dataviewer
```

The 3D isosurface in the MSMapper window needs the optional `3d` extra (pyqtgraph, PyOpenGL):
```bash
python -m pip install "mmg-dataviewer[3d]"
```

For the latest version from GitHub:
```bash
python -m pip install git+https://github.com/DiamondLightSource/mmg_dataviewer.git
```

Or create a conda-forge environment with every dependency, including Jupyter and the 3D view (pyqtgraph, PyOpenGL):
```bash
git clone https://github.com/DiamondLightSource/mmg_dataviewer.git
cd mmg_dataviewer
conda env create -f environment.yaml   # or mamba / micromamba
conda activate mmg-dataviewer
```

The package used to be called `mmg-tk-dataviewer`. To upgrade an old install, remove it first so
that two packages don't both install the `dataviewer` command:
```bash
python -m pip uninstall mmg-tk-dataviewer
python -m pip install mmg-dataviewer
```
The Python modules keep their names: `mmg_tk_dataviewer` (tkinter) and `mmg_qt_dataviewer` (Qt).

### Usage (Qt)
```bash
$ dataviewer-qt                     # experiment selection window for the default beamline
$ dataviewer-qt i16                 # experiment selection window for a specific beamline
$ dataviewer-qt /path/to/experiment # data viewer for a folder of NeXus files
$ dataviewer-qt /path/to/scan.nxs   # NeXus viewer for a single file
$ dataviewer-qt --help              # list options and available beamlines
```

The other windows open from the data viewer: Multi-Scan Analysis, XMCD Visualiser, MSMapper and the script editor
from *Processing*, the file browsers from the menu bar, and Peak Fitting from a plot's *Analyse* menu.
Change between light and dark themes under *View › Theme*.

#### MSMapper
The MSMapper window runs the reciprocal space mapping program msmapper on a set of scans, then finds, plots and
fits the peak in the volume, with slices, a 3D isosurface and export for ParaView or Blender.
Open it from *Processing › MSMapper* in the data viewer, or directly:
```bash
$ msmapper-qt                                 # MSMapper window for the current experiment
$ msmapper-qt /path/to/1234.nxs /path/to/1235.nxs  # with these scan files (all in one folder)
$ msmapper-qt /path/to/experiment 1234 1235   # a data folder and scan numbers (-1 for the last scan)
$ msmapper-qt i16 ...                         # use a beamline's config
```

Or from Python:
```python
from mmg_qt_dataviewer import run, run_msmapper

run('/path/to/experiment')  # same as the dataviewer-qt command
run_msmapper('/path/to/1234.nxs', '/path/to/1235.nxs')
```

### Usage (tkinter)
![tkinter Data Viewer](docs/images/data_viewer.png)

```bash
$ dataviewer                     # experiment selection window for the default beamline
$ dataviewer i16                 # experiment selection window for a specific beamline
$ dataviewer /path/to/experiment # data viewer for a folder of NeXus files
$ dataviewer /path/to/scan.nxs   # NeXus tree viewer for a single file
$ dataviewer --help              # list options and available beamlines
```

Or from Python:
```python
from mmg_tk_dataviewer import run, create_data_viewer, create_nexus_viewer

run()  # same as the dataviewer command
create_data_viewer('/path/to/experiment')
create_nexus_viewer('/path/to/scan.nxs')
```

### @DLS
The dataviewer is available via the module system:
```bash
$ module load mmg
(python)$ dataviewer
```

### Development
[mmg_toolbox](https://github.com/DiamondLightSource/mmg_toolbox) is used as an editable install from a sibling
checkout (`../mmg_toolbox`), which in turn uses [hdfmap](https://github.com/DiamondLightSource/hdfmap) from `../hdfmap`,
so clone all three side by side:
```bash
$ uv run dataviewer-qt i16       # run from the source folder
$ uv run --extra dev pytest      # run the tests
```

The version comes from the git tag (setuptools-scm). To release, push a tag and the
[publish workflow](.github/workflows/pypi-publish.yml) builds the package and uploads it to PyPI:
```bash
$ git tag v0.2.5
$ git push origin v0.2.5
```
