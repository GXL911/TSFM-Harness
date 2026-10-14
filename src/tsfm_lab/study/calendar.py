"""Stable float64 cyclic calendar values for the persisted study v1 contract.

These finite tables preserve the original NumPy 2.3.5 Linux study values.
Platform libm/SIMD differences must not change lawful request fingerprints.
Values were checked against every retained ordinary ETT request and the
sin/cos definitions; calendar inputs are timestamps, never observed targets.
New encodings need a new explicit recipe rather than changing these bytes.
"""

import numpy as np


CYCLIC_CALENDAR_V1 = {
    "hour": (
        (0.0, 1.0),
        (0.25881904510252074, 0.9659258262890683),
        (0.49999999999999994, 0.8660254037844387),
        (0.7071067811865475, 0.7071067811865476),
        (0.8660254037844386, 0.5000000000000001),
        (0.9659258262890683, 0.25881904510252074),
        (1.0, 6.123233995736766e-17),
        (0.9659258262890683, -0.25881904510252063),
        (0.8660254037844387, -0.4999999999999998),
        (0.7071067811865476, -0.7071067811865475),
        (0.49999999999999994, -0.8660254037844387),
        (0.258819045102521, -0.9659258262890682),
        (1.2246467991473532e-16, -1.0),
        (-0.2588190451025208, -0.9659258262890683),
        (-0.4999999999999997, -0.8660254037844388),
        (-0.7071067811865471, -0.7071067811865479),
        (-0.8660254037844384, -0.5000000000000004),
        (-0.9659258262890683, -0.25881904510252063),
        (-1.0, -1.8369701987210297e-16),
        (-0.9659258262890684, 0.2588190451025203),
        (-0.8660254037844386, 0.5000000000000001),
        (-0.7071067811865477, 0.7071067811865474),
        (-0.5000000000000004, 0.8660254037844384),
        (-0.25881904510252157, 0.9659258262890681),
    ),
    "weekday": (
        (0.0, 1.0),
        (0.7818314824680298, 0.6234898018587336),
        (0.9749279121818236, -0.22252093395631434),
        (0.43388373911755823, -0.900968867902419),
        (-0.433883739117558, -0.9009688679024191),
        (-0.9749279121818236, -0.2225209339563146),
        (-0.7818314824680299, 0.6234898018587334),
    ),
}


def cyclic_calendar_v1(component, values):
    """Return the frozen sin/cos pair for each hour or weekday index."""
    return np.asarray(CYCLIC_CALENDAR_V1[component], dtype=np.float64)[values]
