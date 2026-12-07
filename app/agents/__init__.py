from ..registry import AgentRegistry
from .calculation import CalculationAgent
from .compliance import ComplianceAgent
from .document_extraction import DocumentExtractionAgent
from .esg_mapping import ESGMappingAgent
from .orchestrator import Orchestrator
from .planner import PlannerAgent
from .rag import RAGAgent
from .report_generation import ReportGenerationAgent
from .research import ResearchAgent
from .verification import VerificationAgent
from .web_scraping import WebScrapingAgent
from .web_search import WebSearchAgent


def build_system(store, llm):
    """Create the 12 agents and register them. Returns (registry, orchestrator, rag)."""
    registry = AgentRegistry()
    rag = RAGAgent(store)
    orch = Orchestrator(store, llm, registry)
    for a in (orch, PlannerAgent(), ResearchAgent(), WebSearchAgent(), WebScrapingAgent(store),
              DocumentExtractionAgent(store), ESGMappingAgent(store, rag), rag, CalculationAgent(),
              ComplianceAgent(), VerificationAgent(), ReportGenerationAgent()):
        registry.register(a)
    return registry, orch, rag
