import json
from core import ai_engine as ai

def test_chat(monkeypatch):
    monkeypatch.setattr(ai, 'provider_name', lambda: 'Gemini')
    monkeypatch.setattr(ai, 'search_devices', lambda: [])
    def call(system, payload, **kwargs):
        assert json.loads(payload)['query'] == '5+5'
        return '{"action":"chat","answer":"10"}'
    monkeypatch.setattr(ai, '_call_llm', call)
    assert ai.converse('5+5')['explanation'] == '10'

def test_followup(monkeypatch):
    monkeypatch.setattr(ai, 'provider_name', lambda: 'Gemini')
    monkeypatch.setattr(ai, 'search_devices', lambda: [])
    def call(system, payload, **kwargs):
        assert json.loads(payload)['history'][0]['user'] == 'ноутбук'
        return '{"action":"recommend","query":"ноутбук до 300000"}'
    monkeypatch.setattr(ai, '_call_llm', call)
    monkeypatch.setattr(ai, 'recommend', lambda q, uid: q)
    assert ai.converse('дешевле', [{'user':'ноутбук','assistant':'варианты'}]) == 'ноутбук до 300000'
