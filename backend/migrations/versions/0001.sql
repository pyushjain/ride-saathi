-- Immutable initial PostgreSQL schema.

CREATE TABLE users (
	id UUID NOT NULL,
	firebase_uid VARCHAR(128) NOT NULL,
	email VARCHAR(320),
	email_verified BOOLEAN NOT NULL,
	display_name VARCHAR(80),
	photo_url VARCHAR(2048),
	preferred_language VARCHAR(2) NOT NULL,
	onboarding_step VARCHAR(12) NOT NULL,
	onboarding_completed_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (preferred_language IN ('en','hi','te')),
	CHECK (onboarding_step IN ('profile','home','saved_places','completed')),
	CHECK ((onboarding_step = 'completed') = (onboarding_completed_at IS NOT NULL)),
	CHECK (display_name IS NULL OR (length(trim(display_name)) BETWEEN 1 AND 80))
);

CREATE UNIQUE INDEX users_firebase_uid_uq ON users (firebase_uid);

CREATE TABLE place_sessions (
	user_id UUID NOT NULL,
	token VARCHAR(64) NOT NULL,
	provider VARCHAR(32) NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (user_id, token),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_place_sessions_expires_at ON place_sessions (expires_at);

CREATE TABLE saved_places (
	id UUID NOT NULL,
	user_id UUID NOT NULL,
	type VARCHAR(6) NOT NULL,
	label VARCHAR(60) NOT NULL,
	provider VARCHAR(32) NOT NULL,
	provider_place_id VARCHAR(512) NOT NULL,
	formatted_address VARCHAR(1024) NOT NULL,
	latitude DOUBLE PRECISION NOT NULL,
	longitude DOUBLE PRECISION NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (type IN ('HOME','CUSTOM')),
	CHECK (type != 'HOME' OR label = 'Home'),
	CHECK (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180),
	CHECK (length(trim(label)) BETWEEN 1 AND 60),
	CHECK (length(trim(formatted_address)) BETWEEN 1 AND 1024),
	CHECK (length(trim(provider_place_id)) > 0 AND length(provider_place_id) <= 512),
	CHECK (provider IN ('google','ola')),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX saved_places_one_home_per_user ON saved_places (user_id) WHERE type = 'HOME';

CREATE INDEX saved_places_user_type_order ON saved_places (user_id, type, created_at, id);
