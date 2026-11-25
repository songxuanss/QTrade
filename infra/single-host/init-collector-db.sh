#!/bin/sh
# Single-host consolidation: the collector task store lives in its own database
# on the SAME postgres instance as the domain store. Separate database, no
# shared private tables (independent-data-collection spec satisfied); distributed
# deployments still use a dedicated collector-db container.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE USER collector WITH PASSWORD '${COLLECTOR_DB_PASSWORD:-collector-local-only}';
    CREATE DATABASE collector OWNER collector;
EOSQL