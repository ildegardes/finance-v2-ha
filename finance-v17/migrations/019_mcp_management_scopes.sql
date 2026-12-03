-- Preserve legacy scope checks, grants, token families and all migration hashes.
ALTER TABLE oauth_authorization_requests
    ADD COLUMN requested_management_scopes TEXT NOT NULL DEFAULT ''
    CHECK(requested_management_scopes = '' OR instr(requested_scopes,'finance:read') > 0);

ALTER TABLE oauth_authorization_requests
    ADD COLUMN granted_management_scopes TEXT NOT NULL DEFAULT ''
    CHECK(granted_management_scopes = '' OR
          (granted_management_scopes = requested_management_scopes
           AND instr(granted_scopes,'finance:read') > 0 AND owner_subject IS NOT NULL));

ALTER TABLE oauth_access_tokens
    ADD COLUMN management_scopes TEXT NOT NULL DEFAULT ''
    CHECK(management_scopes = '' OR coalesce(instr(scopes,'finance:read'),0) > 0);

ALTER TABLE oauth_refresh_tokens
    ADD COLUMN management_scopes TEXT NOT NULL DEFAULT ''
    CHECK(management_scopes = '' OR instr(scopes,'finance:read') > 0);
