"""
Export the msmapper volume and its isosurface for other programs (no Qt):
    write_obj, write_ply - the isosurface mesh, for ParaView, Blender or MeshLab
    write_vts - the whole volume as a VTK structured grid, for ParaView
"""
import numpy as np

from . import analysis as a

MESH_FILTER = 'Wavefront OBJ (*.obj);;Stanford PLY (*.ply)'
VOLUME_FILTER = 'VTK structured grid (*.vts)'


def write_obj(filename: str, verts: np.ndarray, faces: np.ndarray, comment: str = ''):
    """Write a triangle mesh as a Wavefront OBJ text file"""
    with open(filename, 'w') as f:
        for line in comment.splitlines():
            f.write(f"# {line}\n")
        np.savetxt(f, np.asarray(verts, dtype=float), fmt='v %.6g %.6g %.6g')
        np.savetxt(f, np.asarray(faces, dtype=int) + 1, fmt='f %d %d %d')  # OBJ counts from 1


def write_ply(filename: str, verts: np.ndarray, faces: np.ndarray, comment: str = ''):
    """Write a triangle mesh as a binary Stanford PLY file"""
    verts = np.asarray(verts, dtype='<f4').reshape(-1, 3)
    faces = np.asarray(faces).reshape(-1, 3)
    triangles = np.empty(len(faces), dtype=[('n', 'u1'), ('index', '<i4', (3,))])
    triangles['n'] = 3
    triangles['index'] = faces
    comments = ''.join(f"comment {line}\n" for line in comment.splitlines())
    header = (f"ply\nformat binary_little_endian 1.0\n{comments}"
              f"element vertex {len(verts)}\nproperty float x\nproperty float y\nproperty float z\n"
              f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n")
    with open(filename, 'wb') as f:
        f.write(header.encode())
        f.write(verts.tobytes())
        f.write(triangles.tobytes())


def write_mesh(filename: str, verts: np.ndarray, faces: np.ndarray, comment: str = ''):
    """Write a triangle mesh as OBJ or PLY, from the file extension"""
    if filename.lower().endswith('.ply'):
        write_ply(filename, verts, faces, comment)
    elif filename.lower().endswith('.obj'):
        write_obj(filename, verts, faces, comment)
    else:
        raise ValueError(f"Mesh files must end in .obj or .ply: {filename}")


def grid_points(volume: a.Volume, cartesian: bool = True) -> np.ndarray:
    """Coordinates of every voxel (N×3, float32), in VTK order: the first axis changes fastest"""
    axes = [np.asarray(axis, dtype=float) for axis in volume.axes]
    shapes = [(-1, 1, 1), (1, -1, 1), (1, 1, -1)]
    grids = [axis.reshape(shape) for axis, shape in zip(axes, shapes)]
    matrix = a.q_matrix(volume) if cartesian and a.has_q(volume) else np.eye(3)
    points = np.empty((volume.volume.size, 3), dtype='<f4')
    for i in range(3):  # one coordinate at a time, to save memory on large volumes
        coordinate = sum(grid * matrix[n, i] for n, grid in enumerate(grids))
        points[:, i] = np.broadcast_to(coordinate, volume.volume.shape).ravel(order='F')
    return points


def write_vts(filename: str, volume: a.Volume, cartesian: bool = True):
    """
    Write the volume as a VTK XML structured grid (.vts) for ParaView, with binary appended data.
    The points are in the coordinates of voxel_coordinates: Cartesian Q (Å⁻¹) if cartesian and there's a unit cell,
    so non-orthogonal cells keep their shape, otherwise h, k, l (or the Volume_Q axes).
    """
    n0, n1, n2 = volume.volume.shape
    extent = f"0 {n0 - 1} 0 {n1 - 1} 0 {n2 - 1}"
    names, unit = a.coordinate_names(volume, cartesian)
    intensity = np.asarray(volume.volume, dtype='<f4').ravel(order='F')
    points = grid_points(volume, cartesian)
    header = (
        '<?xml version="1.0"?>\n'
        '<VTKFile type="StructuredGrid" version="1.0" byte_order="LittleEndian" header_type="UInt64">\n'
        f'  <!-- {volume.filename}: points are {", ".join(names)} ({unit}) -->\n'
        f'  <StructuredGrid WholeExtent="{extent}">\n'
        f'    <Piece Extent="{extent}">\n'
        '      <PointData Scalars="intensity">\n'
        '        <DataArray type="Float32" Name="intensity" format="appended" offset="0"/>\n'
        '      </PointData>\n'
        '      <Points>\n'
        f'        <DataArray type="Float32" NumberOfComponents="3" format="appended" offset="{8 + intensity.nbytes}"/>\n'
        '      </Points>\n'
        '    </Piece>\n'
        '  </StructuredGrid>\n'
        '  <AppendedData encoding="raw">\n   _'
    )
    with open(filename, 'wb') as f:
        f.write(header.encode())
        for array in (intensity, points):  # each array is its size in bytes, then the data
            f.write(np.uint64(array.nbytes).astype('<u8').tobytes())
            f.write(array.tobytes())
        f.write(b'\n  </AppendedData>\n</VTKFile>\n')


def read_vts(filename: str) -> tuple[np.ndarray, np.ndarray, tuple[int, int, int]]:
    """Read back a file from write_vts: intensity (N), points (N×3) and the grid shape, for testing"""
    with open(filename, 'rb') as f:
        data = f.read()
    start = data.index(b'<AppendedData encoding="raw">')
    start = data.index(b'_', start) + 1
    extent = data[data.index(b'WholeExtent="') + 13:].split(b'"')[0].split()
    shape = tuple(int(extent[i]) + 1 for i in (1, 3, 5))
    arrays = []
    for _ in range(2):
        size = int(np.frombuffer(data[start:start + 8], dtype='<u8')[0])
        arrays.append(np.frombuffer(data[start + 8:start + 8 + size], dtype='<f4'))
        start += 8 + size
    return arrays[0], arrays[1].reshape(-1, 3), shape
