"""Base agent — every subclass gets logging, WS events, retry, MCP access."""
import time
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict

from models.schemas import WorkflowState, AgentLog, AgentStatus
from db.store import WorkflowStore
from mcp.registry import mcp_registry
from agents.ws_manager import ws_manager

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    name: str = "base_agent"

    async def run(self, state: WorkflowState) -> WorkflowState:
        start = time.time()
        state.current_agent = self.name

        # Emit: agent starting
        await ws_manager.emit("agent_started", {
            "agent": self.name,
            "input": self._describe_input(state),
        }, state.workflow_id)

        await WorkflowStore.update(state.workflow_id, state.model_dump())
        await WorkflowStore.log_audit(state.workflow_id, self.name, "started",
                                      {"input": self._describe_input(state)})

        log = AgentLog(
            agent_name=self.name, status=AgentStatus.RUNNING,
            started_at=datetime.utcnow().isoformat(),
            input_summary=self._describe_input(state),
        )

        try:
            state = await self.execute(state)
            ms = int((time.time() - start) * 1000)

            log.status = AgentStatus.COMPLETED
            log.completed_at = datetime.utcnow().isoformat()
            log.output_summary = self._describe_output(state)
            log.duration_ms = ms

            # Emit: agent done
            payload = {
                "agent": self.name,
                "output": log.output_summary,
                "duration_ms": ms,
            }
            # Make rich agent output available to the live UI immediately.
            if self.name == "ai_recommendation_agent" and state.ai_recommendation:
                payload["recommendation"] = state.ai_recommendation.model_dump(mode="json")
            await ws_manager.emit("agent_completed", payload, state.workflow_id)

            await WorkflowStore.log_audit(state.workflow_id, self.name, "completed",
                                          {"output": log.output_summary, "ms": ms},
                                          duration_ms=ms, success=True)
            logger.info(f"[{self.name}] done in {ms}ms")

        except Exception as e:
            ms = int((time.time() - start) * 1000)
            err = f"{type(e).__name__}: {e}"
            log.status = AgentStatus.FAILED
            log.error = err
            log.duration_ms = ms
            state.errors.append(f"{self.name}: {err}")

            await ws_manager.emit("agent_failed", {
                "agent": self.name, "error": err, "duration_ms": ms,
            }, state.workflow_id)

            await WorkflowStore.log_audit(state.workflow_id, self.name, "failed",
                                          {"error": err}, duration_ms=ms, success=False)
            logger.error(f"[{self.name}] FAILED: {err}")
            raise

        finally:
            state.agent_logs = [existing for existing in state.agent_logs if existing.agent_name != self.name]
            state.agent_logs.append(log)
            await WorkflowStore.update(state.workflow_id, state.model_dump())

        return state

    @abstractmethod
    async def execute(self, state: WorkflowState) -> WorkflowState:
        pass

    def _describe_input(self, state: WorkflowState) -> str:
        return f"wf={state.workflow_id} '{state.instruction[:40]}'"

    def _describe_output(self, state: WorkflowState) -> str:
        return "ok"

    async def call_mcp(self, tool: str, params: Dict[str, Any]):
        return await mcp_registry.call(tool, params)
