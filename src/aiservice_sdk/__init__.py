"""Python SDK for the AI service: post decision batches, read the answers. See client.py."""
from aiservice_sdk.client import AiService
from aiservice_sdk.errors import AiServiceError

__all__ = ["AiService", "AiServiceError"]
__version__ = "0.4.0"
