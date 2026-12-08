from agentforge import gemini
import httpx
from agentforge.llm import explain

def test_no_key(): assert explain({'message':'demo'})==('', 'deterministic')

def test_invalid_model(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY','fake'); monkeypatch.setenv('GEMINI_MODEL','../bad')
    assert explain({})==('', 'fallback')

def test_success(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY','fake')
    def post(url,headers,json,timeout):
        assert headers['x-goog-api-key']=='fake' and url.startswith('https://generativelanguage.googleapis.com/')
        return httpx.Response(200,request=httpx.Request('POST',url),json={'candidates':[{'content':{'parts':[{'text':'Demo result.'}]}}]})
    monkeypatch.setattr(gemini.client(),'post',post)
    assert explain({'message':'demo'})==('Demo result.','gemini')

def test_timeout(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY','fake')
    def post(*args,**kwargs):raise httpx.ReadTimeout('mock')
    monkeypatch.setattr(gemini.client(),'post',post)
    assert explain({})==('', 'fallback')
