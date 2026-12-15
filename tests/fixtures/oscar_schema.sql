-- Fixture Oscar schema: exactly the tables and columns that coa.oscar maps (AD-23, E02-REQ-26).
-- Types follow the Doctrine entities of Oscar (module/Oscar/src/Oscar/Entity/) and Doctrine's
-- PostgreSQL mapping: string -> varchar(255) unless a length is set, text and object -> text,
-- datetime -> timestamp(0) without time zone, float -> double precision. Primary keys use
-- Doctrine's <table>_id_seq sequences, which Doctrine fills itself (no column default).
-- No data here; tests insert synthetic rows.

CREATE SEQUENCE discipline_id_seq;
CREATE TABLE discipline (
    id integer NOT NULL PRIMARY KEY,
    label varchar(128) NOT NULL,
    centaureid varchar(10)
);

CREATE SEQUENCE user_role_id_seq;
CREATE TABLE user_role (
    id integer NOT NULL PRIMARY KEY,
    role_id varchar(255) NOT NULL UNIQUE,
    principal boolean NOT NULL DEFAULT false,
    parent_id integer REFERENCES user_role (id)
);

CREATE SEQUENCE organizationrole_id_seq;
CREATE TABLE organizationrole (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    label varchar(255) NOT NULL UNIQUE,
    principal boolean NOT NULL DEFAULT false
);

CREATE SEQUENCE organizationtype_id_seq;
CREATE TABLE organizationtype (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    label varchar(255),
    root_id integer REFERENCES organizationtype (id)
);

CREATE SEQUENCE activitytype_id_seq;
CREATE TABLE activitytype (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    label varchar(255),
    lft integer NOT NULL,
    rgt integer NOT NULL
);

CREATE SEQUENCE typedocument_id_seq;
CREATE TABLE typedocument (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    label varchar(255) NOT NULL
);

CREATE SEQUENCE currency_id_seq;
CREATE TABLE currency (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    label varchar(20) NOT NULL,
    symbol varchar(4) NOT NULL
);

CREATE SEQUENCE person_id_seq;
CREATE TABLE person (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    firstname varchar(255),
    lastname varchar(255),
    email varchar(255),
    ladaplogin varchar(255)
);

CREATE SEQUENCE organization_id_seq;
CREATE TABLE organization (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    fullname varchar(255),
    shortname varchar(128),
    code varchar(255),
    city varchar(255),
    codepays varchar(2),
    url varchar(255),
    rnsr varchar(255),
    siret varchar(255),
    tvaintra varchar(255),
    duns varchar(255),
    ldapsupanncodeentite varchar(255),
    parent_id integer REFERENCES organization (id),
    typeobj_id integer REFERENCES organizationtype (id)
);

CREATE SEQUENCE project_id_seq;
CREATE TABLE project (
    id integer NOT NULL PRIMARY KEY,
    code varchar(48),
    acronym varchar(255),
    label varchar(255) NOT NULL,
    description text,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone
);

CREATE SEQUENCE activity_id_seq;
CREATE TABLE activity (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    label varchar(255),
    description text,
    oscarnum varchar(20),
    codeeotp varchar(64),
    datestart date,
    dateend date,
    datesigned date,
    amount double precision,
    numbers text,
    project_id integer REFERENCES project (id),
    activitytype_id integer REFERENCES activitytype (id),
    currency_id integer REFERENCES currency (id)
);
COMMENT ON COLUMN activity.numbers IS '(DC2Type:object)';

CREATE TABLE activity_discipline (
    activity_id integer NOT NULL REFERENCES activity (id) ON DELETE CASCADE,
    discipline_id integer NOT NULL REFERENCES discipline (id) ON DELETE CASCADE,
    PRIMARY KEY (activity_id, discipline_id)
);

CREATE TABLE project_discipline (
    project_id integer NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    discipline_id integer NOT NULL REFERENCES discipline (id) ON DELETE CASCADE,
    PRIMARY KEY (project_id, discipline_id)
);

CREATE SEQUENCE activityperson_id_seq;
CREATE TABLE activityperson (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    main boolean,
    role varchar(255),
    datestart timestamp(0) without time zone,
    dateend timestamp(0) without time zone,
    person_id integer REFERENCES person (id),
    activity_id integer REFERENCES activity (id),
    roleobj_id integer REFERENCES user_role (id)
);

CREATE SEQUENCE projectmember_id_seq;
CREATE TABLE projectmember (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    main boolean,
    role varchar(255),
    datestart timestamp(0) without time zone,
    dateend timestamp(0) without time zone,
    person_id integer REFERENCES person (id),
    project_id integer REFERENCES project (id),
    roleobj_id integer REFERENCES user_role (id)
);

CREATE SEQUENCE activityorganization_id_seq;
CREATE TABLE activityorganization (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    main boolean,
    role varchar(255),
    datestart timestamp(0) without time zone,
    dateend timestamp(0) without time zone,
    organization_id integer REFERENCES organization (id),
    activity_id integer REFERENCES activity (id),
    roleobj_id integer REFERENCES organizationrole (id)
);

CREATE SEQUENCE projectpartner_id_seq;
CREATE TABLE projectpartner (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    main boolean,
    role varchar(255),
    datestart timestamp(0) without time zone,
    dateend timestamp(0) without time zone,
    organization_id integer REFERENCES organization (id),
    project_id integer REFERENCES project (id),
    roleobj_id integer REFERENCES organizationrole (id)
);

CREATE SEQUENCE contractdocument_id_seq;
CREATE TABLE contractdocument (
    id integer NOT NULL PRIMARY KEY,
    grant_id integer REFERENCES activity (id),
    typedocument_id integer REFERENCES typedocument (id),
    path varchar(255) NOT NULL,
    filename varchar(255),
    filetypemime varchar(255),
    filesize integer,
    version integer,
    dateupdoad timestamp(0) without time zone,
    private boolean,
    location varchar(255) NOT NULL DEFAULT 'local',
    status integer NOT NULL DEFAULT 1
);

CREATE SEQUENCE workpackage_id_seq;
CREATE TABLE workpackage (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    activity_id integer REFERENCES activity (id),
    code varchar(255) NOT NULL,
    label varchar(255) NOT NULL,
    description text,
    datestart date,
    dateend date
);

CREATE SEQUENCE workpackageperson_id_seq;
CREATE TABLE workpackageperson (
    id integer NOT NULL PRIMARY KEY,
    status integer,
    datecreated timestamp(0) without time zone,
    dateupdated timestamp(0) without time zone,
    datedeleted timestamp(0) without time zone,
    workpackage_id integer REFERENCES workpackage (id),
    person_id integer REFERENCES person (id),
    duration integer NOT NULL
);
