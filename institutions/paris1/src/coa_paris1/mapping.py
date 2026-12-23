"""Paris 1 mapping tables, as code (AD-35).

Status codes and labels are Oscar's constants (`Activity.php`); the mapping follows the Paris 1
mapping wiki. These tables hold Oscar reference labels only, no records (INV-4).
"""

import re
from dataclasses import dataclass
from typing import Final

from coa.target.vocab import (
    FundingStatus,
    OrganisationIdentifierType,
    OrganisationRoleType,
    ParticipationRole,
    ProjectStatus,
)

__all__ = [
    "CURRENCIES",
    "DEFAULT_ROOT_ACTIVITY_TYPES",
    "EXCLUDED_STATUSES",
    "FUNDING_DATE_STATUSES",
    "ORGANISATION_IDENTIFIERS",
    "ORGANISATION_ROLES",
    "PERSON_ROLES",
    "PROJECT_STATUS_ORDER",
    "ROLE_PRIORITY",
    "STATUSES",
    "StatusMapping",
    "organisation_code_type",
    "split_discipline",
]

DEFAULT_ROOT_ACTIVITY_TYPES: Final = ("Subventions", "Appels à projets internes")
"""Labels of the root `activitytype` rows in Paris 1's Oscar (E05-REQ-15)."""


@dataclass(frozen=True)
class StatusMapping:
    """Target statuses of one Oscar activity status."""

    label: str
    project: ProjectStatus
    funding: FundingStatus


STATUSES: Final[dict[int, StatusMapping]] = {
    101: StatusMapping("Actif", ProjectStatus.ONGOING, FundingStatus.ONGOING),
    103: StatusMapping("Déposé", ProjectStatus.IN_PREPARATION, FundingStatus.REQUESTED),
    106: StatusMapping("Accepté", ProjectStatus.AWAITING_START, FundingStatus.GRANTED),
    108: StatusMapping(
        "En cours de conventionnement", ProjectStatus.AWAITING_START, FundingStatus.GRANTED
    ),
    109: StatusMapping("Accepté en phase 2", ProjectStatus.IN_PREPARATION, FundingStatus.REQUESTED),
    110: StatusMapping("En cours de clôture", ProjectStatus.ONGOING, FundingStatus.ONGOING),
    200: StatusMapping("Terminé", ProjectStatus.COMPLETED, FundingStatus.COMPLETED),
    201: StatusMapping("Résilié", ProjectStatus.ABORTED, FundingStatus.TERMINATED),
    210: StatusMapping("Refusé", ProjectStatus.ABORTED, FundingStatus.NOT_GRANTED),
    211: StatusMapping("Refusé en phase 2", ProjectStatus.ABORTED, FundingStatus.NOT_GRANTED),
    230: StatusMapping("Réorienté", ProjectStatus.ABORTED, FundingStatus.NOT_GRANTED),
    250: StatusMapping("Abandonné", ProjectStatus.ABORTED, FundingStatus.NOT_GRANTED),
    275: StatusMapping("Clôturé", ProjectStatus.COMPLETED, FundingStatus.COMPLETED),
    400: StatusMapping("Litige", ProjectStatus.ONGOING, FundingStatus.ONGOING),
}
"""The 14 in-scope activity statuses (AD-29 allow list)."""

EXCLUDED_STATUSES: Final = frozenset({102, 104, 105, 107, 220, 404})
"""Statuses left out by E03-REQ-03, silently: Brouillon, Montage, Justifié, Identifié,
Transféré, Conflit."""

FUNDING_DATE_STATUSES: Final = frozenset({101, 106, 109, 110, 200, 201, 275})
"""Statuses whose funding keeps the activity dates (E03-REQ-09)."""

PROJECT_STATUS_ORDER: Final = (
    ProjectStatus.ONGOING,
    ProjectStatus.AWAITING_START,
    ProjectStatus.IN_PREPARATION,
    ProjectStatus.COMPLETED,
    ProjectStatus.ABORTED,
)
"""A project takes the first of these that one of its activities gives (E03-REQ-06)."""

CURRENCIES: Final[dict[str, str]] = {
    "Euro": "EUR",
    "Dollars": "USD",
    "Livre": "GBP",
    "Yens": "JPY",
}
"""Oscar `currency.label` to ISO 4217 code (AD-33)."""

PERSON_ROLES: Final[dict[str, ParticipationRole]] = {
    "Responsable scientifique": ParticipationRole.PRINCIPAL_INVESTIGATOR,
    "Membre de l'équipe scientifique du projet": ParticipationRole.PROJECT_MEMBER,
    "Manager de projet": ParticipationRole.PROJECT_MANAGER,
}
"""Oscar `user_role.role_id` to participation role (E03-REQ-13); every other role is left out."""

ROLE_PRIORITY: Final = (
    ParticipationRole.PRINCIPAL_INVESTIGATOR,
    ParticipationRole.PROJECT_MANAGER,
    ParticipationRole.PROJECT_MEMBER,
)
"""A work package participation takes the first of these roles its person has on the
activity (AD-31)."""

ORGANISATION_ROLES: Final[dict[str, OrganisationRoleType]] = {
    "Financeur": OrganisationRoleType.FUNDER,
    "Co-financeur": OrganisationRoleType.CO_FUNDER,
    "Coordinateur": OrganisationRoleType.COORDINATOR,
    "Co-contractant ou partenaire": OrganisationRoleType.BENEFICIARY,
    "Partenaire associé": OrganisationRoleType.ASSOCIATED_PARTNER,
    "Tierce partie": OrganisationRoleType.AFFILIATED_ENTITY,
    "Prestataire sous-traitant": OrganisationRoleType.SUBCONTRACTOR,
    "Composante responsable": OrganisationRoleType.HOST_STRUCTURE,
    "Composante de gestion": OrganisationRoleType.MANAGING_STRUCTURE,
    "Tutelle gestionnaire": OrganisationRoleType.MANAGING_STRUCTURE,
}
"""Oscar `organizationrole.label` to organisation role (E03-REQ-17); every other role is left
out."""

ORGANISATION_IDENTIFIERS: Final[dict[str, OrganisationIdentifierType | None]] = {
    "siret": OrganisationIdentifierType.SIRET,
    "rnsr": OrganisationIdentifierType.NNS,
    "code": None,
    "tvaintra": OrganisationIdentifierType.VAT,
    "duns": OrganisationIdentifierType.DUNS,
    "ldapsupanncodeentite": OrganisationIdentifierType.LOCAL,
}
"""Oscar `organization` column to organisation identifier type (E03-REQ-19), in this order.
`None`: the value's format gives the type, see `organisation_code_type`."""

_UAI = re.compile(r"[0-9]{7}[A-Za-z]")
_RNSR = re.compile(r"[0-9]{9}[A-Za-z]")

_DISCIPLINE = re.compile(r"([A-Z]{2}\d+(?:_\d+)?)(?:\s*-\s*(.*))?", re.DOTALL)


def organisation_code_type(code: str) -> OrganisationIdentifierType:
    """Type of an Oscar `organization.code` value, from its format (E03-REQ-19).

    The column mixes UAI and RNSR numbers with internal codes; Oscar's LDAP import writes
    `supannCodeEntite` there, not to `ldapsupanncodeentite`.
    """
    if _UAI.fullmatch(code):
        return OrganisationIdentifierType.UAI
    if _RNSR.fullmatch(code):
        return OrganisationIdentifierType.NNS
    return OrganisationIdentifierType.LOCAL


def split_discipline(label: str) -> tuple[str | None, str]:
    """Split an Oscar discipline label `<ERC code> - <text>` into `(code, label)` (AD-36).

    A label without a leading code gives `(None, label)`; a code with nothing after it gives
    the whole label as `label`.
    """
    match = _DISCIPLINE.fullmatch(label.strip())
    if match is None:
        return None, label
    rest = (match.group(2) or "").strip()
    return match.group(1), rest or label
