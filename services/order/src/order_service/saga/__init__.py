"""Saga orchestrator of the Order service: the framework and two saga definitions."""

from datetime import timedelta

from order_service.config import settings
from order_service.saga.cancel_order import CANCEL_ORDER, cancel_order_saga
from order_service.saga.create_order import CREATE_ORDER, create_order_saga
from order_service.saga.framework import SagaManager, SagaState

saga_manager = SagaManager(
    [create_order_saga, cancel_order_saga],
    step_timeout=timedelta(seconds=settings.SAGA_STEP_TIMEOUT_SECONDS),
)

__all__ = ["CANCEL_ORDER", "CREATE_ORDER", "SagaState", "saga_manager"]
