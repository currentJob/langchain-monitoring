import logging

from monitoring.domain.state import FactoryState
from monitoring.infrastructure.repository import get_repository

_logger = logging.getLogger(__name__)


def retrieve_similar_events(state: FactoryState) -> dict:
    histories = get_repository().find_similar(
        state["temperature"],
        state["vibration"],
        state["current"],
    )
    _logger.debug("retrieve_similar_events: %d건", len(histories))
    return {"similar_histories": histories}
