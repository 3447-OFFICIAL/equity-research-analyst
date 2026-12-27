CREATE TABLE IF NOT EXISTS companies (
    id BIGSERIAL PRIMARY KEY,
    ticker VARCHAR(16) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    sector VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS filings (
    id BIGSERIAL PRIMARY KEY,
    company_id BIGINT NOT NULL REFERENCES companies(id),
    accession_number VARCHAR(64) UNIQUE,
    form_type VARCHAR(16) NOT NULL,
    filing_date DATE,
    revenue NUMERIC,
    net_income NUMERIC,
    risk_factors TEXT,
    mda TEXT,
    raw_source_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transcript_chunks (
    id BIGSERIAL PRIMARY KEY,
    company_id BIGINT REFERENCES companies(id),
    transcript_date DATE,
    speaker VARCHAR(255),
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding_id VARCHAR(255),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'viewer',
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS reports (
    id BIGSERIAL PRIMARY KEY,
    task_id VARCHAR(128) UNIQUE NOT NULL,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ticker VARCHAR(16) NOT NULL,
    cik VARCHAR(10) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    recommendation VARCHAR(16),
    confidence NUMERIC,
    rounds INTEGER,
    committee_feedback TEXT,
    error_message TEXT,
    result_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS citations (
    id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    claim_text TEXT NOT NULL,
    quote TEXT,
    source_document VARCHAR(128),
    section_name VARCHAR(128),
    chunk_id VARCHAR(255),
    confidence NUMERIC
);

CREATE TABLE IF NOT EXISTS financial_metrics (
    id BIGSERIAL PRIMARY KEY,
    company_id BIGINT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    metric_name VARCHAR(128) NOT NULL,
    value NUMERIC NOT NULL,
    period_end_date DATE NOT NULL,
    filing_type VARCHAR(10) NOT NULL,
    source VARCHAR(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS portfolios (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS portfolio_assets (
    id BIGSERIAL PRIMARY KEY,
    portfolio_id BIGINT REFERENCES portfolios(id) ON DELETE CASCADE,
    ticker VARCHAR(16) NOT NULL,
    weight NUMERIC NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_filings_company_form ON filings(company_id, form_type);
CREATE INDEX IF NOT EXISTS idx_transcript_chunks_company ON transcript_chunks(company_id);
CREATE INDEX IF NOT EXISTS idx_reports_user_id ON reports(user_id);
CREATE INDEX IF NOT EXISTS idx_reports_ticker ON reports(ticker);
CREATE INDEX IF NOT EXISTS idx_citations_report_id ON citations(report_id);
CREATE INDEX IF NOT EXISTS idx_citations_chunk_id ON citations(chunk_id);
CREATE INDEX IF NOT EXISTS idx_financial_metrics_name ON financial_metrics(metric_name);

-- No hardcoded default password. Seed an admin account explicitly with:
--   ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD='...' python -m backend.database.seed
