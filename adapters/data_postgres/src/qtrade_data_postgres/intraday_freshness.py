"""Durable intraday freshness snapshots, episodes and consumer notices."""

import json
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg

from qtrade_data_contracts.collection import digest
from qtrade_data_contracts.freshness_intraday import (
    IntradayFreshnessKey,
    IntradayFreshnessNotice,
    IntradayFreshnessNoticeLease,
    IntradayFreshnessSnapshot,
)
from qtrade_data_core.ports import DataFailure


class PostgresIntradayFreshness:
    def __init__(self, url: str):
        self.url = url

    def _connection(self) -> psycopg.Connection[Any]:
        try:
            return psycopg.connect(self.url)
        except psycopg.Error:
            raise DataFailure("unavailable") from None

    @staticmethod
    def _key_hash(key: IntradayFreshnessKey) -> str:
        return digest(key.model_dump(mode="json"))

    def latest_snapshot(self, key: IntradayFreshnessKey) -> IntradayFreshnessSnapshot | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT payload FROM qtrade_data.intraday_freshness_snapshot "
                "WHERE scope_id=%s AND key_sha256=%s",
                (key.scope_id, self._key_hash(key)),
            ).fetchone()
        if row is None:
            return None
        try:
            return IntradayFreshnessSnapshot.model_validate_json(json.dumps(row[0]))
        except ValueError:
            raise DataFailure("unverified") from None

    def open_episode(self, key: IntradayFreshnessKey) -> datetime | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT opened_at FROM qtrade_data.intraday_freshness_episode "
                "WHERE scope_id=%s AND key_sha256=%s",
                (key.scope_id, self._key_hash(key)),
            ).fetchone()
        return row[0] if row else None

    def commit(
        self,
        snapshot: IntradayFreshnessSnapshot,
        notice: IntradayFreshnessNotice | None,
        *,
        open_at: datetime | None,
        close: bool,
    ) -> None:
        key_hash = self._key_hash(snapshot.key)
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO qtrade_data.intraday_freshness_snapshot "
                "(scope_id,key_sha256,instrument_id,granularity,status,checked_at,payload) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb) "
                "ON CONFLICT(scope_id,key_sha256) DO UPDATE SET "
                "instrument_id=excluded.instrument_id,granularity=excluded.granularity,"
                "status=excluded.status,checked_at=excluded.checked_at,payload=excluded.payload",
                (
                    snapshot.scope_id,
                    key_hash,
                    snapshot.key.instrument_id,
                    snapshot.key.granularity,
                    snapshot.status,
                    snapshot.checked_at,
                    snapshot.model_dump_json(),
                ),
            )
            if close:
                conn.execute(
                    "DELETE FROM qtrade_data.intraday_freshness_episode "
                    "WHERE scope_id=%s AND key_sha256=%s",
                    (snapshot.scope_id, key_hash),
                )
            elif open_at is not None:
                conn.execute(
                    "INSERT INTO qtrade_data.intraday_freshness_episode "
                    "(scope_id,key_sha256,opened_at) VALUES(%s,%s,%s) "
                    "ON CONFLICT(scope_id,key_sha256) DO NOTHING",
                    (snapshot.scope_id, key_hash, open_at),
                )
            if notice is not None:
                conn.execute(
                    "INSERT INTO qtrade_data.intraday_freshness_notice "
                    "(scope_id,notice_id,episode_id,kind,occurred_at,payload) "
                    "VALUES(%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING",
                    (
                        notice.scope_id,
                        notice.notice_id,
                        notice.episode_id,
                        notice.kind,
                        notice.occurred_at,
                        notice.model_dump_json(),
                    ),
                )

    def snapshots(self, scope: UUID) -> tuple[IntradayFreshnessSnapshot, ...]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT payload FROM qtrade_data.intraday_freshness_snapshot "
                "WHERE scope_id=%s ORDER BY checked_at DESC LIMIT 1000",
                (scope,),
            ).fetchall()
        try:
            return tuple(
                IntradayFreshnessSnapshot.model_validate_json(json.dumps(row[0])) for row in rows
            )
        except ValueError:
            raise DataFailure("unverified") from None

    def claim_notice(
        self, consumer_id: str, now: datetime, lease_seconds: int = 120
    ) -> IntradayFreshnessNoticeLease | None:
        token = uuid4()
        expires = now + timedelta(seconds=lease_seconds)
        with self._connection() as conn:
            row = conn.execute(
                "SELECT scope_id,notice_id,payload FROM qtrade_data.intraday_freshness_notice "
                "WHERE NOT acked AND (lease_expires_at IS NULL OR lease_expires_at<=%s) "
                "ORDER BY occurred_at,scope_id,notice_id LIMIT 1 FOR UPDATE SKIP LOCKED",
                (now,),
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "UPDATE qtrade_data.intraday_freshness_notice "
                "SET lease_consumer=%s,lease_token=%s,lease_expires_at=%s "
                "WHERE scope_id=%s AND notice_id=%s",
                (consumer_id, token, expires, row[0], row[1]),
            )
        try:
            notice = IntradayFreshnessNotice.model_validate_json(json.dumps(row[2]))
        except ValueError:
            raise DataFailure("unverified") from None
        return IntradayFreshnessNoticeLease(
            schema_version=1,
            scope_id=notice.scope_id,
            consumer_id=consumer_id,
            token=token,
            expires_at=expires,
            notice=notice,
        )

    def ack_notice(self, consumer_id: str, notice_id: UUID, token: UUID, now: datetime) -> bool:
        with self._connection() as conn:
            result = conn.execute(
                "UPDATE qtrade_data.intraday_freshness_notice "
                "SET acked=true,lease_consumer=NULL,lease_token=NULL,lease_expires_at=NULL "
                "WHERE notice_id=%s AND lease_consumer=%s AND lease_token=%s "
                "AND lease_expires_at>%s AND NOT acked",
                (notice_id, consumer_id, token, now),
            )
            return bool(result.rowcount == 1)