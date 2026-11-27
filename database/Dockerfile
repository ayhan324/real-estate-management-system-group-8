FROM postgres:17-alpine
COPY --chown=postgres:postgres schema.sql sample_data.sql refresh_demo_data.sql queries.sql /project-db/
COPY --chown=postgres:postgres initialize.sh /docker-entrypoint-initdb.d/10-initialize.sh
