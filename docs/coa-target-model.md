# COA target model (schema `coa`, model version 0.2.0)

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
    funding ||--o{ participation : "funding_key (optional)"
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
        numeric amount "184300.00"
        char currency "EUR"
        jsonb identifiers "local 2025DRI01234"
    }
    person {
        text source_key PK "oscar:person:3311"
        text given_name "Claire"
        text family_name "Morvan"
        jsonb identifiers "local cmorvan"
    }
    participation {
        text source_key PK "oscar:participation:1042:3311:principal_investigator"
        text project_key FK
        text funding_key FK "null"
        text person_key FK "oscar:person:3311"
        text role "principal_investigator"
        text source_role_label "Responsable scientifique"
    }
    organisation {
        text source_key PK "oscar:organization:410"
        text name "LAMA : Laboratoire d'archéologie méditerranéenne (UMR 9999)"
        text short_name "UMR 9999 - LAMA"
        text type_label "Laboratoire"
        jsonb identifiers "nns 200012345X, uai U099"
    }
    organisation_role {
        text source_key PK "oscar:activityorganization:5521"
        text project_key FK
        text funding_key FK "oscar:activity:2087"
        text organisation_key FK "oscar:organization:410"
        text role "host_institution"
        text source_role_label "Composante responsable"
    }
    file_version {
        text source_key PK "oscar:contractdocument:731"
        text funding_key FK "oscar:activity:2087"
        text file_name "731-Proposal-SEP-200000001.pdf"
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
| `extraction_source_keys` | `["oscar:contractdocument:731", "oscar:contractdocument:736"]` |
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
| `source_key` | `oscar:person:3311` |
| `given_name` / `family_name` | Claire / Morvan |
| `identifiers` | `[{"type": "local", "value": "cmorvan"}]` (institution login; `orcid` also possible) |

### `participation` — person ↔ project (graph: edge, or membership node)

| Column | TIDES, row 1 | TIDES, row 2 |
|---|---|---|
| `source_key` | `oscar:participation:1042:3311:principal_investigator` | `oscar:participation:1042:3412:principal_investigator` |
| `project_key` | `oscar:project:1042` | `oscar:project:1042` |
| `funding_key` | null | null |
| `person_key` | `oscar:person:3311` (Claire Morvan) | `oscar:person:3412` (Luca Benedetti) |
| `role` | `principal_investigator` | `principal_investigator` |
| `source_role_label` | Responsable scientifique | Responsable scientifique |
| `start_date` / `end_date` / `planned_hours` | null | null |

Role vocabulary: `principal_investigator`, `project_member`, `project_manager`.

### `organisation`

| Column | LAMA | Université Exemple | Fondation Exemple |
|---|---|---|---|
| `source_key` | `oscar:organization:410` | `oscar:organization:412` | `oscar:organization:415` |
| `parent_key` | null | null | null |
| `name` | LAMA : Laboratoire d'archéologie méditerranéenne (UMR 9999) | Université Exemple | Fondation Exemple |
| `short_name` | UMR 9999 - LAMA | Univ. Exemple | null |
| `type_label` | Laboratoire | Inconnu | null |
| `city` | ARLES | LYON | null |
| `url` | https://lama.example.org/ | https://www.univ-exemple.example/ | null |
| `identifiers` | `nns 200012345X`, `uai U099` | `siret 12345678900011`, `uai 0999999X` | none |

Identifier types: `idref`, `ror`, `nns` (RNSR), `local`, `uai`, `siren`, `siret`, `wikidata`, `scopus`,
`hal`, `openalex`, `isni`, `viaf`, `vat`, `duns`. Most often present: `uai`, `nns` and
`siret`; these are the hooks for matching existing structures in the graph.

### `organisation_role` — organisation ↔ project, through a funding (graph: edge)

| `source_key` | `funding_key` | `organisation_key` | `role` | `source_role_label` |
|---|---|---|---|---|
| `oscar:activityorganization:5521` | `oscar:activity:2087` | LAMA | `host_institution` | Composante responsable |
| `oscar:activityorganization:5523` | `oscar:activity:2087` | Université Exemple | `coordinator` | Coordinateur |
| `oscar:activityorganization:5522` | `oscar:activity:2087` | Fondation Exemple | `funder` | Financeur |

All three also carry `project_key = oscar:project:1042`. Role vocabulary: `funder`, `co_funder`,
`coordinator`, `beneficiary`, `associated_partner`, `affiliated_entity`, `subcontractor`,
`host_institution`, `managing_institution`. `funder` and `host_institution` are the most frequent.

### `file_version` — a document attached to a funding

| Column | Example |
|---|---|
| `source_key` | `oscar:contractdocument:731` |
| `funding_key` | `oscar:activity:2087` |
| `file_name` | 731-Proposal-SEP-200000001.pdf |
| `mime_type` / `size_bytes` / `version` | application/pdf / 984512 / 1 |
| `uploaded_at` | 2025-09-12 09:15 UTC |
| `confidential` | false |
| `source_document_type_id` / `_label` | 25 / Dossier déposé (others: 38 Rapport d'évaluation, …) |
| `source_path` | oscar-2087-1-731-proposal-sep-200000001-pdf.pdf (relative to Oscar's document folder) |

Probably not imported as such into the graph; it is what the description extraction reads.

## Volumes (illustrative)

| Table | Rows |
|---|---|
| project | 600 (597 `project`, 3 `work_package`) |
| funding | 625 |
| person | 250 |
| participation | 450 (440 `principal_investigator`, 10 `project_member`) |
| organisation | 90 |
| organisation_role | 1800 |
| file_version | 400 |
| projects with a generated description | 80 |

## Points for the graph conversion

- **Identity and matching:** graph nodes keyed on (`source_system`, `source_key`); persons matched to
  existing graph people through `identifiers` (`local` login, `orcid`), organisations through
  `uai` / `nns` / `siret`.
- **Funding as node or attribute:** `organisation_role` and `participation` point to the project and
  optionally to the funding; every organisation role carries a funding, few participations do.
- **Organisation hierarchy:** `organisation.parent_key` exists but is often empty.
- **Descriptions:** three language maps with different publication rules (`public_description`
  displayable, `internal_description` not, `generated_description` an LLM summary in `fr` and `en`).
- **Incremental import:** read rows where `updated_at` > last import; `deleted_at` set means remove
  or mark the node.
- **Vocabularies:** `status`, `role` and `kind` are closed lists; Oscar's own label is kept beside
  them (`source_*_label`).
