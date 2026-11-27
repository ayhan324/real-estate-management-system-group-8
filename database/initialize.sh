#!/bin/sh
# PostgreSQL's official image runs this file once, on an empty data directory.
(
    set -eu
    set -- --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        --set ON_ERROR_STOP=1 --single-transaction --file /project-db/schema.sql
    case "${SEED_DEMO_DATA:-true}" in
        true) set -- "$@" --file /project-db/sample_data.sql ;;
        false) ;;
        *) echo 'SEED_DEMO_DATA must be true or false' >&2; exit 1 ;;
    esac
    psql "$@"
)
