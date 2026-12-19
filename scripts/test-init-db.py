import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch


class DatabaseError(Exception):
    pass


driver = SimpleNamespace(OperationalError=DatabaseError, connect=MagicMock())
repository = SimpleNamespace(PostgresRepository=MagicMock())
extensions = SimpleNamespace(make_dsn=MagicMock(return_value="dsn"))
path = Path(__file__).resolve().parent.parent / "docker/init-db.py"
spec = importlib.util.spec_from_file_location("init_db", path)
init = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"psycopg2": driver, "psycopg2.extensions": extensions,
                              "repository.postgres": repository}):
    spec.loader.exec_module(init)


class InitTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        driver.connect.reset_mock(side_effect=True)
        driver.connect.return_value = self.connection
        repository.PostgresRepository.reset_mock(side_effect=True)
        self.environment = {key: "valor" for key in ["FLASK_DB_HOST", "FLASK_DB_NAME", "FLASK_DB_USER", "FLASK_DB_PASSWORD"]}

    def test_prepares_original_repository_under_lock(self):
        order = []
        cursor = self.connection.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = lambda sql: order.append(sql)
        repository.PostgresRepository.side_effect = lambda _: order.append("repository") or MagicMock()
        with patch.dict(init.os.environ, self.environment):
            init.main()
        self.assertLess(order.index("SELECT pg_advisory_lock(20261203)"), order.index("repository"))
        self.connection.close.assert_called_once()

    def test_releases_connection_when_initialization_fails(self):
        repository.PostgresRepository.side_effect = DatabaseError("erro")
        with patch.dict(init.os.environ, self.environment), self.assertRaises(DatabaseError):
            init.main()
        self.connection.close.assert_called_once()

    def test_waits_for_postgres(self):
        driver.connect.side_effect = [DatabaseError(), self.connection]
        with patch.dict(init.os.environ, self.environment), patch.object(init.time, "sleep") as sleep:
            init.main()
        sleep.assert_called_once_with(2)
        self.assertEqual(driver.connect.call_count, 2)


if __name__ == "__main__":
    unittest.main()
