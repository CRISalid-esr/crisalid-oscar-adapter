"""Closed vocabularies of the target model (AD-15).

Each enum is mirrored by a `CHECK` constraint on its column, except the identifier and
subject vocabularies, which only the records validate. Adding a value is a minor version
bump; removing or renaming one is a major version bump.
"""

from enum import StrEnum


class ProjectKind(StrEnum):
    PROJECT = "project"
    WORK_PACKAGE = "work_package"
    TASK = "task"


class ProjectStatus(StrEnum):
    IN_PREPARATION = "in_preparation"
    AWAITING_START = "awaiting_start"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    ABORTED = "aborted"


class FundingStatus(StrEnum):
    PLANNED = "planned"
    REQUESTED = "requested"
    GRANTED = "granted"
    NOT_GRANTED = "not_granted"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    TERMINATED = "terminated"


class ParticipationRole(StrEnum):
    PRINCIPAL_INVESTIGATOR = "principal_investigator"
    PROJECT_MEMBER = "project_member"
    PROJECT_MANAGER = "project_manager"


class OrganisationRoleType(StrEnum):
    FUNDER = "funder"
    CO_FUNDER = "co_funder"
    COORDINATOR = "coordinator"
    BENEFICIARY = "beneficiary"
    ASSOCIATED_PARTNER = "associated_partner"
    AFFILIATED_ENTITY = "affiliated_entity"
    SUBCONTRACTOR = "subcontractor"
    HOST_INSTITUTION = "host_institution"
    MANAGING_INSTITUTION = "managing_institution"


class OrganisationIdentifierType(StrEnum):
    """IKG's `OrganizationIdentifierType` values, plus `vat` and `duns`."""

    IDREF = "idref"
    ROR = "ror"
    NNS = "nns"
    LOCAL = "local"
    UAI = "uai"
    SIREN = "siren"
    SIRET = "siret"
    WIKIDATA = "wikidata"
    SCOPUS = "scopus"
    HAL = "hal"
    OPENALEX = "openalex"
    ISNI = "isni"
    VIAF = "viaf"
    VAT = "vat"
    DUNS = "duns"


class PersonIdentifierType(StrEnum):
    """IKG's `PersonIdentifierType` values."""

    ORCID = "orcid"
    IDREF = "idref"
    IDHALS = "idhals"
    IDHALI = "idhali"
    SCOPUS = "scopus"
    LOCAL = "local"
    EPPN = "eppn"


class FundingIdentifierType(StrEnum):
    GRANT_NUMBER = "grant_number"
    """The funder's number."""
    LOCAL = "local"
    """An institution number."""


class SubjectScheme(StrEnum):
    ERC = "erc"
    """ERC disciplines."""
    LOCAL = "local"
    """The institution's own discipline list."""
    KEYWORD = "keyword"
