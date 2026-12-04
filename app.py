import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import sys
import time
from contextlib import closing
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.middleware.sessions import SessionMiddleware
from jinja2 import Environment, FileSystemLoader, select_autoescape

from pix import gerar_pix, gerar_qr, normalizar_chave

pasta = Path(__file__).resolve().parent
banco = Path(os.environ.get('NFC_BANCO', str(pasta / 'dados.db')))
templates = Environment(
    loader=FileSystemLoader(pasta / 'templates'),
    autoescape=select_autoescape(['html']),
)

CAMPOS_LOJA = ('nome', 'cidade', 'tipo', 'chave', 'whatsapp', 'instagram', 'url_publica')
ITERACOES_SENHA = 600_000


def conectar():
    conexao = sqlite3.connect(banco)
    conexao.row_factory = sqlite3.Row
    return conexao


def iniciar_banco():
    with closing(conectar()) as con, con:
        con.execute('''CREATE TABLE IF NOT EXISTS loja (
            id INTEGER PRIMARY KEY CHECK(id = 1), nome TEXT NOT NULL,
            cidade TEXT NOT NULL, tipo TEXT NOT NULL, chave TEXT NOT NULL,
            whatsapp TEXT NOT NULL, instagram TEXT NOT NULL, url_publica TEXT NOT NULL)''')
        con.execute('CREATE TABLE IF NOT EXISTS configuracao (nome TEXT PRIMARY KEY, valor TEXT NOT NULL)')
        con.execute('INSERT OR IGNORE INTO configuracao VALUES (?, ?)', ('segredo', secrets.token_hex(32)))


def ler_config(nome):
    with closing(conectar()) as con:
        linha = con.execute('SELECT valor FROM configuracao WHERE nome = ?', (nome,)).fetchone()
        return linha['valor'] if linha else None


def calcular_hash(senha, sal):
    return hashlib.pbkdf2_hmac(
        'sha256', senha.encode(), bytes.fromhex(sal), ITERACOES_SENHA
    ).hex()


def salvar_senha(senha):
    sal = secrets.token_hex(16)
    hash_senha = calcular_hash(senha, sal)
    with closing(conectar()) as con, con:
        con.execute('INSERT OR REPLACE INTO configuracao VALUES (?, ?)', ('senha', sal + ':' + hash_senha))
        con.execute('UPDATE configuracao SET valor = ? WHERE nome = ?', (secrets.token_hex(32), 'segredo'))


def senha_correta(senha):
    registro = ler_config('senha')
    if not registro or len(senha) > 256:
        return False
    sal, esperado = registro.split(':')
    calculado = calcular_hash(senha, sal)
    return hmac.compare_digest(calculado, esperado)


def cadastrar_senha():
    print('\nCrie a senha do painel administrativo (mínimo 12 caracteres).')
    while True:
        senha = getpass('Nova senha: ')
        if not 12 <= len(senha) <= 256:
            print('Use de 12 a 256 caracteres.')
        elif senha != getpass('Confirme a senha: '):
            print('As senhas não são iguais.')
        else:
            salvar_senha(senha)
            print('Senha cadastrada!')
            return


def carregar_dados():
    with closing(conectar()) as con:
        linha = con.execute('SELECT * FROM loja WHERE id = 1').fetchone()
    if linha:
        return dict(linha)
    dados = dict.fromkeys(CAMPOS_LOJA, '')
    dados['tipo'] = 'CPF'
    return dados


def salvar_dados(dados):
    with closing(conectar()) as con, con:
        con.execute('''INSERT OR REPLACE INTO loja
            (id, nome, cidade, tipo, chave, whatsapp, instagram, url_publica)
            VALUES (1, ?, ?, ?, ?, ?, ?, ?)''', tuple(dados[campo] for campo in CAMPOS_LOJA))


def validar_dados(dados):
    for campo in dados:
        dados[campo] = dados[campo].strip()
    if not 1 <= len(dados['nome']) <= 100 or not 1 <= len(dados['cidade']) <= 100:
        raise ValueError('Preencha nome e cidade (até 100 caracteres).')
    dados['chave'] = normalizar_chave(dados['tipo'], dados['chave'])
    gerar_pix(dados['chave'], dados['nome'], dados['cidade'])
    telefone = dados['whatsapp']
    if telefone:
        if not re.fullmatch(r'\+?[0-9() .-]+', telefone):
            raise ValueError('WhatsApp inválido.')
        numeros = re.sub(r'[^0-9]', '', telefone)
        if not telefone.startswith('+') and len(numeros) in (10, 11):
            numeros = '55' + numeros
        if not re.fullmatch(r'[1-9][0-9]{9,14}', numeros):
            raise ValueError('Informe o WhatsApp com DDD e código do país.')
        dados['whatsapp'] = numeros
    dados['instagram'] = dados['instagram'].lstrip('@')
    if dados['instagram'] and not re.fullmatch(r'[A-Za-z0-9._]{1,30}', dados['instagram']):
        raise ValueError('Informe somente o usuário do Instagram, sem link.')
    if dados['url_publica']:
        url = urlsplit(dados['url_publica'])
        if (url.scheme != 'https' or not url.hostname or url.username or url.password
                or len(dados['url_publica']) > 500 or any(c.isspace() for c in dados['url_publica'])):
            raise ValueError('Informe um endereço público HTTPS válido.')
    return dados


iniciar_banco()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SessionMiddleware, secret_key=ler_config('segredo'),
                   session_cookie='nfc_sessao', max_age=3600, same_site='strict',
                   https_only=os.environ.get('NFC_HTTPS') == '1')


def csrf(request):
    if 'csrf' not in request.session:
        request.session['csrf'] = secrets.token_urlsafe(32)
    return request.session['csrf']


def conferir_csrf(request, token):
    if not hmac.compare_digest(request.session.get('csrf', '').encode(), token.encode()) or not token:
        raise HTTPException(403, 'Formulário expirado. Atualize a página.')


def pagina(arquivo, status=200, **dados):
    return HTMLResponse(templates.get_template(arquivo).render(**dados), status_code=status,
                        headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer'})


@app.get('/')
def inicio():
    dados = carregar_dados()
    pix = gerar_pix(dados['chave'], dados['nome'], dados['cidade']) if dados['chave'] else ''
    return pagina('index.html', nome=dados['nome'] or 'Minha empresa', pix=pix,
                  telefone=dados['whatsapp'], instagram=dados['instagram'])


@app.get('/qr/{tipo}.png')
def mostrar_qr(tipo: str):
    dados = carregar_dados()
    if tipo == 'pix' and dados['chave']:
        texto = gerar_pix(dados['chave'], dados['nome'], dados['cidade'])
    elif tipo == 'acesso' and dados['url_publica']:
        texto = dados['url_publica']
    else:
        raise HTTPException(404, 'QR Code ainda não configurado.')
    return Response(gerar_qr(texto), media_type='image/png', headers={'Cache-Control': 'no-store'})


# Limite básico de tentativas (em memória, para o protótipo local).
tentativas = {}


@app.get('/login')
def login(request: Request):
    if request.session.get('admin'):
        return RedirectResponse('/admin', status_code=303)
    return pagina('login.html', csrf=csrf(request), erro='', configurado=bool(ler_config('senha')))


@app.post('/login')
def entrar(request: Request, senha: str = Form(...), token: str = Form(...)):
    conferir_csrf(request, token)
    agora = time.monotonic()
    ip = request.client.host if request.client else 'local'
    for endereco in list(tentativas):
        if agora - tentativas[endereco][1] > 60:
            del tentativas[endereco]
    quantidade, inicio = tentativas.get(ip, (0, agora))
    if quantidade >= 5:
        return pagina('login.html', 429, csrf=csrf(request), erro='Muitas tentativas. Tente em um minuto.', configurado=True)
    if not senha_correta(senha):
        tentativas[ip] = (quantidade + 1, inicio)
        return pagina('login.html', 401, csrf=csrf(request), erro='Senha incorreta.', configurado=bool(ler_config('senha')))
    tentativas.pop(ip, None)
    request.session.clear()
    request.session['admin'] = True
    csrf(request)
    return RedirectResponse('/admin', status_code=303)


@app.get('/admin')
def painel(request: Request, salvo: bool = False):
    if not request.session.get('admin'):
        return RedirectResponse('/login', status_code=303)
    return pagina('admin.html', dados=carregar_dados(), csrf=csrf(request), erro='', salvo=salvo)


@app.post('/admin')
def cadastro(request: Request, token: str = Form(...), nome: str = Form(...),
             cidade: str = Form(...), tipo: str = Form(...), chave: str = Form(...),
             whatsapp: str = Form(''), instagram: str = Form(''), url_publica: str = Form('')):
    if not request.session.get('admin'):
        raise HTTPException(403, 'Faça login para alterar os dados.')
    conferir_csrf(request, token)
    dados = dict(nome=nome, cidade=cidade, tipo=tipo, chave=chave, whatsapp=whatsapp,
                 instagram=instagram, url_publica=url_publica)
    try:
        salvar_dados(validar_dados(dados))
    except ValueError as erro:
        return pagina('admin.html', 400, dados=dados, csrf=csrf(request), erro=str(erro), salvo=False)
    return RedirectResponse('/admin?salvo=true', status_code=303)


@app.post('/sair')
def sair(request: Request, token: str = Form(...)):
    conferir_csrf(request, token)
    request.session.clear()
    return RedirectResponse('/login', status_code=303)


if __name__ == '__main__':
    if '--trocar-senha' in sys.argv or not ler_config('senha'):
        cadastrar_senha()
        if '--trocar-senha' in sys.argv:
            sys.exit(0)
    # Reimporta o app para usar o segredo atualizado da sessão.
    uvicorn.run('app:app', host='127.0.0.1', port=8000)
