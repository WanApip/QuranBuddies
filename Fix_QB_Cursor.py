"""Run once in the original QuranBuddies project with Flask stopped."""
from pathlib import Path
import datetime, os, shutil, tempfile
old = """    def _fetchall(self, sql: str, params: tuple[Any, ...]):
        connection = self.connection_factory()
        cursor = None
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

    def _fetchone(self, sql: str, params: tuple[Any, ...]):
        connection = self.connection_factory()
        cursor = None
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(sql, params)
            return cursor.fetchone()
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

"""
new = """    def _read_rows(self, sql, params, *, first):
        import logging
        connection = self.connection_factory()
        cursor = None
        failed = False
        try:
            cursor = connection.cursor(dictionary=True, buffered=True)
            cursor.execute(sql, params)
            return cursor.fetchone() if first else cursor.fetchall()
        except BaseException:
            failed = True
            raise
        finally:
            # Try both closes. Never replace a query error with a cleanup error.
            cleanup_error = None
            for resource in (cursor, connection):
                if resource is None:
                    continue
                try:
                    resource.close()
                except Exception as exc:
                    if cleanup_error is None:
                        cleanup_error = exc
                    logging.getLogger(__name__).warning(
                        "MySQL cleanup failed (%s)", type(exc).__name__
                    )
            if not failed and cleanup_error is not None:
                raise cleanup_error

    def _fetchall(self, sql: str, params: tuple[Any, ...]):
        return self._read_rows(sql, params, first=False)

    def _fetchone(self, sql: str, params: tuple[Any, ...]):
        return self._read_rows(sql, params, first=True)

"""
target = Path.cwd() / "ai_engine" / "mysql_verse_service.py"
if not target.is_file():
    raise SystemExit("Open PowerShell in the original QuranBuddies folder and run again.")
raw = target.read_bytes()
source = raw.decode("utf-8").replace("\r\n", "\n")
if new in source:
    raise SystemExit("Already installed.")
if source.count(old) != 1:
    raise SystemExit("Local query helpers differ from the original. No changes made.")
updated = source.replace(old, new)
if b"\r\n" in raw:
    updated = updated.replace("\n", "\r\n")
data = updated.encode("utf-8")
compile(data, str(target), "exec")
backup = target.with_suffix(".py." + datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".bak")
shutil.copy2(target, backup)
with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
    temp = Path(tmp.name)
    tmp.write(data)
try:
    if backup.read_bytes() != raw or target.read_bytes() != raw:
        raise SystemExit("Source changed. Stopped before replacement.")
    os.replace(temp, target)
finally:
    temp.unlink(missing_ok=True)
print("Installed buffered verse queries. Backup:", backup)
