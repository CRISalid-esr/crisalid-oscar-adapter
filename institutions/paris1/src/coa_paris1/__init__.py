"""Institution plugin `paris1`: Université Paris 1 Panthéon-Sorbonne (AD-28).

Maps the activities of Paris 1's Oscar under the root activity type
(`COA_PARIS1_ROOT_ACTIVITY_TYPE`) to projects, fundings and file versions.
"""

from coa.plugins import InstitutionPlugin
from coa_paris1.plugin import Paris1Plugin, RootActivityTypeError
from coa_paris1.settings import Paris1Settings

__all__ = ["Paris1Plugin", "Paris1Settings", "RootActivityTypeError", "create_plugin"]


def create_plugin() -> InstitutionPlugin:
    """Entry point `paris1` of group `coa.institutions`; reads `COA_PARIS1_*` settings."""
    settings = Paris1Settings()
    return Paris1Plugin(root_activity_type=settings.root_activity_type)
