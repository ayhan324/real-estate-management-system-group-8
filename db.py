import psycopg
from flask import current_app, g
from psycopg.rows import dict_row


def get_db():
    if "db" not in g:
        config = current_app.config
        # Each request gets its own connection. Reads do not hold open transactions.
        options = {
            "row_factory": dict_row,
            "autocommit": True,
            "connect_timeout": 5,
            "options": "-c timezone=Europe/Istanbul",
        }
        if config["DATABASE_URL"]:
            g.db = psycopg.connect(config["DATABASE_URL"], **options)
        else:
            g.db = psycopg.connect(
                host=config["DB_HOST"], port=config["DB_PORT"],
                dbname=config["POSTGRES_DB"], user=config["POSTGRES_USER"],
                password=config["POSTGRES_PASSWORD"], **options,
            )
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()
