"""Client for the SWPy data distribution API.

Files are downloaded from the server — one file as is, several as zip
archives that are unpacked into the destination, keeping the archive's
directory tree. Table (measurement) datasets are exported as CSV.
"""

import io
import os
import tempfile
import zipfile
from pathlib import Path

import requests

from swpy.read import read_csv

PAGE = 10000                     # files per listing request (server maximum)
BATCH_FILES = 1000               # files per zip request
BATCH_BYTES = 5 * 10**9          # bytes per zip request
CHUNK = 1 << 20
DATA_PREFIX = "swds/data/"       # logical-path prefix the archives drop


def _check(response):
    """Raise requests.HTTPError for an error status, body read first so the
    server's detail survives the closing of a streamed response."""
    if not response.ok:
        response.content
    response.raise_for_status()


def _iso(value):
    """Format a datetime (or pass an ISO string) for a query parameter."""
    if value is None or isinstance(value, str):
        return value
    return value.isoformat()


class Client:
    """Access SWPy datasets through the distribution API.

    Args:
        server: Base URL of the distribution server, e.g.
            "http://<server>:<port>". Defaults to the SWPY_SERVER variable.
        timeout: Seconds to wait for the server to respond; longer than the
            server's own query limit (120 s), so its explanation arrives.

    Raises:
        ValueError: If the server URL is missing.
    """

    def __init__(self, server=None, timeout=180):
        self.server = (server or os.environ.get("SWPY_SERVER") or "").rstrip("/")
        if not self.server:
            raise ValueError("no server: pass server= or set SWPY_SERVER")
        self.timeout = timeout
        self.session = requests.Session()

    def _url(self, path):
        return f"{self.server}/api/v1/{path}"

    def _get(self, path, **params):
        """GET a JSON endpoint; raises requests.HTTPError on failure."""
        response = self.session.get(self._url(path), params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    # ---- discovery -----------------------------------------------------------

    def datasets(self):
        """All datasets: {"files": [...], "tables": [...]}."""
        return self._get("datasets")

    def table_info(self, table):
        """A table's columns, time column, row count and time range."""
        return self._get(f"tables/{table}")

    def files(self, data_id, start=None, end=None):
        """List a file dataset's files in [start, end), oldest first.

        Args:
            data_id: File dataset id (see datasets()).
            start: Inclusive start (datetime or ISO string; naive = UTC).
            end: Exclusive end.

        Returns:
            List of {"path", "name", "time", "size"} dicts; path is the
            logical archive path.
        """
        entries, offset = [], 0
        while True:
            page = self._get(f"files/{data_id}", start=_iso(start), end=_iso(end),
                             limit=PAGE, offset=offset)
            entries += page["files"]
            offset += len(page["files"])
            if not page["files"] or offset >= page["total"]:
                break
        return entries

    # ---- files -----------------------------------------------------------------

    def get(self, data_id, start=None, end=None, dest="."):
        """Download a file dataset's files in [start, end) into dest.

        Files keep the archive tree below swds/data/
        (e.g. dest/nasa/soho/c2/2026/20261017/...).

        Returns:
            List of Paths of the downloaded files.
        """
        entries = self.files(data_id, start, end)
        return self.download([e["path"] for e in entries], dest,
                             sizes=[e["size"] or 0 for e in entries])

    def download(self, paths, dest=".", sizes=None):
        """Download logical paths into dest.

        One file is fetched as is; several go through zip archives of at
        most BATCH_FILES files / BATCH_BYTES bytes each, unpacked on arrival.

        Returns:
            List of Paths of the downloaded files.
        """
        dest = Path(dest)
        if not paths:
            return []
        if len(paths) == 1:
            relative = Path(paths[0].removeprefix(DATA_PREFIX))
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"unsafe path: {paths[0]}")
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with self.session.get(self._url("download"), params={"path": paths[0]},
                                  stream=True, timeout=self.timeout) as response:
                _check(response)
                self._save(response, target)
            return [target]
        sizes = sizes or [0] * len(paths)
        out, batch, batch_bytes = [], [], 0
        for path, size in zip(paths, sizes):
            if batch and (len(batch) >= BATCH_FILES or batch_bytes + size > BATCH_BYTES):
                out += self._fetch_zip(batch, dest)
                batch, batch_bytes = [], 0
            batch.append(path)
            batch_bytes += size
        out += self._fetch_zip(batch, dest)
        return out

    def _save(self, response, target):
        """Stream a response body into target via a temporary file."""
        part = target.with_name(target.name + ".part")
        try:
            with open(part, "wb") as fh:
                for block in response.iter_content(CHUNK):
                    fh.write(block)
        except BaseException:
            part.unlink(missing_ok=True)   # a cut-off transfer leaves nothing behind
            raise
        part.replace(target)

    def _fetch_zip(self, paths, dest):
        """Fetch one zip of paths and unpack it into dest."""
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "batch.zip"
            with self.session.post(self._url("archive"), json={"paths": paths},
                                   stream=True, timeout=self.timeout) as response:
                _check(response)
                self._save(response, archive)
            with zipfile.ZipFile(archive) as zf:
                names = zf.namelist()
                for name in names:
                    # Archive names come from server-side logical paths;
                    # refuse anything that would land outside dest.
                    if Path(name).is_absolute() or ".." in Path(name).parts:
                        raise ValueError(f"unsafe archive member: {name}")
                zf.extractall(dest)
        return [dest / name for name in names]

    # ---- facts for summaries ---------------------------------------------------

    def summary(self, start=None, end=None, min_class="M1.0", source="auto"):
        """Facts for [start, end) (server default: the last 7 days).

        Daily extremes, NOAA G/R/S levels reached, events and per-day data
        coverage, as the server's versioned facts document (swpy.facts/1).
        Numbers only — no prose.

        Args:
            source: "auto" (realtime, definitive where realtime is missing),
                "realtime" or "definitive" (reaches back years, lags real time).
        """
        return self._get("summary", start=_iso(start), end=_iso(end), min_class=min_class,
                         source=source)

    def events(self, start=None, end=None, types="flare,storm,cme,alert", min_class="M1.0",
               source="auto"):
        """Flare, geomagnetic-storm, CME and SWPC-alert lists for the window.

        source picks the Kp grade of the storm list, as for summary().
        """
        return self._get("events", start=_iso(start), end=_iso(end),
                         types=types, min_class=min_class, source=source)

    def texts(self, start=None, end=None, kinds="forecast,rsga,alert", limit=31):
        """SWPC prose issued in the window (3-day forecasts, RSGA, alerts)."""
        return self._get("texts", start=_iso(start), end=_iso(end), kinds=kinds, limit=limit)

    def table_json(self, table, start=None, end=None, columns=None, resample=None,
                   agg="mean", limit=10000):
        """A table window as JSON (columns + rows), optionally resampled.

        Args:
            resample: None, "hour" or "day".
            agg: "mean", "min" or "max" when resampling.
        """
        return self._get(f"tables/{table}/json", start=_iso(start), end=_iso(end),
                         columns=",".join(columns) if columns else None,
                         resample=resample, agg=agg, limit=limit)

    # ---- FITS header catalogue -------------------------------------------------

    def header_series(self):
        """FITS header series served (row counts, time ranges, columns)."""
        return self._get("headers")

    def headers(self, series, start=None, end=None, wavelength=None, camera=None,
                good_only=False, columns="core", keys=None, limit=1000, detector=None,
                observatory=None, offset=0):
        """Header rows of one series (e.g. "aia.lev1_euv_12s", "lasco.lev05")
        by its time column (see header_series()).

        Args:
            wavelength: AIA channel (e.g. 193); camera: HMI camera;
                detector: LASCO C2/C3, SECCHI COR1/COR2/HI1/HI2/EUVI, PHI HRT/FDT;
                observatory: SECCHI STEREO_A or STEREO_B.
            good_only: Keep only good frames (SDO QUALITY = 0; LASCO/SECCHI:
                no missing blocks; not applicable to MDI and PHI).
            columns: "core" or "all" typed columns.
            keys: Extra header keywords (list of JSOC-spelled names).
            limit, offset: Page size and start row; when "truncated" is
                true, ask again with offset += limit.

        Returns:
            Dict with "rows" (file_path relative to the archive root holding
            solar_images/) and "truncated".
        """
        return self._get(f"headers/{series}", start=_iso(start), end=_iso(end),
                         wavelength=wavelength, camera=camera, detector=detector,
                         observatory=observatory,
                         good_only=str(good_only).lower(), columns=columns,
                         keys=",".join(keys) if keys else None, limit=limit,
                         offset=offset)

    # ---- tables ----------------------------------------------------------------

    def csv(self, table, start=None, end=None, columns=None, dest=None):
        """Export a table's rows in [start, end) as a CSV file.

        Args:
            table: Table name (see datasets()).
            start: Inclusive start on the table's time column.
            end: Exclusive end.
            columns: Optional list of column names (default: all).
            dest: Output file path; default "<table>_<start>_<end>.csv" in
                the current directory.

        Returns:
            Path of the written CSV.
        """
        if dest is None:
            span = "_".join(_iso(t)[:10].replace("-", "") for t in (start, end) if t)
            dest = f"{table}_{span}.csv" if span else f"{table}.csv"
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        params = {"start": _iso(start), "end": _iso(end),
                  "columns": ",".join(columns) if columns else None}
        with self.session.get(self._url(f"tables/{table}/csv"), params=params,
                              stream=True, timeout=self.timeout) as response:
            _check(response)
            self._save(response, dest)
        return dest

    def table(self, table, start=None, end=None, columns=None, resample=None, agg="mean"):
        """Load a table's rows in [start, end) into a pandas DataFrame.

        The same CSV that csv() saves is read straight into memory, so
        read_csv(path, time_column) on a saved file gives the same frame.
        Requires the optional dependencies: pip install "swpy[data]".

        Args:
            table: Table name (see datasets()).
            start: Inclusive start on the table's time column.
            end: Exclusive end.
            columns: Optional list of column names (default: all); the
                time column is added when missing, as it becomes the index.
            resample: None, "hour" or "day": the server averages (agg) each
                hour or day and adds a sample count column n.
            agg: "mean", "min" or "max" when resampling.

        Returns:
            DataFrame indexed by the table's time column (UTC datetimes).
        """
        time_column = {t["table"]: t["time_column"]
                       for t in self.datasets()["tables"]}.get(table)
        if columns and time_column and time_column not in columns:
            columns = [time_column, *columns]
        params = {"start": _iso(start), "end": _iso(end),
                  "columns": ",".join(columns) if columns else None,
                  "resample": resample, "agg": agg if resample else None}
        response = self.session.get(self._url(f"tables/{table}/csv"), params=params,
                                    timeout=self.timeout)
        _check(response)
        return read_csv(io.StringIO(response.text), time_column)
