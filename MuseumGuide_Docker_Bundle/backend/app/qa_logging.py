"""Resumable MySQL analytics storage layered over the bundled event producers."""

import json
import logging
import os
import shutil
from tempfile import NamedTemporaryFile, TemporaryFile

from ._qa_logging_base import (
    EMAIL_RE, MIGRATIONS, PHONE_RE, ROOT, SECRET_RE, apply_migrations, build_qa_record,
    configured_connection, inspect_mysql, migration_files, mysql_connection, purge_buffer,
    purge_expired, redact_text, retention_cutoff, session_hash, utc_now_sql,
)
from ._qa_logging_base import QALogger as _BaseLogger

log = logging.getLogger('museum.qa_logging')


def _event(line: bytes) -> dict:
    event = json.loads(line.decode('utf-8'))
    if not isinstance(event, dict) or not isinstance(event.get('kind'), str):
        raise ValueError('Invalid event')
    kind = event['kind']
    if kind == 'feedback':
        required = {'id', 'qa_id', 'rating', 'created_at'}
        if required <= event.keys():
            return event
    else:
        required = {
            'qa': {'created_at', 'session_id_hash'},
            'scan': {'created_at', 'artifact_id', 'session_hash', 'source'},
            'report': {'created_at'},
            'upload': {'created_at'},
        }.get(kind)
        record = event.get('record')
        key = 'qa_id' if kind == 'qa' else 'id'
        if required and key in event and isinstance(record, dict) and required <= record.keys():
            return event
    raise ValueError('Invalid event')


class QALogger(_BaseLogger):
    def _append_buffer(self, event: dict):
        line = json.dumps(event, ensure_ascii=False, separators=(',', ':')).encode('utf-8') + b'\n'
        self.buffer_path.parent.mkdir(parents=True, exist_ok=True)
        with self.buffer_lock:
            fd = os.open(self.buffer_path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, 'a+b') as handle:
                if handle.tell():
                    handle.seek(-1, os.SEEK_END)
                    if handle.read(1) != b'\n':
                        # Separate any interrupted write from the next complete event.
                        handle.write(b'\n')
                handle.write(line)
        self._set_status(buffered=True)

    def _replay_buffer(self, connection):
        # A previous process may have stopped during replay. Retry those IDs
        # before rotating new events. The base writer commits each ID once.
        if self.replay_path.exists():
            self._replay_file(connection)
        with self.buffer_lock:
            if self.buffer_path.exists():
                self.buffer_path.replace(self.replay_path)
        if self.replay_path.exists():
            self._replay_file(connection)
        with self.buffer_lock:
            self._set_status(buffered=self.buffer_path.exists())

    def _replay_file(self, connection):
        directory = self.replay_path.parent
        invalid = 0
        with TemporaryFile(dir=directory) as rejected:
            with self.replay_path.open('rb') as source:
                for line in source:
                    try:
                        event = _event(line)
                    except (ValueError, RecursionError):
                        invalid += 1
                        rejected.write(line)
                        continue
                    # A database failure leaves the replay file intact for retry.
                    self._apply_event(connection, event)
            if invalid:
                rejected.seek(0)
                with NamedTemporaryFile(dir=directory, prefix='qa_buffer.quarantine-', delete=False) as saved:
                    shutil.copyfileobj(rejected, saved)
                    saved.flush()
                    os.fsync(saved.fileno())
                log.warning('Quarantined %d malformed analytics records', invalid)
        self.replay_path.unlink()
