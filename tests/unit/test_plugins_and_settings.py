"""Plugin loading by entry-point name (E02-REQ-05 to -07) and settings classes."""

from pathlib import Path

import pytest

from coa.oscar import OscarSettings
from coa.plugins import TargetSnapshot, UnknownPluginError, load_plugin
from coa.sync import SyncSettings
from coa.target.settings import TargetConnectionSettings, TargetSettings


@pytest.fixture(autouse=True)
def _no_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("COA_CDB_ROLE", "COA_TARGET_DATABASE_URL", "COA_OSCAR_TIMEZONE"):
        monkeypatch.delenv(name, raising=False)


def test_stub_loads_by_name() -> None:
    factory = load_plugin("stub")
    plugin = factory()
    assert callable(plugin.transform)
    assert type(plugin).__module__ == "coa_stub"


def test_unknown_plugin_names_it() -> None:
    with pytest.raises(UnknownPluginError, match="'nope'") as caught:
        load_plugin("nope")
    assert caught.value.name == "nope"


def test_snapshot_defaults_to_empty_tuples() -> None:
    snapshot = TargetSnapshot()
    assert snapshot.projects == () and snapshot.file_versions == ()


def test_target_connection_settings_need_no_cdb_role(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", "postgresql+psycopg://u@h/d")
    assert TargetConnectionSettings().target_database_url == "postgresql+psycopg://u@h/d"  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="cdb_role"):
        TargetSettings()  # type: ignore[call-arg]


def test_sync_settings_default_delete_ratio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_SOURCE_SYSTEM", "oscar-test")
    settings = SyncSettings()  # type: ignore[call-arg]
    assert settings.source_system == "oscar-test"
    assert settings.max_delete_ratio == 0.2


def test_oscar_settings_reject_an_unknown_zone() -> None:
    with pytest.raises(ValueError, match="unknown time zone"):
        OscarSettings(oscar_database_url="postgresql+psycopg://unused", oscar_timezone="Mars/Base")
    assert OscarSettings(oscar_database_url="x").oscar_timezone == "Europe/Paris"
