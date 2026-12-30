"""Custom exception classes and DRF exception handler."""

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class ERPError(Exception):
    """Base class for domain errors."""

    status_code = status.HTTP_400_BAD_REQUEST


class BusinessRuleError(ERPError):
    """Raised when a business rule blocks an operation."""


class InsufficientStockError(BusinessRuleError):
    """Raised when inventory cannot satisfy a stock-out operation."""


class UnbalancedJournalError(BusinessRuleError):
    """Raised when a journal entry has unequal debits and credits."""


def api_exception_handler(exc, context):
    """Convert domain and Django validation errors into consistent DRF responses."""
    if isinstance(exc, BusinessRuleError):
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, DjangoValidationError):
        return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, IntegrityError):
        logger.warning("Integrity error: %s", exc)
        return Response(
            {"detail": "The operation violates a database constraint."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    response = exception_handler(exc, context)
    if response is not None:
        return response
    return None
