"""Request-scoped tenant (company) and branch context shared by managers and services."""

from contextvars import ContextVar, Token
from typing import Any

# NO_COMPANY is bound for authenticated users that have no company so that
# tenant managers return empty querysets instead of leaking other tenants' data.
NO_COMPANY = object()

_current_company: ContextVar[Any] = ContextVar("current_company", default=None)
_current_branch: ContextVar[Any] = ContextVar("current_branch", default=None)


def get_current_company():
    """Return the active company for the current request/context, or None."""
    return _current_company.get()


def set_current_company(company) -> Token:
    """Bind a company to the current context and return the reset token."""
    return _current_company.set(company)


def reset_current_company(token: Token) -> None:
    """Restore the previous company binding."""
    _current_company.reset(token)


def get_current_branch():
    """Return the active branch for the current request/context, or None."""
    return _current_branch.get()


def set_current_branch(branch) -> Token:
    """Bind a branch to the current context and return the reset token."""
    return _current_branch.set(branch)


def reset_current_branch(token: Token) -> None:
    """Restore the previous branch binding."""
    _current_branch.reset(token)
