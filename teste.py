# Testes locais. Instale httpx se necessário: python -m pip install httpx
import os
import re
import tempfile
from pathlib import Path
from binascii import crc_hqx
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as pasta:
    os.environ['NFC_BANCO'] = str(Path(pasta) / 'teste.db')
    import app
    from pix import gerar_pix, normalizar_chave
    app.salvar_senha('SenhaTeste!1234')
    # A senha altera o segredo; recarregamos o módulo como no início do servidor.
    import importlib
    importlib.reload(app)
    cliente = TestClient(app.app)
    def token(resposta):
        return re.search(r'name="token" value="([^"]+)"', resposta.text).group(1)
    dados = dict(nome='Loja Teste', cidade='Fortaleza', tipo='Chave aleatória',
                 chave='123e4567-e12b-12d1-a456-426655440000', whatsapp='85999999999',
                 instagram='@lojateste', url_publica='https://example.com')
    assert cliente.get('/admin', follow_redirects=False).status_code == 303
    assert cliente.post('/admin', data=dict(dados, token='x')).status_code == 403
    assert cliente.get('/qr/pix.png').status_code == 404
    t = token(cliente.get('/login'))
    assert cliente.post('/login', data={'senha':'errada', 'token':t}).status_code == 401
    assert cliente.post('/login', data={'senha':'SenhaTeste!1234', 'token':'x'}).status_code == 403
    painel = cliente.post('/login', data={'senha':'SenhaTeste!1234', 'token':t})
    assert painel.status_code == 200 and 'Cadastro da placa' in painel.text
    t = token(painel)
    assert cliente.post('/admin', data=dict(dados, token='x')).status_code == 403
    assert cliente.post('/admin', data=dict(dados, token=t, chave='invalida')).status_code == 400
    assert cliente.post('/admin', data=dict(dados, token=t)).status_code == 200
    assert app.carregar_dados()['nome'] == 'Loja Teste'
    assert 'Loja Teste' in cliente.get('/').text and 'https://wa.me/5585999999999' in cliente.get('/').text
    for tipo in ['pix','acesso']:
        r = cliente.get(f'/qr/{tipo}.png')
        assert r.status_code == 200 and r.content.startswith(b'\x89PNG\r\n\x1a\n')
    # CRC do exemplo oficial (sem valor fixo).
    exemplo = gerar_pix(dados['chave'], 'Fulano de Tal', 'BRASILIA')
    assert exemplo.endswith('63041D3D'), exemplo
    assert crc_hqx(exemplo[:-4].encode(), 0xffff) == int(exemplo[-4:], 16)
    assert normalizar_chave('Celular', '(85) 99999-9999') == '+5585999999999'
    assert normalizar_chave('CPF', '123.456.789-00') == '12345678900'
    assert normalizar_chave('CNPJ', '12.345.678/0001-99') == '12345678000199'
    assert normalizar_chave('E-mail', 'EXEMPLO@example.com') == 'exemplo@example.com'
    assert cliente.post('/sair', data={'token':t}).status_code == 200
    assert cliente.get('/admin', follow_redirects=False).status_code == 303
    importlib.reload(app)
    assert app.carregar_dados()['nome'] == 'Loja Teste'
    print('OK: login, autorização, CSRF, cadastro, QR Codes, CRC oficial, formatos de chave, logout e persistência.')
