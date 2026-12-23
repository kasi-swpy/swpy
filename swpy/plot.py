"""Quick-look plots to check loaded data (matplotlib).

- timeseries: columns of a DataFrame against its time index
- image: a 2-D array (FITS) or a browse image

Both draw on a given matplotlib Axes (or a new figure) and return the Axes,
so the plot can be adjusted or saved with the usual matplotlib calls.
Requires the optional dependencies: pip install "swpy[data]".
"""

import matplotlib.pyplot as plt
import numpy as np


def timeseries(frame, columns=None, logy=False, ax=None):
    """Plot numeric columns of a DataFrame against its (time) index.

    Args:
        frame: DataFrame, e.g. from Client.table() or read_csv().
        columns: Column names to draw (default: every numeric column).
        logy: Logarithmic y axis (e.g. GOES X-ray flux, proton flux).
        ax: matplotlib Axes to draw on; default a new figure.

    Returns:
        The matplotlib Axes.
    """
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 4))
    if columns is None:
        columns = frame.select_dtypes("number").columns
    for column in columns:
        ax.plot(frame.index, frame[column], label=column, linewidth=1)
    if logy:
        ax.set_yscale("log")
    ax.set_xlabel(frame.index.name or "")
    ax.legend()
    ax.grid(alpha=0.3)
    return ax


def image(data, origin="upper", percentiles=(1, 99.5), cmap="gray", ax=None):
    """Show an image array.

    Args:
        data: 2-D array (e.g. from read_fits) or an RGB(A) array (read_image).
        origin: "upper" for browse images (row 0 at the top), "lower" for
            FITS data (pixel [0, 0] at the bottom left).
        percentiles: For 2-D data, the low/high percentiles mapped to the
            ends of the colour scale, so a few extreme pixels do not wash
            out the picture. Ignored for RGB images.
        cmap: Colour map for 2-D data.
        ax: matplotlib Axes to draw on; default a new figure.

    Returns:
        The matplotlib Axes.
    """
    if ax is None:
        _, ax = plt.subplots(figsize=(6, 6))
    if data.ndim == 2:
        vmin, vmax = np.nanpercentile(data, percentiles)
        shown = ax.imshow(data, origin=origin, cmap=cmap, vmin=vmin, vmax=vmax)
        ax.figure.colorbar(shown, ax=ax, shrink=0.8)
    else:
        ax.imshow(data, origin=origin)
    return ax
