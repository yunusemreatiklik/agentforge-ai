"""Real MCP stdio client, restricted to the bundled tools."""
import sys, json, asyncio
from agentforge.errors import DependencyError
async def call(name,arguments):
    if name not in {'recommend_products','incident_runbook','search_knowledge'}: raise ValueError('Tool not allowed')
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    async with asyncio.timeout(20):
        async with stdio_client(StdioServerParameters(command=sys.executable,args=['-m','agentforge.mcp_server'])) as (read,write):
            async with ClientSession(read,write) as session:
                await session.initialize()
                r=await session.call_tool(name,arguments=arguments)
                if r.isError: raise RuntimeError('MCP tool failed')
                if r.structuredContent is not None:
                    data=r.structuredContent
                    return data.get('result',data) if isinstance(data,dict) else data
                parts=[json.loads(p.text) for p in r.content if p.type=='text']
                return parts[0] if len(parts)==1 else parts

def invoke(name,arguments):
    if name not in {'recommend_products','incident_runbook','search_knowledge'}:raise ValueError('Tool not allowed')
    try:return asyncio.run(call(name,arguments))
    except Exception as exc:raise DependencyError('MCP tool unavailable or failed') from exc
