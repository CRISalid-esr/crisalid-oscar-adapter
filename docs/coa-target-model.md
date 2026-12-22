# COA target model (schema `coa`, model version 0.3.0)

What `crisalid-oscar-adapter` publishes for CDB to import into the graph. Example values are invented;
they show the shape of the data a copy of Paris 1's Oscar gives, following one project
end to end: **TIDES** (`oscar:project:1042`).

## Diagram

```mermaid
erDiagram
    project ||--o{ project : "parent_key (work package → project)"
    project ||--|{ funding : "project_key"
    project ||--o{ participation : "project_key"
    project ||--o{ organisation_role : "project_key"
    funding ||--o{ participation : "funding_key (requester only)"
    funding ||--o{ organisation_role : "funding_key (optional)"
    funding ||--o{ file_version : "funding_key"
    person ||--o{ participation : "person_key"
    organisation ||--o{ organisation_role : "organisation_key"
    organisation ||--o{ organisation : "parent_key"

    project {
        text source_key PK "oscar:project:1042"
        text kind "project | work_package | task"
        text name "Trade, Identity and Exchange on the Southern Shores…"
        text acronym "TIDES"
        text status "ongoing"
        text source_status_label "Actif"
        date start_date "2026-01-01"
        date end_date "2028-12-31"
        jsonb subjects "ERC SH6_3"
        jsonb public_description "{en: …}"
        jsonb internal_description "{}"
        jsonb generated_description "{fr: …, en: …}"
    }
    funding {
        text source_key PK "oscar:activity:2087"
        text project_key FK "oscar:project:1042"
        text name "SUBVENTION – TIDES"
        text status "ongoing"
        date start_date "2026-01-01"
        date end_date "2028-12-31"
        numeric amount "184300.00"
        char currency "EUR"
        jsonb identifiers "local 2025DRI01234"
    }
    person {
        text source_key PK "oscar:person:9311"
        text given_name "Claire"
        text family_name "Kervella"
        jsonb identifiers "local ckervella"
    }
    participation {
        text source_key PK "oscar:participation:1042:9311:requester:2087"
        text project_key FK "oscar:project:1042"
        text funding_key FK "oscar:activity:2087 (requester only)"
        text person_key FK "oscar:person:9311"
        text role "requester"
        text source_role_label "Responsable scientifique"
        date start_date "null"
        date end_date "null"
    }
    organisation {
        text source_key PK "oscar:organization:6410"
        text name "LARIV : Laboratoire des rivages antiques (UMR 9990)"
        text short_name "UMR 9990 - LARIV"
        text type_label "Laboratoire"
        jsonb identifiers "nns 200012345X, local U990"
    }
    organisation_role {
        text source_key PK "oscar:activityorganization:5521"
        text project_key FK
        text funding_key FK "oscar:activity:2087"
        text organisation_key FK "oscar:organization:6410"
        text role "host_structure"
        text source_role_label "Composante responsable"
    }
    file_version {
        text source_key PK "oscar:contractdocument:931"
        text funding_key FK "oscar:activity:2087"
        text file_name "931-Proposal-SEP-200000001.pdf"
        text source_document_type_label "Dossier déposé"
        bool confidential "false"
    }
```

## Common to every table

| Column | Meaning |
|---|---|
| `id` | Internal surrogate; **not** stable across rebuilds, never use it as a graph key |
| `source_system` | Which Oscar instance: `oscar-paris1` |
| `source_key` | Stable key within the source, e.g. `oscar:project:1042`. **(`source_system`, `source_key`) is the identity** |
| `created_at` / `updated_at` | Set by COA; `updated_at` moves only when the content changes, so it is the change-detection cursor |
| `deleted_at` | Soft delete: the row disappeared from Oscar's scope; it stays, with this date set |
| `fingerprint` | Hash of the content, used by COA to detect changes |
| `identifiers` | JSON array of `{type, value}` (organisation, person, funding) |

References between tables are `*_key` columns holding the other row's `source_key` (same `source_system`).

## Tables with the TIDES example

### `project` — the research project (graph: Project node)

| Column | TIDES |
|---|---|
| `source_key` | `oscar:project:1042` |
| `parent_key` | null (set on work packages: `oscar:workpackage:12` → `oscar:project:1188`) |
| `kind` | `project` (vocabulary: `project`, `work_package`, `task`) |
| `code` | null |
| `name` | Trade, Identity and Exchange on the Southern Shores. Coastal Communities in Late Antique Gaul |
| `acronym` | `TIDES` |
| `description` | null (Oscar's own description, often empty) |
| `status` | `ongoing` (vocabulary: `in_preparation`, `awaiting_start`, `ongoing`, `completed`, `aborted`) |
| `source_status_label` | `Actif` (Oscar's label, kept as is) |
| `start_date` / `end_date` | 2026-01-01 / 2028-12-31 |
| `subjects` | `[{"scheme": "erc", "code": "SH6_3", "label": "Archéologie générale, archéométrie, archéologie des paysages"}]` |
| `public_description` | `{"en": "Between the 3rd and 7th c. CE, the harbours of southern Gaul linked inland towns to Mediterranean trade…"}` (copied from the proposal) |
| `internal_description` | `{}` (not for public display when present) |
| `generated_description` | `{"fr": "Le projet TIDES (Échanges et identités sur les rivages du Sud, IIIe–VIIe siècle) étudie…", "en": "The TIDES project … studies…"}` (LLM summary) |
| `extraction_source_keys` | `["oscar:contractdocument:931", "oscar:contractdocument:936"]` |
| `extraction_model` / `extracted_at` | `mistral-small-4-119b` / 2026-12-16 16:42 UTC |

The three descriptions are **language maps** (language code → text).

### `funding` — an Oscar activity: a grant or contract financing the project

| Column | TIDES |
|---|---|
| `source_key` | `oscar:activity:2087` |
| `project_key` | `oscar:project:1042` |
| `name` | SUBVENTION – TIDES |
| `status` | `ongoing` (vocabulary: `planned`, `requested`, `granted`, `not_granted`, `ongoing`, `completed`, `terminated`) |
| `source_status_label` | `Actif` |
| `start_date` / `end_date` | 2026-01-01 / 2028-12-31 |
| `amount` / `currency` | 184300.00 / `EUR` |
| `identifiers` | `[{"type": "local", "value": "2025DRI01234"}]` (Oscar number) |

A project has one or more fundings (for example, 600 projects and 625 fundings).

### `person`

| Column | Example |
|---|---|
| `source_key` | `oscar:person:9311` |
| `given_name` / `family_name` | Claire / Kervella |
| `identifiers` | `[{"type": "local", "value": "ckervella"}]` (institution login; `orcid` also possible) |

### `participation` — person ↔ project, and person ↔ funding for requesters (graph: edge, or membership node)

The TIDES funding activity has two principal investigators. Each has one project-level
`principal_investigator` row and one `requester` row on the funding they requested.

| Column | TIDES, row 1 | TIDES, row 2 | TIDES, row 3 | TIDES, row 4 |
|---|---|---|---|---|
| `source_key` | `oscar:participation:1042:9311:principal_investigator` | `oscar:participation:1042:9412:principal_investigator` | `oscar:participation:1042:9311:requester:2087` | `oscar:participation:1042:9412:requester:2087` |
| `project_key` | `oscar:project:1042` | `oscar:project:1042` | `oscar:project:1042` | `oscar:project:1042` |
| `funding_key` | null | null | `oscar:activity:2087` | `oscar:activity:2087` |
| `person_key` | `oscar:person:9311` (Claire Kervella) | `oscar:person:9412` (Luca Ferrandi) | `oscar:person:9311` (Claire Kervella) | `oscar:person:9412` (Luca Ferrandi) |
| `role` | `principal_investigator` | `principal_investigator` | `requester` | `requester` |
| `source_role_label` | Responsable scientifique | Responsable scientifique | Responsable scientifique | Responsable scientifique |
| `start_date` / `end_date` | 2026-01-01 / 2028-12-31 | 2026-01-01 / 2028-12-31 | null | null |
| `planned_hours` | null | null | null | null |

Role vocabulary: `principal_investigator`, `project_member`, `project_manager`, `requester`.

- Project-level rows (`oscar:participation:<project>:<person>:<role>`) merge the person's
  activity links on the project; their dates are the earliest start and latest end of those links
  (null when a link is open-ended). They never carry a `funding_key`.
- A `requester` row (`oscar:participation:<project>:<person>:requester:<activity>`) links one
  principal investigator to one funding. It is the only participation with a `funding_key`, and it
  has no dates or planned hours.
- Work package rows (`oscar:workpackageperson:<id>`, `project_key` on the work package) carry
  `planned_hours` and no `funding_key`.

### `organisation`

| Column | LARIV | Université Exemple | Fondation Exemple |
|---|---|---|---|
| `source_key` | `oscar:organization:6410` | `oscar:organization:6412` | `oscar:organization:6415` |
| `parent_key` | null | null | null |
| `name` | LARIV : Laboratoire des rivages antiques (UMR 9990) | Université Exemple | Fondation Exemple |
| `short_name` | UMR 9990 - LARIV | Univ. Exemple | null |
| `type_label` | Laboratoire | Inconnu | null |
| `city` | ARLES | LYON | null |
| `url` | https://lariv.example.org/ | https://www.univ-exemple.example/ | null |
| `identifiers` | `nns 200012345X`, `local U990` | `siret 12345678900011`, `uai 0999999X` | none |

Identifier types: `idref`, `ror`, `nns` (RNSR), `local`, `uai`, `siren`, `siret`, `wikidata`, `scopus`,
`hal`, `openalex`, `isni`, `viaf`, `vat`, `duns`. Most often present: `local`, `nns`,
`siret` and `uai`; these are the hooks for matching existing structures in the graph. At Paris 1,
`local` is mostly the LDAP `supannCodeEntite`.

### `organisation_role` — organisation ↔ project, through a funding (graph: edge)

| `source_key` | `funding_key` | `organisation_key` | `role` | `source_role_label` |
|---|---|---|---|---|
| `oscar:activityorganization:5521` | `oscar:activity:2087` | LARIV | `host_structure` | Composante responsable |
| `oscar:activityorganization:5523` | `oscar:activity:2087` | Université Exemple | `coordinator` | Coordinateur |
| `oscar:activityorganization:5522` | `oscar:activity:2087` | Fondation Exemple | `funder` | Financeur |

All three also carry `project_key = oscar:project:1042`. Role vocabulary: `funder`, `co_funder`,
`coordinator`, `beneficiary`, `associated_partner`, `affiliated_entity`, `subcontractor`,
`host_structure`, `managing_structure`. `host_structure` and `managing_structure` name laboratories
and administrative departments, not institutions. `funder` and `host_structure` are the most
frequent.

### `file_version` — a document attached to a funding

| Column | Example |
|---|---|
| `source_key` | `oscar:contractdocument:931` |
| `funding_key` | `oscar:activity:2087` |
| `file_name` | 931-Proposal-SEP-200000001.pdf |
| `mime_type` / `size_bytes` / `version` | application/pdf / 984512 / 1 |
| `uploaded_at` | 2025-09-12 09:15 UTC |
| `confidential` | false |
| `source_document_type_id` / `_label` | 90 / Dossier déposé (others: 91 Rapport d'évaluation, …) |
| `source_path` | oscar-2087-1-931-proposal-sep-200000001-pdf.pdf (relative to Oscar's document folder) |

Probably not imported as such into the graph; it is what the description extraction reads.

## Volumes (illustrative)

| Table | Rows |
|---|---|
| project | 600 (597 `project`, 3 `work_package`) |
| funding | 625 |
| person | 250 |
| participation | 450 project-level (440 `principal_investigator`, 10 `project_member`), plus one `requester` row per funding and principal investigator |
| organisation | 90 |
| organisation_role | 1800 |
| file_version | 400 |
| projects with a generated description | 80 |

## Points for the graph conversion

- **Identity and matching:** graph nodes keyed on (`source_system`, `source_key`); persons matched to
  existing graph people through `identifiers` (`local` login, `orcid`), organisations through
  `local` / `uai` / `nns` / `siret`.
- **Funding as node or attribute:** `organisation_role` and `participation` point to the project and
  optionally to the funding; every organisation role carries a funding, and among participations
  only `requester` ones do (the principal investigators who requested that funding).
- **Organisation hierarchy:** `organisation.parent_key` exists but is often empty.
- **Descriptions:** three language maps with different publication rules (`public_description`
  displayable, `internal_description` not, `generated_description` an LLM summary in `fr` and `en`).
- **Incremental import:** read rows where `updated_at` > last import; `deleted_at` set means remove
  or mark the node.
- **Vocabularies:** `status`, `role` and `kind` are closed lists; Oscar's own label is kept beside
  them (`source_*_label`).
