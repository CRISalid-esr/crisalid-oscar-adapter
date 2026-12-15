-- Synthetic Oscar rows for the stub plugin and the read-model tests. No real data (INV-4).
-- Covers: an organisation parent, a participation through an activity (funding_key),
-- a work package, an attached file with an upload time, and an activity without a project.

INSERT INTO organizationtype (id, status, label) VALUES (1, 1, 'Laboratoire');
INSERT INTO organizationrole (id, status, label, principal) VALUES
    (1, 1, 'Financeur', false),
    (2, 1, 'Partenaire', false);
INSERT INTO user_role (id, role_id, principal, parent_id) VALUES
    (1, 'Responsable scientifique', true, NULL),
    (2, 'Membre', false, NULL);
INSERT INTO currency (id, status, label, symbol) VALUES (1, 1, 'Euro', '€');
INSERT INTO typedocument (id, status, label) VALUES (1, 1, 'Dossier déposé');
INSERT INTO activitytype (id, status, label, lft, rgt) VALUES (1, 1, 'Recherche', 1, 2);
INSERT INTO discipline (id, label, centaureid) VALUES (1, 'Discipline exemple', 'D01');

INSERT INTO organization (id, status, fullname, shortname, code, city, codepays, url, rnsr,
                          siret, parent_id, typeobj_id) VALUES
    (1, 1, 'Université Exemple', 'UEX', '0000000A', 'Exempleville', 'FR', 'https://u.example',
        NULL, '00000000000001', NULL, NULL),
    (2, 1, 'Laboratoire Exemple', 'LEX', NULL, 'Exempleville', 'FR', NULL, '000000000X',
        NULL, 1, 1),
    (3, 1, 'Agence Exemple de Financement', 'AEF', NULL, NULL, 'FR', NULL, NULL, NULL,
        NULL, NULL);

INSERT INTO person (id, status, firstname, lastname, email, ladaplogin) VALUES
    (1, 1, 'Alice', 'Exemple', 'alice@example.org', 'aexemple'),
    (2, 1, 'Bruno', 'Essai', NULL, NULL);

INSERT INTO project (id, code, acronym, label, description, datecreated) VALUES
    (1, 'ALPHA', 'ALP', 'Projet Alpha', 'Projet synthétique.', '2026-01-10 08:00:00'),
    (2, 'BETA', NULL, 'Projet Beta', NULL, NULL);
INSERT INTO project_discipline (project_id, discipline_id) VALUES (1, 1);

INSERT INTO activity (id, status, label, oscarnum, datestart, dateend, amount, numbers,
                      project_id, activitytype_id, currency_id) VALUES
    (1, 101, 'Financement Alpha', '2026DRI00001', '2026-02-01', '2029-01-31', 120000.5,
        'a:0:{}', 1, 1, 1),
    (2, 101, 'Financement Beta', '2026DRI00002', NULL, NULL, NULL, NULL, 2, NULL, NULL),
    (3, 101, 'Activité sans projet', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO activity_discipline (activity_id, discipline_id) VALUES (1, 1);

INSERT INTO workpackage (id, status, activity_id, code, label, datestart, dateend) VALUES
    (1, 1, 1, 'WP1', 'Lot de travail 1', '2026-02-01', '2027-01-31');
INSERT INTO workpackageperson (id, status, workpackage_id, person_id, duration) VALUES
    (1, 1, 1, 1, 120);

INSERT INTO activityperson (id, status, main, role, datestart, dateend, person_id, activity_id,
                            roleobj_id) VALUES
    (1, 1, true, NULL, '2026-07-01 12:00:00', NULL, 1, 1, 1),
    (2, 1, false, NULL, NULL, NULL, 2, 2, 2),
    (3, 1, false, NULL, NULL, NULL, 2, 3, 2);
INSERT INTO projectmember (id, status, person_id, project_id, roleobj_id) VALUES (1, 1, 1, 1, 1);

INSERT INTO activityorganization (id, status, main, organization_id, activity_id,
                                  roleobj_id) VALUES
    (1, 1, false, 3, 1, 1),
    (2, 1, false, 2, 2, 2);
INSERT INTO projectpartner (id, status, organization_id, project_id, roleobj_id) VALUES
    (1, 1, 2, 1, 2);

INSERT INTO contractdocument (id, grant_id, typedocument_id, path, filename, filetypemime,
                              filesize, version, dateupdoad, private, location, status) VALUES
    (1, 1, 1, 'documents/2026/alpha-v1.pdf', 'alpha.pdf', 'application/pdf', 2048, 1,
        '2026-03-15 09:30:00', true, 'local', 1);
