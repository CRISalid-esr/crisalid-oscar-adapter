-- Synthetic Oscar rows for the paris1 plugin tests. No real data (INV-4): only Oscar reference
-- labels (activity types, currencies, document types, disciplines) and invented records.
--
-- Activity type tree (nested set): 1 Subventions (root, 1-4) > 2 ANR (2-3); 3 Prestations (5-6).
-- Projects: 1 Alpha (200 + 101, blank acronym, disciplines), 2 Beta (103 + 106),
-- 3 Gamma (unmapped currency, amount without currency), 4 Delta (no activity in scope).

INSERT INTO activitytype (id, status, label, lft, rgt) VALUES
    (1, 1, 'Subventions', 1, 4),
    (2, 1, 'ANR', 2, 3),
    (3, 1, 'Prestations', 5, 6);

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
