"""Private response capture is separate from parsed RAW pages and publications."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol, cast, runtime_checkable
from uuid import UUID, uuid4

from qtrade_data_contracts.research_acquisition import ResearchResponsePage, ResearchResponseReceipt
from qtrade_data_contracts.research_response_failure import (
    ResearchResponseCode,
    ResearchResponseFailure,
    ResearchResponseFailurePage,
    ResearchResponseReason,
    failure_identity,
)
from qtrade_data_contracts.research_transport import (
    ResearchPartition,
    ResearchPlan,
    ResearchPlanRequest,
)

from .ports import DataFailure
from .research import ResearchRawPage
from .response_failure import ResponseRejected


@dataclass(frozen=True)
class ResearchSourceResponse:
    """Private decoded HTTP bytes; never serialize this object into public APIs."""

    operation: Literal["research.data"]
    status: int | None
    body: bytes = field(repr=False)
    complete: bool


ResponseSink = Callable[[ResearchSourceResponse], None]


@runtime_checkable
class CapturedResearchProvider(Protocol):
    """Call the sink synchronously before interpretation; never retain it."""

    def fetch_with_capture(
        self,
        request: ResearchPlanRequest,
        partition: ResearchPartition,
        cursor: str | None,
        capture: ResponseSink,
    ) -> ResearchRawPage: ...


class ResearchResponseArchive(Protocol):
    def response_body(self, receipt: ResearchResponseReceipt) -> bytes: ...

    def capture_response(
        self,
        plan: ResearchPlan,
        partition: ResearchPartition,
        cursor: str | None,
        acquisition: UUID,
        index: int,
        response: ResearchSourceResponse,
        at: datetime,
    ) -> ResearchResponseReceipt: ...


class ResearchResponseStore(Protocol):
    def append_failure(self, plan: ResearchPlan, failure: ResearchResponseFailure) -> None: ...
    def failures(
        self, plan: ResearchPlan, limit: int, after: UUID | None
    ) -> ResearchResponseFailurePage: ...
    def append(self, plan: ResearchPlan, receipt: ResearchResponseReceipt) -> None: ...
    def page(
        self,
        plan: ResearchPlan,
        limit: int,
        after: UUID | None,
    ) -> ResearchResponsePage: ...


def matches_plan(receipt: ResearchResponseReceipt, plan: ResearchPlan) -> bool:
    return (
        receipt.scope_id,
        receipt.request_id,
        receipt.actor_id,
        receipt.plan_sha256,
        receipt.source,
        receipt.kind,
        receipt.mapping_version,
    ) == (
        plan.request.scope_id,
        plan.request.request_id,
        plan.request.actor_id,
        plan.plan_sha256,
        plan.capability.source,
        plan.capability.kind,
        plan.capability.mapping_version,
    ) and any(
        (p.instrument_id, p.start, p.end) == (receipt.instrument_id, receipt.start, receipt.end)
        for p in plan.partitions
    )


class ResearchAcquisitionEvidence:
    """Archive/fsync first, then append immutable metadata; fail before decode.

    Receipt creation is internal to an already-authorized fetch. It does not
    imply a valid parsed page, source availability, PIT or a successful download.
    """

    def __init__(self, archive: ResearchResponseArchive, store: ResearchResponseStore):
        self.archive, self.store = archive, store

    def fetch(
        self,
        plan: ResearchPlan,
        provider: CapturedResearchProvider,
        partition: ResearchPartition,
        cursor: str | None,
        clock: Callable[[], datetime],
    ) -> ResearchRawPage:
        """Own a single synchronous capture window; reject retained callbacks.

        The window belongs to this exact fetch, not mutable outer pagination
        variables. Storage failure prevents the provider returning a usable page.
        """
        acquisition, count, accepting, poisoned = uuid4(), 0, True, False
        receipts: list[ResearchResponseReceipt] = []

        def capture(response: ResearchSourceResponse) -> None:
            nonlocal count, poisoned
            if not accepting:
                raise DataFailure("conflict")
            if count >= 10:
                poisoned = True
                raise DataFailure("unverified")
            try:
                receipt = self.record(
                    plan, partition, cursor, acquisition, count, response, clock()
                )
                receipts.append(receipt)
            except Exception:
                poisoned = True
                raise
            count += 1

        try:
            page = provider.fetch_with_capture(plan.request, partition, cursor, capture)
            accepting = False
            if poisoned:
                raise DataFailure("unavailable")
            if count == 0:
                raise DataFailure("unverified")
            return page
        except DataFailure as error:
            # Close the provider-owned window before storage verification: a
            # retained callback must not add receipts while saving the check.
            accepting = False
            # A failed callback/index never becomes a successfully saved check.
            # No response means no receipt/check; the queue still keeps its
            # original safe failure. Never infer authorization from partial JSON.
            reason: ResearchResponseReason | None = None
            receipt = receipts[-1] if receipts else None
            if not poisoned and receipt is not None and isinstance(error, ResponseRejected):
                reason = error.reason
            elif (
                not poisoned
                and receipt is not None
                and receipt.complete
                and error.code == "unverified"
            ):
                reason = "payload_rejected"
            elif not poisoned and error.code in {"timeout", "unavailable"}:
                if receipt is not None and not receipt.complete:
                    reason = "response_incomplete"
            if reason is not None and receipt is not None:
                try:
                    # Only the final response in this synchronous fetch was
                    # rejected. Earlier successful responses must not acquire
                    # the last response's error by association.
                    code = cast(ResearchResponseCode, error.code)
                    self.archive.response_body(receipt)
                    failure = ResearchResponseFailure(
                        failure_id=failure_identity(receipt, reason, code),
                        receipt=receipt,
                        reason=reason,
                        error_code=code,
                        failed_at=clock(),
                    )
                    self.store.append_failure(plan, failure)
                except Exception:
                    raise DataFailure("unavailable") from None
            raise
        finally:
            accepting = False

    def record(
        self,
        plan: ResearchPlan,
        partition: ResearchPartition,
        cursor: str | None,
        acquisition: UUID,
        index: int,
        response: ResearchSourceResponse,
        at: datetime,
    ) -> ResearchResponseReceipt:
        receipt = self.archive.capture_response(
            plan, partition, cursor, acquisition, index, response, at
        )
        if not matches_plan(receipt, plan):
            raise DataFailure("unverified")
        self.store.append(plan, receipt)
        return receipt
