"""
3D isosurface of the msmapper volume, drawn with pyqtgraph's OpenGL widgets

pyqtgraph and PyOpenGL are optional (pip install 'mmg-tk-dataviewer[3d]'), so this is the only module that imports
them, and only inside functions. compute_mesh needs no OpenGL context, so it can be tested headless.
"""
import importlib.util
import itertools
import os

import numpy as np
from PySide6 import QtWidgets
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QVector3D
from matplotlib.ticker import MaxNLocator

from ..common import show_window, tool_button, run_safely
from ..style import CURRENT, row, fit_to_screen
from . import analysis as a, export

INSTALL_HINT = "The 3D view needs the optional pyqtgraph extra:\n    pip install 'mmg-tk-dataviewer[3d]'"
GL_HINT = ('OpenGL could not be started. Over ssh -X try NoMachine or FastX instead, '
           'or start the viewer with LIBGL_ALWAYS_SOFTWARE=1')
TRIAD = ['#dc2626', '#16a34a', '#7c3aed']  # h, k, l
SURFACE = '#3b82f6'  # isosurface colour, visible on light and dark backgrounds
PEAK = '#dc2626'


def available() -> bool:
    """True if the optional 3D packages are installed"""
    return all(importlib.util.find_spec(name) is not None for name in ('pyqtgraph', 'OpenGL'))


def compute_mesh(result: a.Analysis, level: float, step: int = 1,
                 cartesian: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Isosurface (marching cubes) of the volume at an intensity level: vertices in coordinates, triangle faces"""
    from pyqtgraph import isosurface
    data = np.asarray(result.volume.volume[::step, ::step, ::step], dtype=np.float32)
    verts, faces = isosurface(data, level)
    if len(faces) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=int)
    return a.voxel_coordinates(result.volume, np.asarray(verts) * step, cartesian), np.asarray(faces)


def volume_edges(volume: a.Volume, cartesian: bool = True) -> np.ndarray:
    """Pairs of points along the 12 edges of the volume, in coordinates (a parallelepiped for non-cubic cells)"""
    ends = [(0, len(axis) - 1) for axis in volume.axes]
    corners = list(itertools.product(*ends))
    pairs = [(c1, c2) for c1, c2 in itertools.combinations(corners, 2)
             if sum(i != j for i, j in zip(c1, c2)) == 1]
    return a.voxel_coordinates(volume, np.array(pairs).reshape(-1, 3), cartesian)


def axes_labels(volume: a.Volume, cartesian: bool = True) -> tuple[np.ndarray, list[tuple[np.ndarray, str]]]:
    """
    Cartesian axes along the lower edges of the bounding box of the volume, in coordinates:
    pairs of points for the axis lines and tick marks, and (position, text) labels for the tick values,
    with each axis name next to the middle of its axis
    """
    names, unit = a.coordinate_names(volume, cartesian)
    corners = volume_edges(volume, cartesian)
    lo, hi = corners.min(axis=0), corners.max(axis=0)
    size = float(np.max(hi - lo)) or 1.
    tick = 0.02 * size
    lines, labels = [], []
    for n, name in enumerate(names):
        direction = np.eye(3)[n]
        side = -np.eye(3)[(n + 1) % 3] * tick  # ticks and labels point away from the box
        lines += [lo, lo + direction * (hi[n] - lo[n])]
        for value in MaxNLocator(4).tick_values(lo[n], hi[n]):
            if not lo[n] <= value <= hi[n]:
                continue
            point = lo + direction * (value - lo[n])
            lines += [point, point + side]
            labels.append((point + 3 * side, f"{value:.3g}"))
        middle = lo + direction * (hi[n] - lo[n]) / 2
        labels.append((middle + 8 * side, f"{name} ({unit})"))
    return np.array(lines).reshape(-1, 3), labels


def hkl_triad(volume: a.Volume, cartesian: bool = True) -> tuple[np.ndarray, list[tuple[np.ndarray, str]]] | None:
    """
    Arrows showing the directions of the h, k and l axes, beside the top corner of the volume's bounding box:
    pairs of points for the lines (shaft and two barbs of each arrow), and (position, name) labels at the tips.
    None if the volume isn't in HKL.
    """
    directions = a.hkl_directions(volume, cartesian)
    if directions is None:
        return None
    corners = volume_edges(volume, cartesian)
    lo, hi = corners.min(axis=0), corners.max(axis=0)
    length = 0.2 * (float(np.max(hi - lo)) or 1.)
    origin = hi + 0.1 * length
    lines, labels = [], []
    for direction, name in zip(directions, 'hkl'):
        tip = origin + length * direction
        across = np.cross(direction, np.eye(3)[np.argmin(np.abs(direction))])  # perpendicular, for the barbs
        across /= np.linalg.norm(across)
        lines += [origin, tip]
        for sign in (1, -1):
            lines += [tip, tip - 0.2 * length * direction + sign * 0.1 * length * across]
        labels.append((tip + 0.15 * length * direction, name))
    return np.array(lines).reshape(-1, 3), labels


def rgba(colour: str, alpha: float = 1.) -> tuple[float, float, float, float]:
    c = QColor(colour)
    return c.redF(), c.greenF(), c.blueF(), alpha


class Isosurface3D(QtWidgets.QWidget):
    """
    Rotatable isosurface of the volume, with the volume's edges, labelled axes, the h, k, l directions and the peak,
    and coordinates/level/step/opacity controls
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        import pyqtgraph.opengl as gl
        self.result: a.Analysis | None = None
        self.mesh_data: tuple[np.ndarray, np.ndarray] = (np.zeros((0, 3)), np.zeros((0, 3), dtype=int))
        self.coords = QtWidgets.QComboBox(
            toolTip='Q: Cartesian Q, showing the true shape of non-orthogonal cells.\n'
                    'hkl: the h, k, l axes drawn at right angles. Needs a unit cell in the file.')
        self.coords.addItem('Q (Å⁻¹)', True)
        self.coords.addItem('hkl (r.l.u.)', False)
        self.levels = QtWidgets.QComboBox(
            toolTip='Intensity of the surface: fractions of the maximum, as marked on the Histogram tab')
        self.step = QtWidgets.QSpinBox(
            minimum=1, maximum=50, suffix=' voxels',
            toolTip='Use every n-th voxel: larger is quicker, smaller shows more detail')
        self.opacity = QtWidgets.QSlider(Qt.Horizontal, minimum=10, maximum=100, value=100, maximumWidth=120,
                                         toolTip='Opacity of the surface')
        self.view = gl.GLViewWidget()
        self.mesh = gl.GLMeshItem(smooth=True, shader='shaded', color=rgba(SURFACE), glOptions='opaque')
        self.edges = gl.GLLinePlotItem(mode='lines', color=rgba(CURRENT['muted']), antialias=True,
                                        glOptions='translucent')
        self.peak = gl.GLScatterPlotItem(color=rgba(PEAK), size=10)
        self.axes = gl.GLLinePlotItem(mode='lines', color=rgba(CURRENT['text']), antialias=True,
                                       glOptions='translucent')
        self.triad = gl.GLLinePlotItem(mode='lines', width=2, antialias=True, glOptions='translucent')
        self.labels: list[tuple[gl.GLTextItem, str | None]] = []  # text, colour (None for the theme's text)
        for item in (self.mesh, self.edges, self.axes, self.triad, self.peak):
            self.view.addItem(item)
        self.info = QtWidgets.QLabel(objectName='muted', wordWrap=True,
                                     textInteractionFlags=Qt.TextSelectableByMouse)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row(
            QtWidgets.QLabel('Axes'), self.coords, QtWidgets.QLabel('Level'), self.levels,
            QtWidgets.QLabel('Step'), self.step,
            QtWidgets.QLabel('Opacity'), self.opacity, None,
            tool_button('Reset view', self.reset_view, 'Centre the view on the volume'),
            self.export_button(),
            tool_button('Pop out', self.popout, 'Open in a larger window'),
        ))
        layout.addWidget(self.view, 1)
        layout.addWidget(self.info)

        self.coords.currentIndexChanged.connect(self.redraw)
        self.levels.currentIndexChanged.connect(self.update_mesh)
        self.step.valueChanged.connect(self.update_mesh)
        self.opacity.valueChanged.connect(self.update_style)
        QTimer.singleShot(1000, self.check_gl)

    def check_gl(self):
        """QOpenGLWidget doesn't raise if OpenGL fails, it just stays blank, so say so"""
        if self.view.isVisible() and not self.view.isValid():
            self.info.setText(GL_HINT)

    @property
    def cartesian(self) -> bool:
        return bool(self.coords.currentData())

    def set_result(self, result: a.Analysis, level: int | None = None, step: int | None = None,
                   cartesian: bool | None = None):
        """Show the isosurface of a new analysis, at a level index of iso_levels, a voxel step and coordinates"""
        self.result = result
        levels = a.iso_levels(result)
        for widget in (self.coords, self.levels, self.step):
            widget.blockSignals(True)
        has_q = a.has_q(result.volume)
        self.coords.setEnabled(has_q)
        if not has_q:
            self.coords.setCurrentIndex(1 if result.volume.is_hkl else 0)
        elif cartesian is not None:
            self.coords.setCurrentIndex(0 if cartesian else 1)
        self.levels.clear()
        for name, value in levels:
            self.levels.addItem(f"{name} ({value:.3g})", value)
        names = [name for name, _ in levels]
        default = names.index('0.01×max') if '0.01×max' in names else 0
        self.levels.setCurrentIndex(default if level is None else level)
        self.step.setValue(step or a.default_step(result.volume.volume.shape))
        for widget in (self.coords, self.levels, self.step):
            widget.blockSignals(False)
        self.redraw()

    def redraw(self):
        """Draw everything in the chosen coordinates"""
        if self.result is None:
            return
        volume = self.result.volume
        self.edges.setData(pos=volume_edges(volume, self.cartesian))
        self.set_labels()
        self.peak.setData(pos=a.voxel_coordinates(volume, [self.result.max_index], self.cartesian))
        self.peak.setVisible(self.result.is_peak)
        self.update_mesh()
        self.reset_view()

    def set_labels(self):
        """Axes with tick values and names along the lower edges of the bounding box, and the h, k, l triad"""
        import pyqtgraph.opengl as gl
        for label, _ in self.labels:
            self.view.removeItem(label)
        lines, labels = axes_labels(self.result.volume, self.cartesian)
        self.axes.setData(pos=lines)
        texts = [(pos, text, None) for pos, text in labels]
        triad = hkl_triad(self.result.volume, self.cartesian)
        self.triad.setVisible(triad is not None)
        if triad is not None:
            lines, names = triad
            colours = np.repeat([rgba(c) for c in TRIAD], len(lines) // 3, axis=0)  # 6 points per arrow
            self.triad.setData(pos=lines, color=colours)
            texts += [(pos, text, colour) for (pos, text), colour in zip(names, TRIAD)]
        font = QFont(self.font().family(), 9)
        self.labels = [(gl.GLTextItem(pos=pos, text=text, font=font), colour) for pos, text, colour in texts]
        for label, _ in self.labels:
            self.view.addItem(label)

    def update_mesh(self):
        if self.result is None or self.levels.currentData() is None:
            return
        import pyqtgraph.opengl as gl
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            verts, faces = compute_mesh(self.result, self.levels.currentData(), self.step.value(), self.cartesian)
            self.mesh_data = (verts, faces)
            if len(faces):
                self.mesh.setMeshData(meshdata=gl.MeshData(vertexes=verts, faces=faces))
            self.mesh.setVisible(len(faces) > 0)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        lo, hi = np.min(self.edges.pos, axis=0), np.max(self.edges.pos, axis=0)
        ranges = ', '.join(f"[{i:.3g}, {j:.3g}]" for i, j in zip(lo, hi))
        label = a.coordinate_label(self.result.volume, self.cartesian)
        self.info.setText(f"{label}: {ranges}. {len(faces):,} triangles. "
                          'Drag to rotate, scroll to zoom, middle-drag or Ctrl+drag to pan.')
        self.update_style()

    def update_style(self):
        alpha = self.opacity.value() / 100
        self.mesh.setColor(rgba(SURFACE, alpha))
        self.mesh.setGLOptions('opaque' if alpha == 1 else 'translucent')
        self.edges.setData(color=rgba(CURRENT['muted']))
        self.axes.setData(color=rgba(CURRENT['text']))
        for label, colour in self.labels:
            label.setData(color=QColor(colour or CURRENT['text']))
        self.view.setBackgroundColor(CURRENT['base'])

    def reset_view(self):
        if self.result is None:
            return
        pos = np.vstack([self.edges.pos] + ([self.triad.pos] if self.triad.visible() else []))
        centre = (pos.min(axis=0) + pos.max(axis=0)) / 2
        size = float(np.linalg.norm(pos.max(axis=0) - pos.min(axis=0))) or 1.
        self.view.setCameraPosition(pos=QVector3D(*centre), distance=1.5 * size, elevation=20, azimuth=-60)

    def export_button(self) -> QtWidgets.QToolButton:
        menu = QtWidgets.QMenu(self)
        for name, fn in (('Image (PNG, JPEG, TIFF)…', self.save_image),
                         ('Isosurface mesh (OBJ, PLY)…', self.save_mesh),
                         ('Volume (VTK .vts)…', self.save_volume)):
            menu.addAction(name).triggered.connect(lambda *_, fn=fn: run_safely(self, fn))
        return QtWidgets.QToolButton(
            text='Export', menu=menu, popupMode=QtWidgets.QToolButton.InstantPopup,
            toolTip='Save the view as an image, the isosurface as a mesh for ParaView, Blender or MeshLab, '
                    'or the whole volume for ParaView')

    def _save_name(self, title: str, suffix: str, file_filter: str) -> str:
        default = os.path.splitext(self.result.volume.filename)[0] + suffix
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(self, title, default, file_filter)
        return filename

    def comment(self) -> str:
        """Where an exported mesh came from, written into the file"""
        return (f"msmapper isosurface of {self.result.volume.filename}\n"
                f"level {self.levels.currentText()}, step {self.step.value()}, "
                f"coordinates {a.coordinate_label(self.result.volume, self.cartesian)}")

    def save_mesh(self, filename: str = ''):
        """Save the isosurface as shown (level, step and coordinates) as OBJ or PLY, from the file extension"""
        if self.result is None:
            raise ValueError('Run msmapper or load a result first')
        verts, faces = self.mesh_data
        if len(faces) == 0:
            raise ValueError('There is no isosurface at this level: choose another level')
        filename = filename or self._save_name('Save isosurface mesh', '_isosurface.obj', export.MESH_FILTER)
        if not filename:
            return
        export.write_mesh(filename, verts, faces, self.comment())
        self.info.setText(f"{len(faces):,} triangles saved to {filename}")
        return filename

    def save_volume(self, filename: str = ''):
        """Save the whole volume as a VTK structured grid, in the coordinates shown"""
        if self.result is None:
            raise ValueError('Run msmapper or load a result first')
        filename = filename or self._save_name('Save volume', '.vts', export.VOLUME_FILTER)
        if not filename:
            return
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            export.write_vts(filename, self.result.volume, self.cartesian)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.info.setText(f"Volume saved to {filename}")
        return filename

    def save_image(self, filename: str = ''):
        """Save the 3D view as an image, at the widget's size (PNG, JPEG, TIFF or BMP from the file extension)"""
        if self.result is None:
            raise ValueError('Run msmapper or load a result first')
        filename = filename or self._save_name(
            'Save image', '_isosurface.png', 'PNG (*.png);;JPEG (*.jpg *.jpeg);;TIFF (*.tif *.tiff);;BMP (*.bmp)')
        if not filename:
            return
        image = self.view.grabFramebuffer()
        if image.isNull():
            raise RuntimeError(f"The 3D view could not be read: OpenGL isn't working.\n{GL_HINT}")
        if not image.save(filename):
            raise OSError(f"Could not save the image to {filename}")
        self.info.setText(f"Image saved to {filename}")
        return filename

    def popout(self):
        if self.result is None:
            return
        window = QtWidgets.QMainWindow()
        window.setWindowTitle('MSMapper 3D')
        view = Isosurface3D(window)
        window.setCentralWidget(view)
        view.opacity.setValue(self.opacity.value())
        view.set_result(self.result, self.levels.currentIndex(), self.step.value(), self.cartesian)
        fit_to_screen(window, 1100, 750)
        show_window(window)
