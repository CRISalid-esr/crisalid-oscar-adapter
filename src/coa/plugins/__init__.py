"""Plugin interface and entry-point loader (AD-2, AD-8, AD-20).

An institution package registers a zero-argument factory in the `coa.institutions`
entry-point group. `coa refresh` calls the factory once, then `transform` once with a
read-only Oscar session.
"""

from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Protocol

from sqlalchemy.orm import Session

from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    OrganisationRecord,
    OrganisationRoleRecord,
    ParticipationRecord,
    PersonRecord,
    ProjectRecord,
)

__all__ = [
    "ENTRY_POINT_GROUP",
    "InstitutionPlugin",
    "PluginFactory",
    "TargetSnapshot",
    "UnknownPluginError",
    "load_plugin",
]

ENTRY_POINT_GROUP = "coa.institutions"


@dataclass(frozen=True)
class TargetSnapshot:
    """Every in-scope record of one refresh, by target table."""

    organisations: tuple[OrganisationRecord, ...] = ()
    persons: tuple[PersonRecord, ...] = ()
    projects: tuple[ProjectRecord, ...] = ()
    fundings: tuple[FundingRecord, ...] = ()
    participations: tuple[ParticipationRecord, ...] = ()
    organisation_roles: tuple[OrganisationRoleRecord, ...] = ()
    file_versions: tuple[FileVersionRecord, ...] = ()


class InstitutionPlugin(Protocol):
    """One institution's scope rules and mapping."""

    def transform(self, session: Session) -> TargetSnapshot:
        """Read Oscar through `session` and return every in-scope record.

        The session is in one read-only transaction; never commit, roll back or close it.
        """
        ...


PluginFactory = Callable[[], InstitutionPlugin]


class UnknownPluginError(LookupError):
    """No entry point of group `coa.institutions` has the requested name."""

    def __init__(self, name: str) -> None:
        super().__init__(f"no plugin named {name!r} in entry-point group {ENTRY_POINT_GROUP!r}")
        self.name = name


def load_plugin(name: str) -> PluginFactory:
    """Return the factory registered as `name` in the `coa.institutions` group.

    Raises `UnknownPluginError` if no entry point has that name.
    """
    matches = entry_points(group=ENTRY_POINT_GROUP, name=name)
    if not matches:
        raise UnknownPluginError(name)
    factory = next(iter(matches)).load()
    if not callable(factory):
        raise TypeError(f"entry point {name!r} of {ENTRY_POINT_GROUP!r} is not callable")
    return factory  # type: ignore[no-any-return]
