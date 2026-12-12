import psycopg
from flask import current_app, g
from psycopg.rows import dict_row


def get_db():
    if "db" not in g:
        config = current_app.config
        options = {
            "row_factory": dict_row,
            "autocommit": True,
            "connect_timeout": 5,
        }

        if config["DATABASE_URL"]:
            try:
                g.db = psycopg.connect(config["DATABASE_URL"], **options)
            except psycopg.OperationalError as error:
                message = str(error).lower()
                reasons = {
                    "password authentication failed": "Password rejected",
                    "tenant or user not found": "Pooler username or project reference rejected",
                    "timeout": "Connection timed out",
                    "could not translate host name": "Database hostname could not be resolved",
                    "ssl": "SSL connection failed",
                }
                reason = next(
                    (label for phrase, label in reasons.items() if phrase in message),
                    f"SQLSTATE {error.sqlstate or 'unavailable'}",
                )
                current_app.logger.error("Supabase connection failed: %s", reason)
                raise

            g.db.execute("SET TIME ZONE 'Europe/Istanbul'")
        else:
            g.db = psycopg.connect(
                host=config["DB_HOST"],
                port=config["DB_PORT"],
                dbname=config["POSTGRES_DB"],
                user=config["POSTGRES_USER"],
                password=config["POSTGRES_PASSWORD"],
                options="-c timezone=Europe/Istanbul",
                **options,
            )
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()
