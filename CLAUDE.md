# CLAUDE.md

NeXus/HDF5 data viewer for the Diamond Light Source Magnetic Materials Group (beamlines i06, i10, i16, i21…).
There are two GUIs in one package (`mmg-dataviewer`, formerly `mmg-tk-dataviewer`):

| Package | Command | Framework |
|---|---|---|
| `src/mmg_tk_dataviewer/` | `dataviewer` | Tkinter, the original |
| `src/mmg_qt_dataviewer/` | `dataviewer-qt` | PySide6, a simpler and more modern rewrite of the same windows |

Both rely on **mmg_toolbox** for file reading, fitting, XAS/XMCD processing, script templates and beamline/env helpers. They also rely on **hdfmap** (`NexusMap`) to resolve names in NeXus files. Keep the GUI code thin and put data logic in mmg_toolbox.

## Commands

```sh
uv run dataviewer-qt [beamline | folder | file.nxs]   # Qt viewer
uv run dataviewer   [beamline | folder | file.nxs]    # tk viewer
uv run msmapper-qt [beamline] [scan files | folder scan numbers]  # Qt MSMapper window
uv run --extra dev pytest                             # all tests
uv run --extra dev pytest tests/test_qt_dataviewer.py -rs
```

- `mmg-toolbox` is an **editable path source at `../mmg_toolbox`** (see `[tool.uv.sources]`), so a sibling checkout must exist. Commit `uv.lock` whenever dependencies change.
- **PySide6 is capped `<6.10`.** Wheels from 6.10 onwards need glibc 2.34, but the Diamond workstations run RHEL 8 with glibc 2.28. Don't raise the cap.
- Users have **no admin rights**, so they can't `apt-get`. Fixes must work with pip/uv wheels alone.

## Tests

- `tests/test_qt_dataviewer.py`:
  - Runs off-screen with `QT_QPA_PLATFORM=offscreen`, set by default in the test.
  - Writes its own small NeXus files with the `make_scan` fixture.
  - Uses a config with `roi=[]` and a simple `metadata_string`, because the beamline metadata strings fail on synthetic files.
  - Skips via `pytest.importorskip('PySide6.QtWidgets', exc_type=ImportError)` if Qt's system libraries (e.g. libGL) are missing.
- `tests/test_dataviewer.py` (tk): most tests need `/dls` data and skip off-site.
- When you add a Qt window, extend `test_other_windows` or add a test that constructs it.

## Qt package layout (`src/mmg_qt_dataviewer/`)

- `cli.py`: `run(*args)` opens TitleWindow for a beamline, DataViewer for a folder, or NexusViewer for a file. It applies the saved theme first. `run_msmapper(*args)` (command `msmapper-qt`) opens the MSMapper window; `msmapper_args` reads scan files (all in one folder), or a folder and scan numbers, and a beamline.
- `config.py`:
  - `C` holds the key names. Also provides `get_config(beamline)`, `save_config` and `BEAMLINE_CONFIG`.
  - **It shares the config file with the tk app** (`temp_dir()/mmg_config_{user}.json`), so new keys must not break tk.
- `style.py`: theming and layout helpers. Use these rather than hand-rolled styling.
  - `THEMES` holds the light/dark colours; `CURRENT` is the active palette. `STYLESHEET` is QSS with `{}` placeholders.
  - `apply_theme(app, theme)` sets Fusion, the palette, the QSS and matplotlib `rcParams`, and restyles open `PlotCanvas` widgets.
  - `icon_files()` generates SVG arrow/check icons in a temp dir. QSS CSS-triangles render as grey blocks, so don't use them.
  - Helpers:
    - `card(*widgets, layout=None, title='')`
    - `form(*rows)`
    - `row(*widgets, stretch=None)`, where `None` inserts a stretch
    - `grid(widgets, columns)`
    - `scrollable(w)`
    - `heading(text, scale)`
    - `fit_to_screen(window, w, h)`, which caps at 92% of the available screen and centres the window
- `common.py`:
  - `get_app(theme)` sets `HighDpiScaleFactorRoundingPolicy.PassThrough` *before* creating the QApplication.
  - `show_window` keeps references in `WINDOWS` and starts the event loop on the first window.
  - `add_menus(window, menus, config)` adds the View › Theme, Config and Help menus.
  - `PlotCanvas` (QFrame, objectName `plot`): a matplotlib canvas with a compact toolbar.
  - Also `button(text, fn, parent, primary)`, `tool_button`, `monospace()`, `NumberedText` (read-only or editable monospace text with line numbers), `run_safely`, `show_error`, the file dialogs, terminal/jupyter launchers and `TextWindow`.
- `scan_list.py`: `ScanList` is the folder → scan tree.
  - Emits `selectionChanged(list)`.
  - Fills metadata incrementally with a QTimer and polls for new files every 5 s.
  - The right-click menu opens other windows.
- `plots.py`:
  - `LinePlot(config, axis_list=False)` has X/Y combos and Options/Fit/Analyse menus. With `axis_list=True` it shows the `y_list` side list, which is the Qt equivalent of tk `NexusMultiAxisPlot._axis_listbox`.
  - `ImagePlot` has the detector combo, a frame slider and Draw ROI.
  - Also `PlotWindow`, `open_plot_window` and `open_image_window`.
- `data_viewer.py`: the main window.
  - The left side holds the Scans card and a DetailsPanel with Details/Console/Notebooks tabs. The right side is a plots splitter.
  - `resizeEvent` puts the plots side by side when width ≥ 1.8 × height and width ≥ 1800.
- The other windows:
  - `nexus_viewer.py`: HDF tree, HdfMap and string tabs, plus evaluate-expression. The **Summary** tab is the config `metadata_string` formatted by `NexusMap.format_hdf`, the same text as the data viewer's Details tab. Both views are `common.NumberedText` (line numbers in the margin). The **Summary**/**Expression** buttons below the text switch to the expression as editable text (`expression_edit`); switching back applies an edit to the config dict (not saved to file) and re-evaluates (`show_summary`). Every tab reads the file only when first opened (`load_tab`, `loaded`), and the `NexusMap` is made on first use (`hdf_map()`), so large files open quickly. The **Plot** tab holds the data viewer's `LinePlot(axis_list=True)` and `ImagePlot`, created (and `plots` imported) on first opening and fed the shared `NexusMap`, which `ImagePlot` adds the config ROIs to. The search box filters the tree tabs and, in the text tabs, highlights matches (theme colour `find`) and selects the first; Enter moves to the next. **Match case** and **Whole word** apply to both, through one pattern (`pattern()`, as Python `regex()` for the trees and `qregex()` for the text tabs); whole word means no word character either side. The path box is editable (Enter loads it), and Open… starts in the current file's folder (else config `current_dir`).
  - `title_window.py`, `file_browser.py`, `multi_scan.py` (`ScanRange`) and `peak_fit.py`.
  - `xmcd/`: the XMCD Visualiser package.
    - `analysis.py` has **no Qt**: processing `Step`s and `apply_chain`, `find_pairs`, `Pair`, `Result` (averages, dichroism, sum rules) and `to_script` / `to_notebook` code generation. Test analysis changes here first.
    - `draw.py` holds plot functions `draw_*(axes, ...)`, so the same plot can be drawn in a pop-out via `common.popout(title, draw)`.
    - `scans.py` (scan browser with preview, pair list), `chain_editor.py`, `grid.py` (pair grid with include checkboxes), `results.py` (Average, Sum rules, Series tabs) and `window.py`.
    - Load XAS files one at a time with `analysis.load_scan`. `Experiment.load_xas` defaults to `match_metadata=True` and silently adds or drops scans.
    - The **DLS loader** checkbox is on by default, which is what real beamline files need. The synthetic files in the tests and `docs/generate_qt_ui_images.py` can't be read that way, so those untick it straight after creating the window, before the scans load.
    - Pairing: **Auto-pair** uses the scans selected in the Scans table, or all loaded scans if fewer than two are selected. **Add selected pair** needs exactly two selected scans. Both are also in the Scans table's right-click menu (`ScanBrowser.pairRequested` / `autoPairRequested`). Keep the tooltips and the hint label in `PairList` accurate if pairing changes, because users found pairing unclear.
    - The detection-mode combo is filled whenever the pairs change (`_update_modes`), not only after every scan has loaded. Real folders such as `/dls/science/groups/das/ExampleData/i10-1/nt42193-1` hold hundreds of scans and take a long time to load.
    - The Pairs grid shows **all conditions** by default, so every pair appears after auto-pair. Picking a condition (temperature and field) in the combo filters the grid and the average. When the included pairs span several conditions, the average is still calculated but the info line and status bar show a ⚠ warning, because pairs at opposite fields cancel. **Refresh plots** (next to Clear) re-runs `window.reprocess()`.
    - The Average tab's top two plots show every scan of each polarisation (not their average). The averages are overlaid in the third plot.
    - Panel widths: the left scroll area's minimum width comes from its contents' `minimumSizeHint()`, and the right card's from the tabs' minimum width. Hard-coded widths clipped buttons at 1280×720 and 1366×768.
  - `msmapper/`: the MSMapper window (Processing › MSMapper), which runs the reciprocal space mapping program msmapper and analyses its volume. It follows mmg_toolbox's `examples/example_msmapper.ipynb` and uses `mmg_toolbox.diffraction.msmapper` for the bean, the i16 file correction and `update_msmapper_nexus`.
    - `analysis.py` has **no Qt**: `Inputs.bean`, `check_scan`, `read_pixel_step`, `load_volume`, `analyse` (peak, cuts, fits, |Q|, 2θ) and `save_analysis`. Test analysis changes here first.
    - Output layouts: Volume_HKL (and the Coords_HKL pixel step) are in `/processed/reciprocal_space` with `h-axis`, `k-axis`, `l-axis`. Volume_Q is in `/processed/q_space` with `x-axis`, `y-axis`, `z-axis`, already in Å⁻¹, which `load_volume` names Qx, Qy, Qz. Volumes that aren't HKL get no hkl → Q conversion, no h, k, l triad and can't be saved with `save_analysis`.
    - Unlike the notebook, Q includes the 2π (`Q = 2π B·hkl`), so |Q| is in Å⁻¹ and 2θ is correct.
    - `q_matrix` returns **(2π·B)ᵀ**, because the code applies it as `hkl @ q_matrix`. Using B itself there is wrong for non-orthogonal cells, though cubic tests still pass. `test_msmapper_analysis` checks a hexagonal cell.
    - `window.py` runs msmapper with `QProcess` (pixel step first, then the volume), so the GUI stays responsive and the log streams in. The beans and log are written next to the output in the processing folder. The executable is remembered in config key `msmapper_path`. The automatic output name comes from config key `msmapper_output` (default `analysis.OUTPUT_FORMAT`, `{scans}`/`{first}`/`{last}`), editable in the Config Editor. `run()` asks (`window.ask`) before creating a missing processing folder or overwriting an output file; tests replace `window.ask`. **View first scan** and **View output** open the first input scan and `output_file()` in the NeXus viewer. The window's `ScanRange` has no All scans button (`all_scans=False`).
    - `draw.py` holds the `draw_*(axes, result)` plot functions, listed in `draw.PLOTS`.
    - Fit options: the Analysis card exposes `mmg_toolbox.fitting.multipeakfit`'s options (peaks, distance, power, model, background, method, initial/fixed parameters as `name=value`, remove peaks). The defaults are `analysis.FIT_OPTIONS`, the model lists come from mmg_toolbox's `PEAK_MODELS`/`BACKGROUND_MODELS`/`METHODS`, and `window.fit_options()` builds the dict. The same options apply to every fit (h, k, l, |Q|, 2θ). The parameter names are `p1_sigma`/`p1_fraction`, not `p1_dsigma` as the multipeakfit docstring says. An exponential background fails on the |Q| fit (overflow), which shows as a ⚠ error.
    - `slices.py` is the **Slices** tab (`SliceViewer`). It shows one image through the volume, in HKL or Q, with the slicing axis, the number of slices summed, colormap, min/max levels (blank is auto) and log scale, plus a slider. The maths is `analysis.volume_slice`/`slice_range`, and the plot is `draw.draw_slice`. Q mode uses each voxel's Cartesian Q from `result.q`, like the Q tab, and names the slicing axes Qx/Qy/Qz. Slices are still planes of constant h/k/l: constant l is constant Qz, but h and k only match Qx and Qy for orthogonal cells, and the title says so. The slider is the **centre** of the summed slices, and its range is clamped so the sum stays inside the volume.
    - `view3d.py` is the **3D** tab: an isosurface drawn with pyqtgraph's `GLViewWidget`, from the **optional `[3d]` extra** (`pyqtgraph`, `PyOpenGL`). It's the only module that imports pyqtgraph, and only inside functions. Without the extra, the tab shows an install hint. The GL widget is created when the tab is first opened, so an OpenGL failure (e.g. `ssh -X`) stays inside the tab. `compute_mesh` needs no GL context and is the part to test. The coordinates come from `analysis.voxel_coordinates`: Cartesian Q via `q_matrix` ((2π·B)ᵀ) for HKL volumes. The **Axes** combo switches HKL volumes between Cartesian Q and h, k, l drawn at right angles (`cartesian` argument, on when `analysis.has_q`). `axes_labels` draws the plot axes with ticks along the lower edges of the bounding box, with each name beside the middle of its axis, as `GLTextItem`s. `hkl_triad` draws coloured h, k, l arrows (`analysis.hkl_directions`) beside the top corner. The **Export** menu saves an image (`view.grabFramebuffer()`; a null image means OpenGL isn't working), the isosurface mesh as shown (OBJ/PLY) and the volume (VTK `.vts`).
    - `export.py` has **no Qt**: `write_obj`, `write_ply` (binary) and `write_vts` (VTK XML structured grid, raw appended binary, first axis fastest, points from `voxel_coordinates` so non-orthogonal cells keep their shape). `read_vts` is for tests. The window's Export › Volume for ParaView also writes `.vts`, without needing OpenGL. Lines use `glOptions='translucent'`, because pyqtgraph's default `'additive'` makes dark lines vanish on the light theme.
    - `test_msmapper_window` runs a fake `msmapper` script that writes a synthetic volume, because the real program is only on `/dls_sw`.
  - `roi_editor.py`: `RoiEditor` dialog, a table of the config ROIs opened by ImagePlot's **ROIs…** button. ROIs have 9 values since mmg_toolbox 0.8 (`config.roi_params` pads old 6-value ones). `ImagePlot.roisChanged` refreshes `LinePlot.update_names`.
  - `editors.py` (Python editor, log viewer), `config_editor.py`, `visits.py` and `processing.py` (script/notebook templates from mmg_toolbox).
  - `jupyter.py`: `open_in_jupyter(parent, path)` opens a notebook or folder in Jupyter and shows a `JupyterWindow` with the server's status, address and log. Also `ask_open_notebook` (after creating a notebook), `open_notebook_file` and `stop_jupyter`.

## Temporary files (`src/mmg_tempdir/`, used by both GUIs and mmg_jupyter)

- **Never write to `tempfile.gettempdir()`, `/tmp` or mmg_toolbox's `TMPDIR` directly.** Use `temp_dir()` for per-user file names (e.g. `mmg_config_{user}.json`), or `temp_dir(name)` for a per-user subfolder `{name}_{user}`.
  - A shared name like `/tmp/mmg_qt_dataviewer_icons` belongs to whoever created it first, and other users then get PermissionError.
  - If the system temp folder isn't writable, files go to `~/.cache/mmg_dataviewer`. Home quotas are small, so only write small files there and overwrite rather than accumulate (`notebook_html` reuses one file; `log_filename` removes the user's Jupyter logs after 30 days).
- Writes that only help the look (e.g. `style.icon_files`) catch OSError so the app still starts.

## Jupyter (`src/mmg_jupyter/`, used by both GUIs)

- No GUI code. `start_or_find(path)` reuses a running server whose root contains `path` (returns a URL), or starts a `JupyterServer` (returns it). The GUIs poll `server.url()` from a timer, then open the browser.
- Servers start with `--no-browser` in their own session, with output in `temp_dir()/mmg_jupyter_{user}_{time}.log`. Never send the output to `DEVNULL`: a missing `notebook` package then failed silently.
- `notebook>=7` is a required dependency.
- `running_servers()` reads the runtime files itself and keeps only servers on this host that answer `/api/status`. The runtime folder is in the shared home directory, so it also holds the user's **JupyterHub** server (e.g. `http://jupyter-<user>:8888/user/<user>/`, root `/`). Its pid can match an unrelated local process, so don't use jupyter_server's `list_running_servers` (which also deletes files whose pid isn't local) or `os.kill`. `stop_servers` uses `POST /api/shutdown`.
- `open_terminal(directory)` and `follow_log_in_terminal(log)` try gnome-terminal, konsole, xfce4-terminal and xterm, and raise `JupyterError` if none is found.
- Tests: `tests/test_jupyter.py` starts and stops a real server, with `JUPYTER_RUNTIME_DIR` set to a temporary folder so the user's own servers aren't found or stopped.

## Qt conventions and gotchas

- **Keep the code simple.** Prefer the helpers in `style.py`/`common.py`, keyword-argument widget construction (`QLineEdit(placeholderText=...)`) and small classes. Copy behaviour from the tk widgets rather than inventing new features.
- Never call `matplotlib.use('QtAgg')`, because it raises ImportError when headless. Import `FigureCanvasQTAgg` directly.
- Don't hard-code plot colours like black. Use `CURRENT['text']` or `CURRENT['muted']` so dark mode works.
- Don't give toolbars `background: transparent` in QSS. matplotlib's icon engine then thinks it is in dark mode and draws invisible icons.
- `widget.isVisible()` is False until the window is shown, so keep your own flag (e.g. `self.axis_list`). Use `setHidden()` only after a widget has a parent. Showing a parentless widget opens a separate window.
- The y-axis names are `map.scannables` plus `config.roi_signal_names(config)` (`{roi}_total`, `_max`, `_min`, `_mean`, `_bkg`, `_rmbkg`, as in tk) for config ROIs only. Don't list every hdfmap `*_total` name.
- A word-wrapped `QLabel` isn't counted properly in its layout's minimum height, so a panel squeezed to its minimum (e.g. inside a `QSplitter`) lets widgets overlap. Set the minimum from the wrapped height in `resizeEvent`: `self.setMinimumHeight(self.layout().minimumHeightForWidth(self.width()))`, as `xmcd.scans.PairList` does.
- Check layouts at small and large sizes, from 1280×720 and 1366×768 up to 2560×1440 and 3440×1440, in light and dark themes.

## tk package layout (`src/mmg_tk_dataviewer/`)

- `apps/` holds the top-level windows. `widgets/` holds reusable frames (`nexus_plot.py`, `folder_treeview.py`, `multi_scan_analysis.py`…). `misc/` holds config, styles, jupyter, logging and screen size. `xmcd_visualiser/` is the XMCD app.
- Import tk modules locally (`mmg_tk_dataviewer...`), **not** from `mmg_toolbox.tkguis`.
- `docs/windows.md` describes every tk window, and `docs/generate_ui_images.py` generates its images.

## Git / GitHub

- Repo: `DiamondLightSource/mmg_dataviewer` (formerly `mmg_tk_dataviewer`), default branch `main`. Work on `claude/<topic>` branches and open PRs with `gh`.
- **Versions come from git tags** (setuptools-scm, `dynamic = ["version"]`). Don't add a `version` to `pyproject.toml`. To release, push a tag such as `v0.2.5`; `.github/workflows/pypi-publish.yml` builds it and publishes to PyPI. Untagged builds get versions like `0.2.5.dev3+g1a2b3c4`, and editable installs keep the version from install time until reinstalled.
- `docs/qt_screenshots/` is a local scratch folder of screenshots. Don't commit it.
- Inside claude-sandbox, push with plain `git push`. If auth fails, ask the user to run `claude-sandbox gh-auth` in the outer shell. The token needs Contents read/write.
