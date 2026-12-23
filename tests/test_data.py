"""Tests for loading, reading and plotting (no server needed: HTTP is mocked)."""

from unittest import mock

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
from astropy.io import fits
from PIL import Image

from swpy import Client, read_csv, read_fits, read_image
from swpy import plot

CSV = ("datetime,satellite,flux_long\n"
       "2026-10-17T00:00:00+00:00,19,1.5e-06\n"
       "2026-10-17T00:01:00+00:00,19,2.0e-06\n")
DATASETS = {"files": [], "tables": [{"table": "rt_goes_xray", "time_column": "datetime",
                                     "columns": ["datetime", "satellite", "flux_long"]}]}


def _client(csv_text=CSV):
    """A Client whose HTTP calls return DATASETS and csv_text."""
    client = Client(server="http://test")
    response = mock.Mock(ok=True, text=csv_text)
    client.session.get = mock.Mock(return_value=response)
    client._get = mock.Mock(return_value=DATASETS)
    return client


def test_read_csv_parses_utc_time_index(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text(CSV)
    frame = read_csv(path, "datetime")
    assert frame.index.name == "datetime"
    assert str(frame.index.tz) == "UTC"
    assert frame.index[1] == pd.Timestamp("2026-10-17T00:01", tz="UTC")
    assert frame["flux_long"].tolist() == [1.5e-06, 2.0e-06]


def test_read_csv_date_column_and_no_index(tmp_path):
    path = tmp_path / "d.csv"
    path.write_text("date,kp\n2026-10-17,3\n")
    assert read_csv(path, "date").index[0] == pd.Timestamp("2026-10-17", tz="UTC")
    assert read_csv(path).index.tolist() == [0]


def test_table_matches_saved_csv(tmp_path):
    client = _client()
    frame = client.table("rt_goes_xray", "2026-10-17", "2026-10-18", columns=["datetime", "flux_long"])
    url = client.session.get.call_args.args[0]
    params = client.session.get.call_args.kwargs["params"]
    assert url == "http://test/api/v1/tables/rt_goes_xray/csv"
    assert params["columns"] == "datetime,flux_long" and params["agg"] is None
    path = tmp_path / "saved.csv"
    path.write_text(CSV)
    pd.testing.assert_frame_equal(frame, read_csv(path, "datetime"))


def test_table_adds_missing_time_column():
    client = _client()
    client.table("rt_goes_xray", columns=["flux_long"])
    assert client.session.get.call_args.kwargs["params"]["columns"] == "datetime,flux_long"


def test_table_resample_sends_agg():
    client = _client()
    client.table("rt_goes_xray", resample="hour", agg="max")
    params = client.session.get.call_args.kwargs["params"]
    assert params["resample"] == "hour" and params["agg"] == "max"


def test_table_empty_window():
    frame = _client("datetime,satellite,flux_long\n").table("rt_goes_xray")
    assert frame.empty and frame.index.name == "datetime"


def test_read_fits_primary_and_compressed(tmp_path):
    data = np.arange(12, dtype=np.float32).reshape(3, 4)
    plain = tmp_path / "a.fts"
    fits.PrimaryHDU(data, fits.Header({"TELESCOP": "TEST"})).writeto(plain)
    packed = tmp_path / "b.fits"
    fits.HDUList([fits.PrimaryHDU(), fits.CompImageHDU(data)]).writeto(packed)
    for path in (plain, packed):
        array, header = read_fits(path)
        np.testing.assert_array_equal(array, data)
    assert read_fits(plain)[1]["TELESCOP"] == "TEST"


def test_read_image(tmp_path):
    path = tmp_path / "c.png"
    Image.fromarray(np.zeros((5, 7, 3), dtype=np.uint8)).save(path)
    assert read_image(path).shape == (5, 7, 3)


def test_plots_draw(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text(CSV)
    ax = plot.timeseries(read_csv(path, "datetime"), ["flux_long"], logy=True)
    assert len(ax.lines) == 1 and ax.get_yscale() == "log"
    ax = plot.timeseries(read_csv(path, "datetime"))
    assert len(ax.lines) == 2                     # every numeric column
    assert len(plot.image(np.random.rand(8, 8), origin="lower").images) == 1
    assert len(plot.image(np.zeros((4, 4, 3), dtype=np.uint8)).images) == 1
