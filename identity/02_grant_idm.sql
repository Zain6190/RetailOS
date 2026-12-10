-- Run AFTER the RetailOS backend has started once:  psql -U postgres -d retailos -f 02_grant_idm.sql
GRANT SELECT, INSERT, UPDATE ON users TO idm_prov;       -- no DELETE: leavers are deactivated
GRANT SELECT ON roles TO idm_prov;
GRANT USAGE, SELECT ON SEQUENCE users_id_seq TO idm_prov;
-- columns the app fills with Python defaults; give them DB defaults so Identity inserts work
ALTER TABLE users ALTER COLUMN date_created SET DEFAULT now();
ALTER TABLE users ALTER COLUMN is_active    SET DEFAULT true;
ALTER TABLE users ALTER COLUMN role_id      SET DEFAULT 2;   -- 2 = Employee
SELECT id, name FROM roles;    -- confirm: 1 = Administrator, 2 = Employee
