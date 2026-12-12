class LLMError(Exception):
    """Base error. Messages never contain secrets."""


class MissingKey(LLMError):
    pass


class BudgetExceeded(LLMError):
    pass


class ProviderUnavailable(LLMError):
    """Network error, server down, rate limited after retries."""


class Refusal(LLMError):
    pass
