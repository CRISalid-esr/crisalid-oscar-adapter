# crisalid-oscar-adapter: intent

## What this repository is

A public GitHub repository that gives institutions what they need to expose their Oscar research project data in a common target model, ready to be imported into the CRISalid knowledge graph.

It is not the import pipeline. The pipeline is an Airflow DAG maintained in [crisalid-directory-bridge](https://github.com/CRISalid-esr/crisalid-directory-bridge), which reads the target model and feeds the graph. This repository covers everything upstream of that DAG.

## What it provides

1. **The target model.** The schema of an intermediate database that every institution fills in the same way, whatever its use of Oscar.
2. **Common code.** The building blocks that are reusable across institutions: reading Oscar, writing to the intermediate database, detecting changes, running refreshes.
3. **A place for institution-specific logic.** Each institution implements its own transformation from its Oscar data to the target model, as code. It can publish that code in this repository or keep it private.

## Why institution logic is code, not configuration

Institutions use Oscar in ways too different to be described by a mapping file:

- the meaning given to projects versus activities;
- typologies;
- the kinds of projects managed and their granularity;
- how fields are used and named.

The common code must therefore offer a framework in which an institution writes its own logic, not a set of options to tune.

## Why an intermediate database

- **Decoupling.** The DAG depends on the target model only, never on Oscar's internal schema or on an institution's conventions.
- **Security.** The primary Oscar database is not accessible to the DAG or to CRISalid. Only the intermediate database is exposed.

## Relation to the graph target format

crisalid-oscar-adapter (COA) does not load data into the graph: that is the job of crisalid-directory-bridge (CDB). But the closer COA's data format is to the graph's target format, the less work remains for CDB. The target model must therefore be designed with the graph model in view.

## Freshness

The intermediate database must stay close to real time through frequent refreshes. Creations, updates and deletions in Oscar must all be reflected.

## Data augmentation and extraction with an LLM

In some cases, fields required by the target model are missing from Oscar's structured data. They must then be reconstructed by opening the files attached to Oscar records and sending them to an LLM, used here as a data augmentation and extraction service. The LLM is reached through ILaaS, with an OpenAI-compatible API.

## Constraints

- Oscar is a PHP (Zend) application. This project is a separate program and changes nothing in Oscar.
- The Oscar database is read, never written.
- Private institution logic must remain possible without forking the common code.

## References

- **Graph target:** [Modélisation des projets](https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1676804099/Mod%C3%A9lisation+des+projets) describes how projects are modelled in the graph.
- **Oscar source:** [Ajout des données OSCAR Paris 1 dans IKG - Projects, contributions, fundings](https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1814593557/Ajout+des+donn%C3%A9es+OSCAR+Paris+1+dans+IKG+-+Projects+contributions+fundings) describes the Oscar data and its mapping for Paris 1.
- **Organisations:** [Fusion des organisations venues d'OSCAR](https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1779662868/Fusion+des+organisations+venues+d+OSCAR) covers a specific difficulty: matching organisations coming from Oscar with those already in the graph.

### Oscar source code

Repository: [git.unicaen.fr/open-source/oscar](https://git.unicaen.fr/open-source/oscar) (branch `master`). The elements that help understand Oscar's data model:

- **Doctrine entities:** [`module/Oscar/src/Oscar/Entity/`](https://git.unicaen.fr/open-source/oscar/-/tree/master/module/Oscar/src/Oscar/Entity) is the reference definition of the model. The entities most relevant here:
  - projects and activities: `Project`, `Activity`, `ActivityType`, `ActivityDate`, `DateType`, `WorkPackage`, `WorkPackagePerson`;
  - persons and their roles: `Person`, `Role`, `ActivityPerson`, `ProjectMember`;
  - organisations and their roles: `Organization`, `OrganizationType`, `OrganizationRole`, `ActivityOrganization`, `ProjectPartner`;
  - funding: `ActivityPayment`, `Currency`;
  - classification: `Discipline`;
  - files: `ContractDocument`, `TypeDocument`;
  - change tracking: `TraitTrackable`.
- **Database creation script:** [`install/oscar-install.sql`](https://git.unicaen.fr/open-source/oscar/-/blob/master/install/oscar-install.sql).
- **Database schema diagram:** [`doc/schema_bdd.png`](https://git.unicaen.fr/open-source/oscar/-/blob/master/doc/schema_bdd.png), to be checked against the entities, which are the reference.
- **Activity import and export:** [`doc/activity-import.md`](https://git.unicaen.fr/open-source/oscar/-/blob/master/doc/activity-import.md) and [`doc/activities-export.md`](https://git.unicaen.fr/open-source/oscar/-/blob/master/doc/activities-export.md).
- **Connectors for persons and organisations:** [`doc/connectors.md`](https://git.unicaen.fr/open-source/oscar/-/blob/master/doc/connectors.md) and [`doc/connectors-db.md`](https://git.unicaen.fr/open-source/oscar/-/blob/master/doc/connectors-db.md).

## Open questions for the brief

- How close to the graph target format can the target model be, and which transformations are left to CDB?
- For organisations, which part of the matching work belongs in COA and which in CDB or the graph?

- What does the target model contain, and how is it versioned?
- How does an institution plug in its logic, and how does private logic coexist with the public repository?
- How are changes and deletions detected, and how often can refreshes run?
- Which fields justify LLM augmentation or extraction, from which files, and how are cost, reliability and traceability of LLM-produced values handled?
- How is LLM work kept compatible with frequent refreshes (avoiding reprocessing unchanged files)?
- What are the confidentiality constraints on files sent to the LLM?
