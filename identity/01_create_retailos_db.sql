-- Run on the DB server (172.27.1.7) as postgres:  psql -U postgres -f 01_create_retailos_db.sql
CREATE USER retailos WITH PASSWORD 'ChangeMe_App1';      -- used by the RetailOS backend
CREATE USER idm_prov WITH PASSWORD 'ChangeMe_Prov1';     -- used ONLY by Fischer Provisioning
CREATE DATABASE retailos OWNER retailos;
\c retailos
GRANT CONNECT ON DATABASE retailos TO idm_prov;
GRANT USAGE ON SCHEMA public TO idm_prov;
-- Tables are created by the app on first start (init_db -> create_all).
-- After the backend has started once, run 02_grant_idm.sql
