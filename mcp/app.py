from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import logging
from pathlib import Path
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from mcp.auth import AuthRegistry
    from mcp.clients import RestClient
    from mcp.configuration import ConfigurationError, LoadedConfig, load_settings
    from mcp.health import StartupHealth, assess_startup
    from mcp.models import AppConfig, ServerConfig
    from mcp.tools import RegisteredTool, build_web_search_tool
    from mcp.tools.rest_endpoints import build_rest_endpoint_tool
else:
    from .auth import AuthRegistry
    from .clients import RestClient
    from .configuration import ConfigurationError, LoadedConfig, load_settings
    from .health import StartupHealth, assess_startup
    from .models import AppConfig, ServerConfig
    from .tools import RegisteredTool, build_web_search_tool
    from .tools.rest_endpoints import build_rest_endpoint_tool

ServerFactory = Callable[..., Any]
ToolRegistrar = Callable[..., Any]

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class AppRuntime:
    auth_registry: AuthRegistry
    rest_client: RestClient
    health: StartupHealth
    logger: logging.Logger


@dataclass(frozen=True, slots=True)
class AppState:
    config_path: Path
    config: AppConfig
    health: StartupHealth


def register_tools(server: Any, config: AppConfig) -> None:
    register_tools_with_environment(server, config, environment=None)


def register_tools_with_environment(
    server: Any,
    config: AppConfig,
    environment: Mapping[str, str] | None,
    startup_health: StartupHealth | None = None,
    runtime: AppRuntime | None = None,
    runtime_logger: logging.Logger | None = None,
) -> AppRuntime:
    logger_instance = runtime_logger or logger
    health = startup_health or assess_startup(config, environment=environment)
    if health.startup_failed:
        _log_startup_health(logger_instance, health)
        raise ConfigurationError(health.failure_message())

    app_runtime = runtime or build_runtime(
        config,
        environment=environment,
        startup_health=health,
        runtime_logger=logger_instance,
    )
    setattr(server, "_bb1_runtime", app_runtime)

    if config.tools.web_search.enabled and not health.is_tool_disabled(config.tools.web_search.tool_name):
        try:
            registered_tool = build_web_search_tool(
                config.tools.web_search,
                config.http,
                logger=logger_instance,
            )
        except Exception as exc:
            _handle_registration_failure(
                error=exc,
                config=config,
                health=health,
                logger_instance=logger_instance,
                tool_name=config.tools.web_search.tool_name,
            )
        else:
            _register_tool(server, registered_tool)
            health.publish_tool(registered_tool.name)

    for integration_name, integration in config.integrations.items():
        if not integration.enabled:
            continue

        for endpoint_name, endpoint in integration.endpoints.items():
            if not endpoint.enabled or health.is_tool_disabled(endpoint.tool_name):
                continue

            try:
                registered_tool = build_rest_endpoint_tool(
                    integration_name=integration_name,
                    integration=integration,
                    endpoint_name=endpoint_name,
                    endpoint=endpoint,
                    rest_client=app_runtime.rest_client,
                )
            except Exception as exc:
                _handle_registration_failure(
                    error=exc,
                    config=config,
                    health=health,
                    logger_instance=logger_instance,
                    tool_name=endpoint.tool_name,
                    integration_name=integration_name,
                    endpoint_name=endpoint_name,
                )
                continue

            _register_tool(server, registered_tool)
            health.publish_tool(registered_tool.name)

    health.finalize()
    _log_startup_health(logger_instance, health)
    return app_runtime


def _register_tool(server: Any, registered_tool: RegisteredTool) -> None:
    tool_decorator = getattr(server, "tool", None)
    if not callable(tool_decorator):
        raise RuntimeError("FastMCP server does not expose a callable tool() method.")

    tool_decorator(
        name=registered_tool.name,
        description=registered_tool.description,
    )(registered_tool.handler)


def build_runtime(
    config: AppConfig,
    *,
    environment: Mapping[str, str] | None,
    startup_health: StartupHealth,
    runtime_logger: logging.Logger | None = None,
) -> AppRuntime:
    logger_instance = runtime_logger or logger
    auth_registry = AuthRegistry(config, environment=environment)
    rest_client = RestClient(
        http_config=config.http,
        auth_registry=auth_registry,
        logger=logger_instance,
    )
    return AppRuntime(
        auth_registry=auth_registry,
        rest_client=rest_client,
        health=startup_health,
        logger=logger_instance,
    )


def build_server(config: AppConfig, runtime: AppRuntime | None = None) -> Any:
    try:
        from fastmcp import FastMCP
        from fastmcp.server.lifespan import lifespan
    except ImportError as exc:
        raise RuntimeError(
            "fastmcp is not installed. Install dependencies from mcp/requirements.txt "
            "into mcp/.venv before starting the MCP server."
        ) from exc

    if runtime is None:
        return FastMCP(config.server.name)

    @lifespan
    async def runtime_lifespan(_: Any):
        runtime.logger.info("mcp_runtime_started %s", runtime.health.to_log_payload())
        try:
            yield {"bb1_runtime": runtime}
        finally:
            await runtime.rest_client.aclose()
            runtime.logger.info(
                "mcp_runtime_stopped %s",
                {
                    "published_tool_count": len(runtime.health.published_tools),
                    "status": runtime.health.status,
                },
            )

    return FastMCP(config.server.name, lifespan=runtime_lifespan)


def create_app(
    *,
    config_path: Path | None = None,
    environment: Mapping[str, str] | None = None,
    server_factory: ServerFactory | None = None,
    tool_registrar: ToolRegistrar | None = None,
) -> tuple[Any, AppState]:
    loaded = load_settings(config_path=config_path, environment=environment)
    configure_logging(loaded.config.server)

    startup_health = assess_startup(loaded.config, environment=environment)
    if startup_health.startup_failed:
        _log_startup_health(logger, startup_health)
        raise ConfigurationError(startup_health.failure_message())

    runtime = build_runtime(
        loaded.config,
        environment=environment,
        startup_health=startup_health,
        runtime_logger=logger,
    )
    server = (server_factory or build_server)(loaded.config, runtime)
    app_runtime = (tool_registrar or register_tools_with_environment)(
        server,
        loaded.config,
        environment,
        startup_health=startup_health,
        runtime=runtime,
        runtime_logger=logger,
    )
    return server, AppState(
        config_path=loaded.config_path,
        config=loaded.config,
        health=app_runtime.health,
    )


def configure_logging(config: ServerConfig) -> None:
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=False,
    )
    logging.getLogger().setLevel(getattr(logging, config.log_level.upper(), logging.INFO))


def _handle_registration_failure(
    *,
    error: Exception,
    config: AppConfig,
    health: StartupHealth,
    logger_instance: logging.Logger,
    tool_name: str,
    integration_name: str | None = None,
    endpoint_name: str | None = None,
) -> None:
    reason = f"Failed to materialize MCP tool '{tool_name}': {error}"
    if config.server.strict_startup:
        raise ConfigurationError(reason) from error

    health.disable_tool(
        tool_name=tool_name,
        reason=reason,
        integration_name=integration_name,
        endpoint_name=endpoint_name,
        code="tool_materialization_failed",
    )
    logger_instance.warning(
        "mcp_startup_diagnostic %s",
        {
            "tool": tool_name,
            "integration": integration_name,
            "endpoint": endpoint_name,
            "reason": reason,
        },
    )


def _log_startup_health(logger_instance: logging.Logger, health: StartupHealth) -> None:
    health.finalize()
    for diagnostic in health.diagnostics:
        log_method = {
            "info": logger_instance.info,
            "warning": logger_instance.warning,
            "error": logger_instance.error,
        }[diagnostic.severity]
        log_method("mcp_startup_diagnostic %s", diagnostic.to_dict())

    summary_method = logger_instance.warning if health.status != "ready" else logger_instance.info
    summary_method("mcp_startup_summary %s", health.to_log_payload())


def run_server(server: Any, config: ServerConfig) -> Any:
    run = getattr(server, "run", None)
    if not callable(run):
        raise RuntimeError("FastMCP server does not expose a callable run() method.")

    attempts = [
        {
            "transport": "streamable-http",
            "host": config.host,
            "port": config.port,
            "path": config.path,
            "log_level": config.log_level,
        },
        {
            "transport": "http",
            "host": config.host,
            "port": config.port,
            "path": config.path,
            "log_level": config.log_level,
        },
        {
            "transport": "streamable-http",
            "host": config.host,
            "port": config.port,
        },
        {
            "transport": "http",
            "host": config.host,
            "port": config.port,
        },
    ]

    last_error: Exception | None = None
    for kwargs in attempts:
        try:
            return run(**kwargs)
        except (TypeError, ValueError) as exc:
            last_error = exc

    raise RuntimeError("Unable to find a compatible FastMCP run() signature.") from last_error


def main() -> None:
    server, state = create_app()
    run_server(server, state.config.server)


if __name__ == "__main__":
    main()