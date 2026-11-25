"""Safe acquisition rejection across provider/Worker, without response contents."""

from qtrade_data_contracts.response_failure import ResponseFailureCode, ResponseFailureReason
from qtrade_data_core.ports import DataFailure


class ResponseRejected(DataFailure):
    """A response was archived but rejected before usable rows were decoded.

    The original error code still controls retry/authorization behavior. Reason
    is a closed diagnostic value; neither supplier text nor request URLs cross
    this interface. Workers must verify durable HTTP receipts before recording it.
    """

    def __init__(self, code: ResponseFailureCode, reason: ResponseFailureReason):
        super().__init__(code)
        self.code: ResponseFailureCode = code
        self.reason = reason
