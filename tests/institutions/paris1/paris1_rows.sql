-- Synthetic Oscar rows for the paris1 plugin tests. No real data (INV-4): only Oscar reference
-- labels (activity types, currencies, document types, disciplines) and invented records.
--
-- Activity type tree (nested set): 1 Subventions (root, 1-4) > 2 ANR (2-3); 3 Prestations (5-6);
--   4 Appels à projets internes (root, 7-10) > 5 Appel synthétique (8-9), without activities.
-- Left out by their type alone: activity 11 (Prestations) and activity 14 (no type).
-- Projects: 1 Alpha (200 + 101, blank acronym, disciplines), 2 Beta (103 + 106),
-- 3 Gamma (unmapped currency, amount without currency), 4 Delta (no activity in scope).
--
-- People and organisations, all on activity 2 (Alpha phase 2) or project 1 unless noted:
-- Persons: 1 Ada (login; PI on activities 1, 2 and project 1, manager on 2 with no end),
--   2 Blaise (no login; member), 3 Carl (unmapped role only), 4 Dora (deleted or dirty links).
-- Work packages: 1 (live, on activity 2), 2 (status 0), 3 (no activity), 4 (activity 7, out).
-- Work package persons: 1 Ada (PI and manager on activity 2), 2 Carl (no mapped role),
--   3 no person, 4 Blaise (status 0), 5 Ada on the deleted work package 2.
-- Organisations: 12 lab > 11 university (every identifier) > 10 grand établissement;
--   20 and 21 parent each other; 30 only a projectpartner; 31 an unmapped role; 32 a
--   status 0 link.
-- Organisation links: 1 lab "Composante de gestion" (open end), 2 agency 20 "Financeur"
--   (null status), then an unmapped role, status 0, a null organisation, an out-of-scope
--   activity; 8 lab "Composante responsable", 9 lab "Tutelle gestionnaire".

INSERT INTO activitytype (id, status, label, lft, rgt) VALUES
    (1, 1, 'Subventions', 1, 4),
    (2, 1, 'ANR', 2, 3),
    (3, 1, 'Prestations', 5, 6),
    (4, 1, 'Appels à projets internes', 7, 10),
    (5, 1, 'Appel synthétique', 8, 9);

INSERT INTO currency (id, status, label, symbol) VALUES
    (1, 1, 'Euro', '€'),
    (2, 1, 'Dollars', '$'),
    (3, 1, 'Couronne', 'kr');

INSERT INTO typedocument (id, status, label) VALUES
    (1, 1, 'Contrat signé'),
    (2, 1, 'Annexe');

INSERT INTO discipline (id, label, centaureid) VALUES
    (1, 'SH1_10 - Marchés et organisations', NULL),
    (2, 'SH2', NULL),
    (3, 'Libre', NULL);

INSERT INTO project (id, code, acronym, label, description) VALUES
    (1, 'ALPHA', '  ', 'Projet Alpha', 'Projet synthétique.'),
    (2, 'BETA', 'BET', 'Projet Beta', NULL),
    (3, NULL, NULL, 'Projet Gamma', NULL),
    (4, NULL, NULL, 'Projet Delta', NULL);
INSERT INTO project_discipline (project_id, discipline_id) VALUES (1, 1), (1, 2);

INSERT INTO activity (id, status, label, oscarnum, datestart, dateend, amount, project_id,
                      activitytype_id, currency_id) VALUES
    -- In scope
    (1, 200, 'Alpha phase 1', '2020DRI00001', '2020-01-01', '2022-12-31', 1000, 1, 2, 1),
    (2, 101, 'Alpha phase 2', '2021DRI00002', '2021-06-01', '2025-05-31', 1234.565, 1, 1, 1),
    (3, 103, 'Beta dépôt', ' ', '2026-01-01', '2028-12-31', 5000, 2, 1, 1),
    (4, 106, 'Beta accord', '2026DRI00004', '2026-02-01', '2029-01-31', 10000, 2, 2, 2),
    (5, 101, 'Gamma couronne', NULL, NULL, NULL, 700, 3, 1, 3),
    (6, 101, 'Gamma sans devise', NULL, NULL, NULL, 300, 3, 1, NULL),
    -- Out of scope
    (7, 102, 'Delta brouillon', NULL, NULL, NULL, NULL, 4, 1, NULL),
    (8, NULL, 'Delta sans statut', NULL, NULL, NULL, NULL, 4, 2, NULL),
    (9, 0, 'Delta statut 0 a', NULL, NULL, NULL, NULL, 4, 1, NULL),
    (10, 0, 'Delta statut 0 b', NULL, NULL, NULL, NULL, 4, 1, NULL),
    (11, 101, 'Prestation', NULL, NULL, NULL, NULL, 4, 3, NULL),
    (12, 0, 'Prestation statut 0', NULL, NULL, NULL, NULL, 4, 3, NULL),
    (13, 101, 'Sans projet', NULL, NULL, NULL, NULL, NULL, 1, NULL),
    (14, 101, 'Sans type', NULL, NULL, NULL, NULL, 4, NULL, NULL);
INSERT INTO activity_discipline (activity_id, discipline_id) VALUES (2, 1), (2, 3);

INSERT INTO contractdocument (id, grant_id, typedocument_id, path, filename, filetypemime,
                              filesize, version, dateupdoad, private, location, status) VALUES
    (1, 2, 1, 'documents/alpha-contrat-v1.pdf', 'alpha-contrat.pdf', 'application/pdf', 2048, 1,
        '2026-03-15 09:30:00', NULL, 'local', 1),
    (2, 2, 2, 'documents/alpha-annexe-v1.pdf', 'alpha-annexe.pdf', 'application/pdf', 1024, 1,
        '2026-03-16 10:00:00', false, 'local', 3),
    (3, 2, 1, 'https://docs.example.org/alpha', NULL, NULL, NULL, 1, NULL, false,
        'url', 1),
    (4, 2, 1, 'documents/alpha-contrat-v0.pdf', 'alpha-contrat.pdf', 'application/pdf', 2000, 0,
        '2026-03-01 09:00:00', false, 'local', 5),
    (5, 11, 1, 'documents/prestation.pdf', 'prestation.pdf', 'application/pdf', 10, 1,
        NULL, false, 'local', 1);

INSERT INTO user_role (id, role_id, principal) VALUES
    (1, 'Responsable scientifique', true),
    (2, 'Membre de l''équipe scientifique du projet', false),
    (3, 'Manager de projet', false),
    (4, 'Chargé de valorisation', false);

INSERT INTO organizationrole (id, status, label, principal) VALUES
    (1, 1, 'Financeur', true),
    (2, 1, 'Composante de gestion', false),
    (3, 1, 'Laboratoire', false),
    (4, 1, 'Composante responsable', false),
    (5, 1, 'Tutelle gestionnaire', false);

INSERT INTO organizationtype (id, status, label) VALUES
    (1, 1, 'Université'),
    (2, 1, 'Agence');

INSERT INTO person (id, status, firstname, lastname, email, ladaplogin) VALUES
    (1, 1, 'Ada', 'Lovelace', 'ada@example.org', ' alovelace '),
    (2, 1, 'Blaise', 'Pascal', NULL, '  '),
    (3, 1, 'Carl', 'Gauss', NULL, 'cgauss'),
    (4, 0, 'Dora', 'Maar', NULL, 'dmaar');

INSERT INTO organization (id, status, fullname, shortname, code, city, codepays, url, rnsr,
                          siret, tvaintra, duns, ldapsupanncodeentite, parent_id,
                          typeobj_id) VALUES
    (10, 1, 'Grand établissement synthétique', 'GES', NULL, NULL, NULL, NULL, NULL,
        NULL, NULL, NULL, NULL, NULL, NULL),
    (11, 1, 'Université synthétique', 'US', ' 0750000A ', 'Paris', 'fr',
        'https://univ.example.org', '200000000X', ' 12345678900011 ', 'FR00123456789',
        '123456789', 'UNIV', 10, 1),
    (12, 1, NULL, 'LABO', '', NULL, NULL, NULL, '  ', NULL, NULL, NULL, 'U01', 11, NULL),
    (20, 1, 'Agence A', NULL, NULL, NULL, 'de', NULL, NULL, NULL, NULL, NULL, NULL, 21, 2),
    (21, 1, 'Agence B', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 20, 2),
    (30, 1, 'Partenaire de projet', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
        NULL, NULL, NULL),
    (31, 1, 'Rôle non mappé', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
        NULL, NULL),
    (32, 1, 'Lien supprimé', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
        NULL, NULL);

INSERT INTO activityperson (id, status, datestart, dateend, person_id, activity_id,
                            roleobj_id) VALUES
    (1, 1, '2020-01-01 00:00:00', '2022-12-31 00:00:00', 1, 1, 1),
    (2, 1, '2021-06-01 00:30:00', '2025-05-31 23:30:00', 1, 2, 1),
    (3, NULL, '2021-06-01 00:30:00', NULL, 1, 2, 3),
    (4, 1, NULL, NULL, 2, 2, 2),
    (5, 1, NULL, NULL, 3, 2, 4),
    (6, 0, NULL, NULL, 4, 2, 1),
    (7, 1, NULL, NULL, NULL, 2, 1),
    (8, 1, NULL, NULL, 4, 2, NULL),
    (9, 1, NULL, NULL, 4, 7, 1);

INSERT INTO projectmember (id, status, datestart, dateend, person_id, project_id,
                           roleobj_id) VALUES
    (1, 1, '2019-09-01 00:00:00', '2026-06-30 00:00:00', 1, 1, 1),
    (2, 1, NULL, NULL, 3, 1, 4),
    (3, 0, NULL, NULL, 4, 1, 1),
    (4, 1, NULL, NULL, 4, 4, 1);

INSERT INTO workpackage (id, status, activity_id, code, label, description, datestart,
                         dateend) VALUES
    (1, 1, 2, 'WP1', 'Collecte', 'Lot synthétique.', '2021-06-01', '2023-05-31'),
    (2, 0, 2, 'WP2', 'Lot supprimé', NULL, NULL, NULL),
    (3, 1, NULL, 'WP3', 'Lot sans activité', NULL, NULL, NULL),
    (4, 1, 7, 'WP4', 'Lot hors périmètre', NULL, NULL, NULL);

INSERT INTO workpackageperson (id, status, workpackage_id, person_id, duration) VALUES
    (1, 1, 1, 1, 120),
    (2, 1, 1, 3, 10),
    (3, 1, 1, NULL, 10),
    (4, 0, 1, 2, 10),
    (5, 1, 2, 1, 10);

INSERT INTO activityorganization (id, status, datestart, dateend, organization_id,
                                  activity_id, roleobj_id) VALUES
    (1, 1, '2021-06-01 00:30:00', NULL, 12, 2, 2),
    (2, NULL, '2021-05-01 10:00:00', '2025-05-31 23:30:00', 20, 2, 1),
    (3, 1, NULL, NULL, 31, 2, 3),
    (4, 0, NULL, NULL, 32, 2, 1),
    (5, 1, NULL, NULL, NULL, 2, 1),
    (6, 1, NULL, NULL, 32, 2, NULL),
    (7, 1, NULL, NULL, 32, 7, 1),
    (8, 1, NULL, NULL, 12, 2, 4),
    (9, 1, NULL, NULL, 12, 2, 5);

INSERT INTO projectpartner (id, status, organization_id, project_id, roleobj_id) VALUES
    (1, 1, 30, 1, 1);
