"""Provider-neutral adapter contract for the universal agent kanban board."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Protocol


@dataclass(frozen=True)
class Capability:
    supported: bool
    reason: str = ""
    mode: str = "native"

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"supported": self.supported}
        if self.reason:
            result["reason"] = self.reason
        if self.mode != "native":
            result["mode"] = self.mode
        return result


@dataclass
class ProviderContext:
    workspace: Path
    project_id: str
    card_id: str = ""
    timeout_seconds: float = 60.0
    environment: Mapping[str, str] = field(default_factory=dict)
    config: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderHealth:
    available: bool
    installed: bool
    authenticated: bool
    version: str = ""
    reason: str = ""


@dataclass(frozen=True)
class ProviderModel:
    id: str
    display_name: str
    max_context_size: int = 0
    is_default: bool = False


@dataclass
class SessionSpec:
    title: str
    cwd: Path
    model: str
    permission_mode: str
    metadata: dict[str, Any] = field(default_factory=dict)
    parent_session: Optional["AgentSession"] = None
    fork_mode: str = ""


@dataclass
class AgentSession:
    provider_id: str
    session_id: str
    model: str
    cwd: Path
    native_session_id: str = ""
    status: str = "not_started"
    created_at: str = ""
    provider_meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Attachment:
    name: str
    media_type: str
    content: bytes = b""
    file_id: str = ""


@dataclass
class SkillRequest:
    name: str
    path: str = ""
    args: str = ""


@dataclass
class PromptRequest:
    prompt_id: str
    text: str
    model: str
    permission_mode: str
    attachments: list[Attachment] = field(default_factory=list)
    skills: list[SkillRequest] = field(default_factory=list)
    plan_mode: bool = False
    acceptance_stage: str = ""


@dataclass(frozen=True)
class PromptAck:
    provider_id: str
    session_id: str
    prompt_id: str
    status: str
    created_at: str
    provider_prompt_id: str = ""
    queue_position: Optional[int] = None


@dataclass(frozen=True)
class CancelResult:
    status: str
    prompt_id: str = ""


@dataclass
class ProviderStatus:
    execution_status: str
    activity: str = "idle"
    pending_interaction: str = "none"
    last_turn_outcome: str = ""
    updated_at: str = ""
    provider_meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class MessagePage:
    messages: list[dict[str, Any]]
    has_more: bool = False
    next_before: Optional[str] = None
    context: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderEvent:
    event_id: str
    sequence: int
    provider_id: str
    session_id: str
    type: str
    created_at: str
    payload: dict[str, Any]


class Subscription(Protocol):
    def close(self) -> None:
        ...


class ProviderError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        provider_id: str,
        retryable: bool = False,
        details: Optional[dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.provider_id = provider_id
        self.retryable = retryable
        self.details = details or {}


class UnsupportedCapability(ProviderError):
    def __init__(self, provider_id: str, capability: str):
        super().__init__(
            "unsupported_capability",
            f"Provider {provider_id} does not support {capability}",
            provider_id,
            details={"capability": capability},
        )
        self.capability = capability


class AuthenticationRequired(ProviderError):
    def __init__(self, provider_id: str, message: str = "Authentication required"):
        super().__init__("authentication_required", message, provider_id)


class ProviderUnavailable(ProviderError):
    def __init__(self, provider_id: str, message: str = "Provider unavailable"):
        super().__init__("unavailable", message, provider_id, retryable=True)


class QuotaExceeded(ProviderError):
    def __init__(self, provider_id: str, message: str, reset_at: str = ""):
        details = {"reset_at": reset_at} if reset_at else {}
        super().__init__("quota_exceeded", message, provider_id, details=details)


class AgentProvider(ABC):
    provider_id: str
    display_name: str

    @abstractmethod
    def capabilities(self, context: ProviderContext) -> dict[str, Capability]:
        raise NotImplementedError

    @abstractmethod
    def health(self, context: ProviderContext) -> ProviderHealth:
        raise NotImplementedError

    @abstractmethod
    def list_models(self, context: ProviderContext) -> list[ProviderModel]:
        raise NotImplementedError

    @abstractmethod
    def create_session(self, context: ProviderContext, spec: SessionSpec) -> AgentSession:
        raise NotImplementedError

    @abstractmethod
    def resume_session(
        self, context: ProviderContext, execution: Mapping[str, Any]
    ) -> AgentSession:
        raise NotImplementedError

    @abstractmethod
    def get_status(self, context: ProviderContext, session: AgentSession) -> ProviderStatus:
        raise NotImplementedError

    @abstractmethod
    def send_prompt(
        self, context: ProviderContext, session: AgentSession, request: PromptRequest
    ) -> PromptAck:
        raise NotImplementedError

    @abstractmethod
    def cancel(
        self, context: ProviderContext, session: AgentSession, prompt_id: str = ""
    ) -> CancelResult:
        raise NotImplementedError

    @abstractmethod
    def get_history(
        self,
        context: ProviderContext,
        session: AgentSession,
        page_size: int = 30,
        before: Optional[str] = None,
    ) -> MessagePage:
        raise NotImplementedError

    @abstractmethod
    def subscribe(
        self,
        context: ProviderContext,
        session: AgentSession,
        callback: Callable[[ProviderEvent], None],
    ) -> Subscription:
        raise NotImplementedError

    def compact_context(
        self, context: ProviderContext, session: AgentSession, instruction: str = ""
    ) -> dict[str, Any]:
        raise UnsupportedCapability(self.provider_id, "context.compact")

    def get_interaction(
        self, context: ProviderContext, session: AgentSession
    ) -> Optional[dict[str, Any]]:
        raise UnsupportedCapability(self.provider_id, "interactions.question")

    def respond_interaction(
        self,
        context: ProviderContext,
        session: AgentSession,
        interaction_id: str,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        raise UnsupportedCapability(self.provider_id, "interactions.question")

    def get_usage(self, context: ProviderContext) -> dict[str, Any]:
        raise UnsupportedCapability(self.provider_id, "usage.quota")

    def list_skills(
        self, context: ProviderContext, session: AgentSession
    ) -> list[dict[str, Any]]:
        raise UnsupportedCapability(self.provider_id, "skills.list")

    def test_mcp(self, context: ProviderContext, name: str) -> dict[str, Any]:
        raise UnsupportedCapability(self.provider_id, "mcp.test")

    def download_attachment(
        self, context: ProviderContext, session: AgentSession, file_id: str
    ) -> tuple[bytes, str]:
        raise UnsupportedCapability(self.provider_id, "files.output")

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError


def require_capability(
    provider: AgentProvider, context: ProviderContext, capability: str
) -> None:
    value = provider.capabilities(context).get(capability)
    if value is None or not value.supported:
        raise UnsupportedCapability(provider.provider_id, capability)
