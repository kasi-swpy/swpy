"""Download safety (no server needed: HTTP is mocked)."""

from unittest import mock

import pytest
import requests

from swpy import Client


def test_single_download_refuses_a_path_outside_dest(tmp_path):
    client = Client(server="http://test")
    client.session.get = mock.Mock()
    for bad in ("swds/data/../../etc/passwd", "/etc/passwd"):
        with pytest.raises(ValueError, match="unsafe path"):
            client.download([bad], dest=tmp_path)
    client.session.get.assert_not_called()


def test_cut_off_transfer_leaves_no_part_file(tmp_path):
    client = Client(server="http://test")
    response = mock.Mock()

    def chunks(size):
        yield b"abc"
        raise requests.exceptions.ChunkedEncodingError("cut off")

    response.iter_content = chunks
    target = tmp_path / "f.csv"
    with pytest.raises(requests.exceptions.ChunkedEncodingError):
        client._save(response, target)
    assert list(tmp_path.iterdir()) == []


def test_timeout_outlasts_the_server_query_limit():
    assert Client(server="http://test").timeout > 120
