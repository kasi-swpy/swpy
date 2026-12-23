# swpy

Python package and command-line tool for fetching KASI space-weather data from the SWPy
distribution server (distribution API).

- **File datasets**: observation images and original files (SDO, SOHO/LASCO, GOES, NOAA SWPC,
  OMNI, etc.). List them, then download.
- **Table datasets**: measurements stored as values in the database (realtime solar wind, GOES
  X-ray and proton, Kp, Dst, etc.). Download them as CSV.

The server tells you which datasets exist (`swpy datasets`). A dataset added on the server shows
up immediately, with no change to this package.

## Install

```bash
pip install git+https://github.com/kasi-swpy/swpy
```

Python 3.10 or later; the only dependency is `requests` (loading into memory and
plotting need the `data` extra, below).

## Configuration

Set `SWPY_SERVER` to the distribution server URL (e.g. `http://<server>:<port>`); on the
command line `--server`, in Python `Client(server=...)`, do the same.

Files are downloaded from the server: a single file as is, several as zip archives that are
unpacked automatically into the same directory tree as the storage (below `swds/data/`).

## Command line

```bash
swpy datasets                     # file and table datasets (--files / --tables)
swpy list nasa_soho_c2 --start 2026-10-17T00:00 --end 2026-10-17T06:00
swpy get  nasa_soho_c2 --start 2026-10-17T00:00 --end 2026-10-17T06:00 -o data/
swpy table rt_kp                  # columns, time column, time range, row count
swpy csv  rt_kp --start 2026-10-17 --end 2026-10-18 --columns datetime,estimated_kp
```

Times are ISO-8601, UTC. `--start` is inclusive, `--end` exclusive.

## Python

```python
from swpy import Client

c = Client(server="http://<server>:<port>")
c.datasets()                                          # {"files": [...], "tables": [...]}
files = c.files("nasa_soho_c2", "2026-10-17", "2026-10-18")
paths = c.get("nasa_soho_c2", "2026-10-17", "2026-10-18", dest="data")
csv_path = c.csv("rt_goes_xray", "2026-10-17", "2026-10-18", columns=["datetime", "flux_long"])
```

## Load, read and plot

With the optional dependencies (pandas, astropy, matplotlib):

```bash
pip install "swpy[data] @ git+https://github.com/kasi-swpy/swpy"
```

The steps below go from "what is there" to a checked plot. Each step is one call, so you can
stop at any point and look at what came back.

```python
from swpy import Client, read_csv, read_fits, read_image, plot

c = Client()                                    # server from SWPY_SERVER

# 1. What does a table hold? Columns, time column, time range, row count.
c.table_info("rt_goes_xray")

# 2. Load a window into memory: a pandas DataFrame indexed by UTC time.
xray = c.table("rt_goes_xray", "2026-12-20", "2026-12-21",
               columns=["satellite", "flux_long", "flux_short"])   # time column comes along
xray.describe()
dst_min = c.table("df_omni_hourly", "2025-01-01", "2026-01-01",
                  columns=["datetime", "dst"], resample="day", agg="min")    # daily minimum, on the server

# 3. Or save it first, and read the file back later: the same DataFrame.
path = c.csv("rt_goes_xray", "2026-12-20", "2026-12-21")
xray = read_csv(path, time_column="datetime")   # time column: c.table_info(...)["time_column"]

# 4. Check it with a plot (returns a matplotlib Axes).
ax = plot.timeseries(xray, ["flux_long", "flux_short"], logy=True)
ax.figure.savefig("xray.png")

# Some tables hold several rows per time, one per satellite or energy ("long" tables,
# see the primary_key in table_info). Pick one satellite and turn energies into columns first.
proton = c.table("rt_goes_proton", "2026-12-20", "2026-12-21")
wide = proton[proton.satellite == 18].pivot(columns="energy", values="flux")
plot.timeseries(wide, logy=True)

# 5. Files: download, read one, look at it.
paths = c.get("nasa_soho_c2", "2026-12-20T00:00", "2026-12-20T01:00", dest="data")
frame = read_image(paths[0])                    # jpg / png / jp2 -> numpy array
plot.image(frame)
data, header = read_fits("some_file.fts")       # FITS (.fits/.fts, also .gz) -> array, header
plot.image(data, origin="lower")                # FITS pixel [0, 0] is bottom left
```

`plot.image` maps the 1st–99.5th percentile of a 2-D image onto the colour scale, so a few
very bright or dark pixels do not wash out the picture (`percentiles=` to change it).
The plots are quick looks to check data, not finished figures: adjust them with the usual
matplotlib calls on the returned Axes.

### Example notebooks

`notebooks/` walks through the data by topic, one notebook each, from looking a dataset up to
a checked plot. They are stored without outputs: run them against your server.

| Notebook | Data |
|---|---|
| `01_goes_xray` | GOES X-ray flux, realtime and definitive; saving and re-reading CSV; server-side resampling |
| `02_goes_particles` | GOES protons and electrons; long tables (one row per energy) to wide |
| `03_solar_wind` | L1 solar wind and IMF from several spacecraft; OMNI hourly and 1-minute |
| `04_geomagnetic_indices` | Kp, Hp30, Dst; daily ap, sunspot number, F10.7; realtime against definitive |
| `05_events` | Flare lists, DONKI and CACTus CMEs, the CME Scoreboard |
| `06_swpc_forecasts` | SWPC 3-day forecast, predicted against observed Kp, flare probabilities, 27-day outlook, alerts |
| `07_soho_lasco` | LASCO coronagraph images: list, download, read, running difference |
| `08_sdo_images` | SDO AIA and HMI browse images and full-resolution JPEG 2000 |
| `09_ghn_halpha` | GHN H-alpha full-disk images; reading FITS data and headers |
| `10_fits_headers` | The FITS header catalogue: choosing frames by quality without opening files |

```bash
pip install "swpy[data] @ git+https://github.com/kasi-swpy/swpy" jupyterlab
export SWPY_SERVER=http://<server>:<port>
jupyter lab notebooks/
```

Downloads go to `notebooks/data/` (ignored by git).

## Facts for summaries

```python
c.summary("2026-10-27", "2026-11-03")       # daily extremes, G/R/S levels, events, data coverage
c.summary("2024-05-08", "2024-05-16", source="definitive")   # past years: definitive data
c.events("2026-10-10", "2026-10-12", types="storm,flare", min_class="C1")
c.texts("2026-11-02", "2026-11-03", kinds="rsga,forecast")   # issued NOAA SWPC prose
c.table_json("df_omni_hourly", "2025-01-01", "2026-01-01",
             columns=["datetime", "kp_x10", "dst"], resample="day", agg="max")
c.headers("aia.lev1_euv_12s", "2024-05-10T16:00", "2024-05-10T19:00",   # SDO FITS header catalogue
          wavelength=193, good_only=True, keys=["DATAMEDN"])
```

The server returns facts only (numbers, NOAA scale levels, event lists and how
much of each day the data cover); writing a summary is up to you or your AI
assistant. Missing data is reported as such, never as a quiet day.

## Use with an AI assistant (MCP)

`swpy-mcp` is an [MCP](https://modelcontextprotocol.io) server exposing the facts
as tools (`get_period_summary`, `list_events`, `get_issued_texts`,
`get_timeseries`, `find_observations`, `list_datasets`), so an assistant such as Claude can answer
"summarize last week's space weather" from the data.

```bash
pip install "swpy[mcp] @ git+https://github.com/kasi-swpy/swpy"
```

Claude Code:

```bash
claude mcp add swpy --env SWPY_SERVER=http://<server>:<port> -- swpy-mcp
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "swpy": {
      "command": "swpy-mcp",
      "env": {"SWPY_SERVER": "http://<server>:<port>"}
    }
  }
}
```

Use the full path to `swpy-mcp` if it is not on the PATH Claude Desktop sees.

## Limits

- The server packs at most 5,000 files / 20 GB into one zip. The client splits requests into
  batches of 1,000 files / 5 GB, so large requests can be used as is.
- There is no authentication.
