"""Tests for magnet file handling."""

from unittest.mock import patch, MagicMock
import requests.exceptions
from watchdog.events import FileCreatedEvent

MAGNET = "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567&dn=Test"


def _get_handler(observer):
    handlers = []
    for watch_handlers in observer._handlers.values():
        handlers.extend(watch_handlers)
    assert len(handlers) == 1
    return handlers[0]


def _make_handler(helper_module, tmp_path, mock_client):
    config = {"torrent_path": str(tmp_path)}
    observer, err = helper_module.configure_torrent_observer(
        config, target_parent_id=42, putio_client=mock_client
    )
    assert err is None
    return _get_handler(observer)


def test_read_magnet_link_plain(helper_module, tmp_path):
    f = tmp_path / "show.magnet"
    f.write_text(MAGNET)
    link, err = helper_module.read_magnet_link(str(f))
    assert err is None
    assert link == MAGNET


def test_read_magnet_link_strips_whitespace_and_blank_lines(helper_module, tmp_path):
    f = tmp_path / "show.magnet"
    f.write_text(f"\n  {MAGNET}  \r\n")
    link, err = helper_module.read_magnet_link(str(f))
    assert err is None
    assert link == MAGNET


def test_read_magnet_link_no_link(helper_module, tmp_path):
    f = tmp_path / "show.magnet"
    f.write_text("not a magnet")
    link, err = helper_module.read_magnet_link(str(f))
    assert link is None
    assert isinstance(err, ValueError)


def test_read_magnet_link_missing_file(helper_module, tmp_path):
    link, err = helper_module.read_magnet_link(str(tmp_path / "missing.magnet"))
    assert link is None
    assert err is not None


def test_magnet_uses_add_url_not_upload(helper_module, tmp_path):
    f = tmp_path / "show.magnet"
    f.write_text(MAGNET)
    mock_client = MagicMock()
    handler = _make_handler(helper_module, tmp_path, mock_client)

    handler.on_created(FileCreatedEvent(str(f)))

    mock_client.Transfer.add_url.assert_called_once_with(MAGNET, parent_id=42)
    mock_client.Transfer.add_torrent.assert_not_called()


def test_torrent_still_uses_upload(helper_module, tmp_path):
    f = tmp_path / "show.torrent"
    f.write_bytes(b"d4:infod4:name4:testee")
    mock_client = MagicMock()
    handler = _make_handler(helper_module, tmp_path, mock_client)

    handler.on_created(FileCreatedEvent(str(f)))

    mock_client.Transfer.add_torrent.assert_called_once_with(path=str(f), parent_id=42)
    mock_client.Transfer.add_url.assert_not_called()


def test_invalid_magnet_file_skips_api_call(helper_module, tmp_path):
    f = tmp_path / "bad.magnet"
    f.write_text("garbage")
    mock_client = MagicMock()
    handler = _make_handler(helper_module, tmp_path, mock_client)

    handler.on_created(FileCreatedEvent(str(f)))

    mock_client.Transfer.add_url.assert_not_called()
    mock_client.Transfer.add_torrent.assert_not_called()


def test_magnet_transient_failure_retries(helper_module, tmp_path):
    f = tmp_path / "show.magnet"
    f.write_text(MAGNET)
    mock_client = MagicMock()
    mock_client.Transfer.add_url.side_effect = [
        requests.exceptions.ConnectionError("timeout"),
        MagicMock(name="transfer"),
    ]
    handler = _make_handler(helper_module, tmp_path, mock_client)

    with patch("time.sleep"), patch("random.uniform", return_value=0):
        handler.on_created(FileCreatedEvent(str(f)))

    assert mock_client.Transfer.add_url.call_count == 2
