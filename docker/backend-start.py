import os
import signal
import subprocess
import sys
import time

import psycopg2


def connect():
    return psycopg2.connect(
        host=os.environ["FLASK_DB_HOST"],
        dbname=os.environ["FLASK_DB_NAME"],
        user=os.environ["FLASK_DB_USER"],
        password=os.environ["FLASK_DB_PASSWORD"],
        connect_timeout=3,
    )


def main():
    deadline = time.monotonic() + 60
    while True:
        try:
            connection = connect()
            connection.autocommit = True
            break
        except psycopg2.OperationalError:
            if time.monotonic() >= deadline:
                print("PostgreSQL indisponivel por 60 segundos.", flush=True)
                return 1
            time.sleep(2)

    process = subprocess.Popen([
        sys.executable, "-m", "flask", "--app", "run:app", "run",
        "--host=0.0.0.0", "--port=5000", "--no-reload",
        "--no-debugger", "--without-threads",
    ])

    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    try:
        while process.poll() is None:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            time.sleep(2)
        return process.returncode
    except psycopg2.Error:
        print("Conexao com PostgreSQL perdida; reiniciando o backend.", flush=True)
        return 1
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        connection.close()


if __name__ == "__main__":
    sys.exit(main())
