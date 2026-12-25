"""Schnelle 3D-Ansicht: Verkleinern des Höhenbilds."""

import numpy as np

from openmill.ui.view3d import downsample


def test_downsample_keeps_deepest_value() -> None:
    z = np.zeros((10, 10))
    z[3, 4] = -12.0
    small = downsample(z, 5)
    assert small.shape == (5, 5)
    assert small.min() == -12.0
