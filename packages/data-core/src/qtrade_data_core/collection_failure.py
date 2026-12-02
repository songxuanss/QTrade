"""Optional atomic execution feedback, separate from portable job storage.

Adapters with scheduled jobs may persist a Worker failure and pause its original
activation together. Older standalone adapters keep the existing fail() seam.
Only a classified permission failure or exhausted source outage can pause;
budget waits, normalization errors and private archive failures cannot.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

if TYPE_CHECKING:
    from qtrade_data_core.collection import CollectionPart

FailurePauseReason = Literal["authorization", "source_unavailable"]


def schedule_failure_reason(stage: str, code: str, *, terminal: bool) -> FailurePauseReason | None:
    if stage == "authorization" and code in {"forbidden", "unauthorized"}:
        return "authorization"
    if stage == "provider_acquisition" and (
        code == "unauthorized" or (terminal and code in {"unavailable", "timeout"})
    ):
        return "source_unavailable"
    return None


@runtime_checkable
class AtomicCollectionFailure(Protocol):
    def fail_with_context(
        self,
        part: "CollectionPart",
        code: str,
        retry_at: datetime | None,
        pause_reason: FailurePauseReason | None,
    ) -> None:
        """Fence the Worker lease and original schedule activation in one transaction."""
        ...
