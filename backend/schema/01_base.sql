-- Socle de base SegmentAI (PostgreSQL).
--
-- Ce fichier décrit les tables **opérationnelles** lues par l'API. Il est
-- idempotent : on peut le rejouer sur une base vide ou déjà initialisée.
-- Les objets analytiques (schéma main_gold, martes DuckDB) ne sont pas ici :
-- ils vivent dans l'entrepôt et ne sont pas nécessaires au fonctionnement de
-- l'application.

BEGIN;

-- ---------------------------------------------------------------------------
-- Offres d'emploi
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS publications (
    id                      serial PRIMARY KEY,
    nom_entreprise          varchar,
    date_publication        varchar,
    type_publication        varchar,
    montant_fcfa            integer,
    secteur                 varchar,
    ville                   varchar,
    titre                   text,
    date_publication_date   date,
    tenant_id               text NOT NULL DEFAULT 'malibaara',
    reference_id            text,
    content_key             text,
    source_run_id           text,
    first_seen_at           timestamp NOT NULL DEFAULT now(),
    last_seen_at            timestamp NOT NULL DEFAULT now(),
    is_active               boolean NOT NULL DEFAULT true
);

CREATE INDEX IF NOT EXISTS ix_publications_id
    ON publications (id);
CREATE INDEX IF NOT EXISTS ix_publications_tenant_active
    ON publications (tenant_id, is_active, date_publication_date DESC);
CREATE UNIQUE INDEX IF NOT EXISTS ux_publications_content_key
    ON publications (content_key) WHERE content_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS publications_archive (
    id                      serial PRIMARY KEY,
    reference_id            text,
    titre                   text,
    date_publication        text,
    nom_entreprise          text,
    scraped_at              timestamp DEFAULT now(),
    secteur                 text,
    source_url              text,
    source_page             integer,
    date_publication_date   date
);

CREATE INDEX IF NOT EXISTS ix_publications_archive_date
    ON publications_archive (date_publication_date DESC);

-- ---------------------------------------------------------------------------
-- Appels d'offres
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS tenders (
    id                      serial PRIMARY KEY,
    url                     text UNIQUE,
    title                   text,
    organization            text,
    category                text,
    city                    text,
    publication_date        text,
    deadline                text,
    created_at              timestamp DEFAULT CURRENT_TIMESTAMP,
    tenant_id               text NOT NULL DEFAULT 'malibaara',
    reference_id            text,
    content_key             text,
    source_run_id           text,
    first_seen_at           timestamp NOT NULL DEFAULT now(),
    last_seen_at            timestamp NOT NULL DEFAULT now(),
    is_active               boolean NOT NULL DEFAULT true
);

CREATE INDEX IF NOT EXISTS ix_tenders_tenant_active
    ON tenders (tenant_id, is_active, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tenders_content_key
    ON tenders (content_key) WHERE content_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS tenders_archive (
    id                      serial PRIMARY KEY,
    reference_id            text,
    titre                   text,
    date_publication        text,
    date_publication_date   date,
    organisation            text,
    scraped_at              timestamp DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_tenders_archive_date
    ON tenders_archive (date_publication_date DESC);

-- ---------------------------------------------------------------------------
-- Relation client
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS contrats (
    id                      serial PRIMARY KEY,
    nom_contrat             text NOT NULL UNIQUE,
    organisation            text NOT NULL,
    type                    text NOT NULL DEFAULT 'abonnement',
    objet                   text DEFAULT 'sponsoring',
    date_debut              date,
    date_fin                date,
    jobs_3ans               integer NOT NULL DEFAULT 0,
    tenders_3ans            integer NOT NULL DEFAULT 0,
    valeur_estimee          numeric NOT NULL DEFAULT 0,
    source_valeur           text NOT NULL DEFAULT 'estimee',
    statut                  text NOT NULL DEFAULT 'actif',
    note                    text,
    importe_le              timestamp NOT NULL DEFAULT now(),
    confidentiel            boolean NOT NULL DEFAULT false,
    jobs_12m                integer NOT NULL DEFAULT 0,
    tenders_12m             integer NOT NULL DEFAULT 0,
    taux_consommation       integer,
    tenant_id               text NOT NULL DEFAULT 'malibaara',
    archive                 boolean NOT NULL DEFAULT false
);

CREATE INDEX IF NOT EXISTS ix_contrats_tenant ON contrats (tenant_id, date_fin);

CREATE TABLE IF NOT EXISTS client_notes (
    id                      serial PRIMARY KEY,
    organisation            text NOT NULL,
    note_date               timestamp DEFAULT CURRENT_TIMESTAMP,
    auteur                  text,
    note                    text,
    tenant_id               text NOT NULL DEFAULT 'malibaara'
);

CREATE INDEX IF NOT EXISTS ix_client_notes_tenant
    ON client_notes (tenant_id, organisation);

CREATE TABLE IF NOT EXISTS client_campaigns (
    id                      serial PRIMARY KEY,
    organisation            text NOT NULL,
    campaign_name           text,
    channel                 text,
    send_date               timestamp DEFAULT CURRENT_TIMESTAMP,
    status                  text,
    opened                  boolean DEFAULT false,
    clicked                 boolean DEFAULT false,
    notes                   text,
    tenant_id               text NOT NULL DEFAULT 'malibaara'
);

CREATE TABLE IF NOT EXISTS client_reactivation_history (
    id                      serial PRIMARY KEY,
    organisation            text,
    action_date             timestamp DEFAULT CURRENT_TIMESTAMP,
    channel                 text,
    result                  text,
    notes                   text,
    tenant_id               text NOT NULL DEFAULT 'malibaara'
);

CREATE TABLE IF NOT EXISTS client_loss_history (
    id                      serial PRIMARY KEY,
    organisation            text,
    loss_date               date,
    reason                  text,
    tenant_id               text NOT NULL DEFAULT 'malibaara'
);

CREATE TABLE IF NOT EXISTS organisation_alias (
    id                      serial PRIMARY KEY,
    organisation_brut       text NOT NULL,
    organisation_canonique  text NOT NULL,
    statut                  text NOT NULL DEFAULT 'confirme',
    verifie_par             text,
    verifie_le              timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    preuve                  text,
    source                  text,
    created_at              timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS organisation_verification (
    id                      serial PRIMARY KEY,
    organisation            text NOT NULL,
    checked_on              date NOT NULL DEFAULT CURRENT_DATE,
    source                  text NOT NULL,
    result                  text NOT NULL,
    evidence_url            text,
    confidence              smallint NOT NULL DEFAULT 0
                            CHECK (confidence BETWEEN 0 AND 100),
    notes                   text,
    created_at              timestamptz NOT NULL DEFAULT now(),
    origin                  text NOT NULL DEFAULT 'humain',
    review                  text NOT NULL DEFAULT 'confirme',
    published_on            date,
    matched_name            text,
    tenant_id               text NOT NULL DEFAULT 'malibaara'
);

CREATE INDEX IF NOT EXISTS ix_org_verif_day
    ON organisation_verification (checked_on DESC);
CREATE INDEX IF NOT EXISTS ix_org_verif_org
    ON organisation_verification (lower(organisation));
CREATE INDEX IF NOT EXISTS ix_org_verif_review
    ON organisation_verification (review);
CREATE UNIQUE INDEX IF NOT EXISTS ux_org_verif_evidence
    ON organisation_verification (source, evidence_url);

CREATE TABLE IF NOT EXISTS sync_logs (
    id                      serial PRIMARY KEY,
    sync_date               timestamp,
    records                 integer,
    status                  varchar(50)
);

-- ---------------------------------------------------------------------------
-- Journalisation du socle de données
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ingestion_run (
    run_id          text PRIMARY KEY,
    tenant_id       text NOT NULL DEFAULT 'malibaara',
    source          text NOT NULL,
    status          text NOT NULL,
    started_at      timestamp,
    finished_at     timestamp,
    rows_read       integer NOT NULL DEFAULT 0,
    rows_written    integer NOT NULL DEFAULT 0,
    rows_rejected   integer NOT NULL DEFAULT 0,
    files_written   integer NOT NULL DEFAULT 0,
    input_digest    text,
    error           text
);

CREATE INDEX IF NOT EXISTS ix_ingestion_run_tenant_source
    ON ingestion_run (tenant_id, source, finished_at DESC);

CREATE TABLE IF NOT EXISTS tenant (
    tenant_id       text PRIMARY KEY,
    label           text NOT NULL,
    vertical        text NOT NULL,
    config_file     text NOT NULL,
    actif           boolean NOT NULL DEFAULT true,
    cree_le         timestamp NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS schema_migration (
    version         integer PRIMARY KEY,
    label           text NOT NULL,
    applied_at      timestamp NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Authentification (version interne)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS users (
    id              bigserial PRIMARY KEY,
    email           text NOT NULL,
    nom             text NOT NULL DEFAULT '',
    role            text NOT NULL DEFAULT 'lecture',
    password_hash   text NOT NULL,
    active          boolean NOT NULL DEFAULT true,
    created_at      timestamp NOT NULL DEFAULT now(),
    last_login_at   timestamp,
    CONSTRAINT users_email_unique UNIQUE (email),
    CONSTRAINT users_role_check CHECK (role IN ('admin', 'commercial', 'lecture'))
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);

COMMIT;
