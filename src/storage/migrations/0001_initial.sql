-- Schema planning for PostgreSQL / MySQL deployments.
-- The statements below create base tables and indexes optimized for
-- temporal queries and full text search workloads.

-- PostgreSQL version ------------------------------------------------------

CREATE TABLE IF NOT EXISTS announcements (
    id SERIAL PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    source_id VARCHAR(255) NOT NULL,
    source_url VARCHAR(1024),
    title TEXT,
    summary TEXT,
    content TEXT NOT NULL,
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    language VARCHAR(16),
    sentiment NUMERIC(5,4),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_at TIMESTAMPTZ NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    organization VARCHAR(255),
    announcement_type VARCHAR(100),
    importance_level VARCHAR(50),
    UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS idx_announcements_published_at ON announcements (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_announcements_fetched_at ON announcements (fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_announcements_source ON announcements (source);
CREATE INDEX IF NOT EXISTS idx_announcements_fulltext ON announcements USING GIN (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(content,'')));

CREATE TABLE IF NOT EXISTS news_articles (
    id SERIAL PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    source_id VARCHAR(255) NOT NULL,
    source_url VARCHAR(1024),
    title TEXT,
    summary TEXT,
    content TEXT NOT NULL,
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    language VARCHAR(16),
    sentiment NUMERIC(5,4),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_at TIMESTAMPTZ NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    author VARCHAR(255),
    section VARCHAR(100),
    location VARCHAR(100),
    keywords JSONB NOT NULL DEFAULT '[]'::jsonb,
    UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS idx_news_articles_published_at ON news_articles (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_articles_fetched_at ON news_articles (fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_articles_source ON news_articles (source);
CREATE INDEX IF NOT EXISTS idx_news_articles_fulltext ON news_articles USING GIN (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(content,'')));

CREATE TABLE IF NOT EXISTS public_opinions (
    id SERIAL PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    source_id VARCHAR(255) NOT NULL,
    source_url VARCHAR(1024),
    title TEXT,
    summary TEXT,
    content TEXT NOT NULL,
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    language VARCHAR(16),
    sentiment NUMERIC(5,4),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_at TIMESTAMPTZ NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    platform VARCHAR(100),
    author_handle VARCHAR(100),
    engagement_count BIGINT,
    sentiment_label VARCHAR(32),
    UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS idx_public_opinions_published_at ON public_opinions (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_public_opinions_fetched_at ON public_opinions (fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_public_opinions_source ON public_opinions (source);
CREATE INDEX IF NOT EXISTS idx_public_opinions_fulltext ON public_opinions USING GIN (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(content,'')));

CREATE TABLE IF NOT EXISTS risk_alerts (
    id SERIAL PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    source_id VARCHAR(255) NOT NULL,
    source_url VARCHAR(1024),
    title TEXT,
    summary TEXT,
    content TEXT NOT NULL,
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    language VARCHAR(16),
    sentiment NUMERIC(5,4),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_at TIMESTAMPTZ NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    risk_level VARCHAR(32),
    related_entities JSONB NOT NULL DEFAULT '[]'::jsonb,
    remediation_status VARCHAR(64),
    UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS idx_risk_alerts_published_at ON risk_alerts (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_risk_alerts_fetched_at ON risk_alerts (fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_risk_alerts_source ON risk_alerts (source);
CREATE INDEX IF NOT EXISTS idx_risk_alerts_fulltext ON risk_alerts USING GIN (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(content,'')));

-- MySQL version -----------------------------------------------------------

-- Replace JSONB with JSON and TIMESTAMPTZ with DATETIME(6) in MySQL deployments.
-- FULLTEXT indexes operate on title and content columns.

CREATE TABLE IF NOT EXISTS announcements_mysql (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    source_id VARCHAR(255) NOT NULL,
    source_url VARCHAR(1024),
    title TEXT,
    summary TEXT,
    content LONGTEXT NOT NULL,
    tags JSON NOT NULL,
    categories JSON NOT NULL,
    language VARCHAR(16),
    sentiment DECIMAL(5,4),
    metadata JSON NOT NULL,
    published_at DATETIME(6) NOT NULL,
    fetched_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    organization VARCHAR(255),
    announcement_type VARCHAR(100),
    importance_level VARCHAR(50),
    UNIQUE KEY uq_announcements_mysql_source (source, source_id),
    INDEX idx_announcements_mysql_published_at (published_at),
    INDEX idx_announcements_mysql_fetched_at (fetched_at),
    FULLTEXT INDEX ftx_announcements_mysql_text (title, content)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS news_articles_mysql LIKE announcements_mysql;
ALTER TABLE news_articles_mysql
    ADD COLUMN author VARCHAR(255) NULL AFTER updated_at,
    ADD COLUMN section VARCHAR(100) NULL AFTER author,
    ADD COLUMN location VARCHAR(100) NULL AFTER section,
    ADD COLUMN keywords JSON NOT NULL AFTER location,
    DROP INDEX ftx_announcements_mysql_text,
    ADD FULLTEXT INDEX ftx_news_articles_mysql_text (title, content);

CREATE TABLE IF NOT EXISTS public_opinions_mysql LIKE announcements_mysql;
ALTER TABLE public_opinions_mysql
    ADD COLUMN platform VARCHAR(100) NULL AFTER updated_at,
    ADD COLUMN author_handle VARCHAR(100) NULL AFTER platform,
    ADD COLUMN engagement_count BIGINT NULL AFTER author_handle,
    ADD COLUMN sentiment_label VARCHAR(32) NULL AFTER engagement_count,
    DROP INDEX ftx_announcements_mysql_text,
    ADD FULLTEXT INDEX ftx_public_opinions_mysql_text (title, content);

CREATE TABLE IF NOT EXISTS risk_alerts_mysql LIKE announcements_mysql;
ALTER TABLE risk_alerts_mysql
    ADD COLUMN risk_level VARCHAR(32) NULL AFTER updated_at,
    ADD COLUMN related_entities JSON NOT NULL AFTER risk_level,
    ADD COLUMN remediation_status VARCHAR(64) NULL AFTER related_entities,
    DROP INDEX ftx_announcements_mysql_text,
    ADD FULLTEXT INDEX ftx_risk_alerts_mysql_text (title, content);
