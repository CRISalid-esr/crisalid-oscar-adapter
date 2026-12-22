# Paris 1 mapping tables

Companion to [epic-paris1-plugin.md](epic-paris1-plugin.md). Tables taken from the Paris 1 mapping wiki ([Ajout des données OSCAR Paris 1 dans IKG](https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1814593557/Ajout+des+donn%C3%A9es+OSCAR+Paris+1+dans+IKG+-+Projects+contributions+fundings), updated 2026-12-11), amended by the user decisions dated 2026-12-15 in the epic's Notes, and by the E05 decisions dated 2026-12-18 ([E05 tech design](../epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md)).

## Activity status (E03-REQ-03, E03-REQ-06, E03-REQ-08, E03-REQ-09)

| `activity.status` | Oscar label | Project status | Funding status | Funding dates kept |
|---|---|---|---|---|
| 101 | Actif | `ongoing` | `ongoing` | yes |
| 103 | Déposé | `in_preparation` | `requested` | no |
| 106 | Accepté | `awaiting_start` | `granted` | yes |
| 108 | En cours de conventionnement | `awaiting_start` | `granted` | no |
| 109 | Accepté en phase 2 | `in_preparation` | `requested` | yes |
| 110 | En cours de clôture | `ongoing` | `ongoing` | yes |
| 200 | Terminé | `completed` | `completed` | yes |
| 201 | Résilié | `aborted` | `terminated` | yes |
| 210 | Refusé | `aborted` | `not_granted` | no |
| 211 | Refusé en phase 2 | `aborted` | `not_granted` | no |
| 230 | Réorienté | `aborted` | `not_granted` | no |
| 250 | Abandonné | `aborted` | `not_granted` | no |
| 275 | Clôturé | `completed` | `completed` | yes |
| 400 | Litige | `ongoing` | `ongoing` | no |

Out of scope: 102 Brouillon, 104 Montage, 105 Justifié, 107 Identifié, 220 Transféré, 404 Conflit.

A project with several activities takes the highest project status in the order `ongoing` > `awaiting_start` > `in_preparation` > `completed` > `aborted`.

## Person roles (E03-REQ-13)

| `user_role.role_id` | `ParticipationRole` |
|---|---|
| Responsable scientifique | `principal_investigator` |
| Membre de l'équipe scientifique du projet | `project_member` |
| Manager de projet | `project_manager` |

Every other role is left out: administrative roles, and roles specific to other activity types (thesis direction, Chercheur, Jeune docteur associé).

Only activity-level links (`activityperson`) count; `projectmember` is not read (E05 AD-50). Each Responsable scientifique of an activity also gets a `requester` participation on that activity's funding, with no dates (E05 AD-49).

## Organisation roles (E03-REQ-17, E03-REQ-18)

Activity-level links (`activityorganization`) only.

| `organizationrole.label` | `OrganisationRoleType` | `funding_key` |
|---|---|---|
| Financeur | `funder` | the activity's funding |
| Co-financeur | `co_funder` | the activity's funding |
| Coordinateur | `coordinator` | the activity's funding |
| Co-contractant ou partenaire | `beneficiary` | the activity's funding |
| Partenaire associé | `associated_partner` | the activity's funding |
| Tierce partie | `affiliated_entity` | the activity's funding |
| Prestataire sous-traitant | `subcontractor` | the activity's funding |
| Composante responsable | `host_structure` | the activity's funding |
| Composante de gestion | `managing_structure` | the activity's funding |
| Tutelle gestionnaire | `managing_structure` | the activity's funding |

## Identifiers (E03-REQ-11, E03-REQ-16, E03-REQ-19)

| Oscar column | Record | Identifier type |
|---|---|---|
| `activity.oscarnum` | funding | `local` |
| `person.ladaplogin` | person | `local` |
| `organization.siret` | organisation | `siret` |
| `organization.rnsr` | organisation | `nns` |
| `organization.code` | organisation | by format: 7 digits and a letter `uai`, 9 digits and a letter `nns`, anything else `local` |
| `organization.tvaintra` | organisation | `vat` |
| `organization.duns` | organisation | `duns` |
| `organization.ldapsupanncodeentite` | organisation | `local` |

Oscar's LDAP import writes `supannCodeEntite` to `organization.code`, not to
`ldapsupanncodeentite`. An identifier with the same type and value as an earlier one is left out.

## Keys (E03-REQ-05, E03-REQ-08, E03-REQ-12, E03-REQ-16, E03-REQ-19, E03-REQ-21)

| Record | `source_key` |
|---|---|
| project | `oscar:project:<project.id>` |
| work package | `oscar:workpackage:<workpackage.id>` |
| funding | `oscar:activity:<activity.id>` |
| person | `oscar:person:<person.id>` |
| organisation | `oscar:organization:<organization.id>` |
| file version | `oscar:contractdocument:<contractdocument.id>` |

Participation and organisation role keys are left to the tech design (E03 AD-30, E05 AD-49); they must be deterministic from Oscar ids and the mapped role (INV-8).
