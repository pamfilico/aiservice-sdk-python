"""What can go wrong when asking the service. One class, with the HTTP status and the service's own words.

    status   means                                            example detail
    -------  -----------------------------------------------  ---------------------------------------------
    None     the service could not be reached, or no key       "no key for the AI service"
    401      no key, or a wrong key                            "a valid key is required"
    403      the key lacks the scope (or is not an             "this key lacks the scope 'batches:write'"
             environment key posting a batch)
    404      not found, or not within the key's reach          "batch not found"
    400      the request itself is wrong                       "schema 'x': the schema has no field a decision
                                                               model can answer"
"""
from __future__ import annotations

from typing import Any


class AiServiceError(Exception):
    def __init__(self, message: str, status: int | None = None, detail: Any = None):
        super().__init__(message)
        self.status = status
        self.detail = detail
