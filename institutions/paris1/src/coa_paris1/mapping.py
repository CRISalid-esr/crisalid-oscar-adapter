"""Paris 1 mapping tables, as code (AD-35).

Status codes and labels are Oscar's constants (`Activity.php`); the mapping follows the Paris 1
mapping wiki. These tables hold Oscar reference labels only, no records (INV-4).
"""

import re
from dataclasses import dataclass
from typing import Final

from coa.target.vocab import FundingStatus, ProjectStatus

__all__ = [
    "CURRENCIES",
    "DEFAULT_ROOT_ACTIVITY_TYPE",
    "EXCLUDED_STATUSES",
    "FUNDING_DATE_STATUSES",
    "PROJECT_STATUS_ORDER",
    "STATUSES",
    "StatusMapping",
    "split_discipline",
]

DEFAULT_ROOT_ACTIVITY_TYPE: Final = "Subventions"
"""Label of the root `activitytype` in Paris 1's Oscar."""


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

_DISCIPLINE = re.compile(r"([A-Z]{2}\d+(?:_\d+)?)(?:\s*-\s*(.*))?", re.DOTALL)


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
