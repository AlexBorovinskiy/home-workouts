"""Synthetic calibration board only. No files, meshes or motion from c07s."""
from dataclasses import dataclass
from itertools import product
from math import cos, radians, sin, sqrt


@dataclass(frozen=True)
class View:
    name: str
    right_xz: tuple
    scale: float = 2.0          # px/mm
    size: tuple = (320, 224)


@dataclass(frozen=True)
class Clip:
    space: tuple
    views: tuple
    frames: tuple               # (seconds, 160 column-major local-to-world matrices)
    slots: tuple                # (stable ID, tuple of convex solids)


SPACE = ('mm', '+X right', '+Y up', '+Z toward front observer', 'column-major')
VIEWS = (View('front', (1, 0)), View('oblique', (sqrt(.5), -sqrt(.5))), View('side', (0, -1)))
PHASES = ((0, 0), (1, .5), (2, 1), (2.25, 1), (2.5, 1), (3.5, .5), (4.5, 0))
# Trusted fixture annotations: slot and disk radius in mm. Each witness is
# the midpoint of the +X face diagonal (corners 4 and 7) of its first solid.
REGIONS = {'pin': (159, 2.0), 'rim': (15, 1.5)}
CASES = ('unchanged', 'hidden_shift', 'lost_tab', 'swapped_axes')


def box(center, size):
    return tuple(tuple(c + s*d/2 for c, s, d in zip(center, signs, size, strict=True))
                 for signs in product((-1, 1), repeat=3))


def matrix(slot, phase):
    # The pin sits inside plate 0. All motion below is invented for this test.
    row, col = divmod(0 if slot == 159 else slot, 16)
    a = radians(12 * phase)
    c, s = cos(a), sin(a)
    return (c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, (col-7.5)*8, (4.5-row)*8-5*phase, 0, 1)


def fixture(case='unchanged'):
    if case not in CASES:
        raise ValueError('unknown synthetic case')
    plate = box((0, 0, 0), (6, 6, 8))
    solids = [(plate,) for _ in range(159)]
    if case != 'lost_tab':
        solids[15] += (box((3.5, .5, .5), (1, 1, 1)),)
    solids.append((box((0, 0, 1 if case == 'hidden_shift' else -1), (2, 2, 2)),))
    space = SPACE
    if case == 'swapped_axes':
        space = ('mm', '+X right', '+Z up', '+Y toward front observer', 'column-major')
        solids = [tuple(tuple((x, z, y) for x, y, z in body) for body in group) for group in solids]
    frames = tuple((t, tuple(matrix(i, phase) for i in range(160))) for t, phase in PHASES)
    return Clip(space, VIEWS, frames, tuple(enumerate(solids)))
