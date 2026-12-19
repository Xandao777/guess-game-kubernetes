import os
import time

import psycopg2
from psycopg2.extensions import make_dsn
from repository.postgres import PostgresRepository


def main():
    dsn = make_dsn(
        host=os.environ["FLASK_DB_HOST"],
        dbname=os.environ["FLASK_DB_NAME"],
        user=os.environ["FLASK_DB_USER"],
        password=os.environ["FLASK_DB_PASSWORD"],
        connect_timeout=3,
    )
    deadline = time.monotonic() + 120
    while True:
        try:
            connection = psycopg2.connect(dsn)
            connection.autocommit = True
            break
        except psycopg2.OperationalError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(2)

    try:
        with connection.cursor() as cursor:
            cursor.execute("SET statement_timeout = '60s'")
            cursor.execute("SELECT pg_advisory_lock(20261203)")
        repository = PostgresRepository(dsn)
        repository.conn.close()
        print("Banco preparado.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
