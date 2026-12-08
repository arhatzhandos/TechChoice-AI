import json
import io
import os
from core import ai_engine
from core.config import save_gemini


def test_save_settings(tmp_path, monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'old')
    monkeypatch.setenv('GEMINI_MODEL', 'old')
    p = tmp_path / '.env'
    p.write_text('SMTP_PORT=587\nGEMINI_API_KEY=old\n')
    save_gemini('new-key', 'models/gemini-test', p)
    assert 'SMTP_PORT=587' in p.read_text()
    assert os.environ['GEMINI_MODEL'] == 'gemini-test'
    assert os.environ['GEMINI_API_KEY'] == 'new-key'
    save_gemini('', '', p)
    assert not os.environ['GEMINI_API_KEY']


def test_models_and_connection(monkeypatch):
    def fake(req, timeout):
        assert req.get_header('X-goog-api-key') == 'test-key'
        if ':generateContent' in req.full_url:
            assert 'gemini-test:' in req.full_url
            data = {'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]}
        else:
            data = {'models': [{'name': 'models/gemini-test', 'supportedGenerationMethods': ['generateContent']}]}
        return io.BytesIO(json.dumps(data).encode())
    monkeypatch.setattr(ai_engine.urllib.request, 'urlopen', fake)
    assert ai_engine.list_gemini_models('test-key') == ['gemini-test']
    assert ai_engine.test_gemini('test-key', 'gemini-test') == 'OK'


def test_extended_key_format(tmp_path, monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', '')
    monkeypatch.setenv('GEMINI_MODEL', '')
    p = tmp_path / '.env'
    save_gemini('test.key+/=', 'gemini-test', p)
    assert os.environ['GEMINI_API_KEY'] == 'test.key+/='
    assert 'GEMINI_API_KEY=test.key+/=' in p.read_text()
