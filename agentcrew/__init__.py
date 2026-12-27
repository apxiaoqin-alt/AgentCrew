"""AgentCrew public API. Worker startup never initializes a model client."""

__version__ = "2.0.0"
__all__ = ["AgentCrew", "EventBus", "LLMBackend", "RunResult", "review_code"]


def __getattr__(name):
    if name in __all__:
        from . import core

        return getattr(core, name)
    raise AttributeError(name)
