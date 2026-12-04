from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class AgentStep:
    step: str
    tool: str
    status: str  # completed | skipped | blocked
    provider: str
    pii_redacted: int
    summary: str


@dataclass
class SuperAgentResult:
    agent_name: str
    provider_used: str
    ai_enabled: bool
    summary: str
    recommendations: list[str] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    trace: list[AgentStep] = field(default_factory=list)
    can_mutate_case_status: bool = False  # Hard architectural guardrail

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "provider_used": self.provider_used,
            "ai_enabled": self.ai_enabled,
            "summary": self.summary,
            "recommendations": self.recommendations,
            "artifacts": self.artifacts,
            "trace": [asdict(t) for t in self.trace],
            "can_mutate_case_status": False,
        }
