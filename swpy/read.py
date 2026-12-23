"""Read downloaded SWPy data into memory.

- read_csv: a table exported by Client.csv() -> pandas DataFrame
- read_fits: a FITS file (.fits, .fts, also gzipped) -> (array, header)
- read_image: a jpg / png / jp2 browse image -> numpy array

Requires the optional dependencies: pip install "swpy[data]".
"""


def read_csv(path, time_column=None):
    """Read a table CSV (as written by Client.csv) into a DataFrame.

    Args:
        path: CSV file path (or any file-like object).
        time_column: Name of the table's time column (see
            Client.datasets()["tables"]); it is parsed as UTC datetimes and
            becomes the index. None keeps the default integer index.

    Returns:
        pandas.DataFrame.
    """
    import pandas as pd

    frame = pd.read_csv(path)
    if time_column:
        frame[time_column] = pd.to_datetime(frame[time_column], utc=True, format="ISO8601")
        frame = frame.set_index(time_column)
    return frame


def read_fits(path, hdu=None):
    """Read the image of a FITS file and its header.

    Args:
        path: FITS file path (.fits, .fts, .fit, optionally .gz).
        hdu: HDU index to read. None takes the first HDU that holds data
            (compressed files keep the image in HDU 1, not the primary).

    Returns:
        (data, header): a numpy array (rows = y, columns = x, pixel [0, 0]
        at the bottom left when shown with origin="lower") and an
        astropy.io.fits.Header.
    """
    from astropy.io import fits

    with fits.open(path) as hdus:
        if hdu is None:
            hdu = next(i for i, h in enumerate(hdus) if h.data is not None)
        return hdus[hdu].data.copy(), hdus[hdu].header.copy()


def read_image(path):
    """Read a browse image (jpg, png, jp2) as a numpy array.

    Returns:
        Array of shape (rows, columns) for greyscale or (rows, columns, 3/4)
        for colour images; row 0 is the top of the picture.
    """
    import numpy as np
    from PIL import Image

    with Image.open(path) as image:
        return np.asarray(image)
