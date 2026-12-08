"""Optional standard MCP stdio server; tools are read-only."""
from mcp.server.fastmcp import FastMCP
from agentforge.catalog import rank_products
from agentforge.workflow import INCIDENTS
mcp=FastMCP('agentforge-tools')
@mcp.tool()
def recommend_products(budget:int,firmness:int=6,hot:bool=False,motion_sensitive:bool=False,position:str='side')->list[dict]:
    if not 1<=budget<=100000 or not 1<=firmness<=10 or position not in ('side','back','stomach','mixed'): raise ValueError('Invalid preference')
    return rank_products(budget,firmness,hot,motion_sensitive,position)
@mcp.tool()
def incident_runbook(incident:str)->dict:
    if incident not in INCIDENTS: raise ValueError('Unknown incident')
    title,steps=INCIDENTS[incident]
    return {'diagnosis':title,'proposed_actions':steps,'approval_required':True,'source':'simulated runbook'}
@mcp.tool()
def search_knowledge(query:str)->list[dict]:
    from agentforge.rag import retrieve
    if not 1<=len(query)<=2000: raise ValueError('Invalid query')
    return retrieve(query)
if __name__=='__main__': mcp.run(transport='stdio')
