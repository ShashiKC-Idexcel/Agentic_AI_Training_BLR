"""One MCP session per invocation; do not cache gateway sessions across turns."""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import logging
import os

logger = logging.getLogger(__name__)


def _connect():
    from mcp_proxy_for_aws.client import aws_iam_streamablehttp_client
    from strands.tools.mcp import MCPAgentTool, MCPClient
    endpoint = os.environ.get("AGENTCORE_GATEWAY_URL")
    if not endpoint:
        raise RuntimeError("AGENTCORE_GATEWAY_URL is not configured")
    client = MCPClient(lambda: aws_iam_streamablehttp_client(
        endpoint=endpoint, aws_region=os.environ.get("AWS_REGION"),
        aws_service="bedrock-agentcore", timeout=120, sse_read_timeout=120))
    try:
        loaded = asyncio.run(client.load_tools())
        if not loaded:
            raise RuntimeError("Gateway returned no tools")
        tools = [MCPAgentTool(tool.mcp_tool, tool.mcp_client,
                              name_override=tool.tool_name.split("___")[-1],
                              timeout=timedelta(seconds=120)) for tool in loaded]
        return client, tools
    except BaseException:
        client.stop(None, None, None)
        raise


@asynccontextmanager
async def gateway_session(max_attempts=3, delay=2):
    """Retry discovery only, never an executed mutation."""
    client = None
    for attempt in range(max_attempts):
        try:
            client, tools = await asyncio.to_thread(_connect)
            break
        except Exception:
            logger.warning("Gateway discovery failed (attempt %d)", attempt + 1, exc_info=True)
            if attempt + 1 == max_attempts:
                raise
            await asyncio.sleep(delay)
    if client is None:
        raise RuntimeError("No MCP connection established")
    try:
        logger.info("Opened invocation MCP session with %d tools", len(tools))
        yield tools
    finally:
        await asyncio.to_thread(client.stop, None, None, None)
        logger.info("Closed invocation MCP session")
