# Pix NFC

Sistema web para concentrar o pagamento via Pix e os contatos de um pequeno negócio em uma página. A ideia é usar o endereço dessa página em uma etiqueta NFC: o cliente aproxima o celular, abre o link e escolhe como pagar ou entrar em contato.

## O que o sistema faz

- Cadastro de nome, cidade, chave Pix, WhatsApp e Instagram.
- Geração de QR Code Pix estático e código copia e cola, sem valor fixo.
- Painel administrativo com senha e proteção CSRF.
- Armazenamento local em SQLite.
- QR Code para o endereço público da página.

## Tecnologias

Python, FastAPI, Jinja2, SQLite, HTML, CSS e JavaScript.

## Como rodar

Com o Python 3.10 ou superior instalado, abra o terminal na pasta do projeto:

```bash
python -m venv .venv
```

Ative o ambiente virtual. No Windows (Prompt de Comando):

```bat
.venv\Scripts\activate.bat
```

No Linux ou macOS:

```bash
source .venv/bin/activate
```

Instale as dependências e inicie o servidor:

```bash
python -m pip install -r requirements.txt
python app.py
```

Na primeira execução, cadastre uma senha de pelo menos 12 caracteres no terminal. A senha não aparece enquanto é digitada.

- Página pública: http://127.0.0.1:8000
- Painel: http://127.0.0.1:8000/admin

Para trocar a senha, pare o servidor e execute `python app.py --trocar-senha`.

## Como usar com NFC

1. Hospede a aplicação em um servidor Python com HTTPS e armazenamento persistente.
2. Cadastre os dados do estabelecimento e o endereço público no painel.
3. Grave esse endereço como uma URL em uma etiqueta NFC usando um aplicativo de gravação compatível.
4. Para pagar, o cliente abre a página e usa o QR Code ou o Pix copia e cola no aplicativo bancário.

O projeto não grava a etiqueta diretamente nem confirma pagamentos. A chave Pix precisa ser válida e estar cadastrada em uma instituição financeira. O banco de dados é criado automaticamente e não deve ser versionado. Para hospedagem, configure `NFC_BANCO` com um caminho persistente e `NFC_HTTPS=1` quando a aplicação estiver atrás de HTTPS. Inicialize a senha no servidor antes de expor o painel. O limite de tentativas de login é local ao processo; o protótipo não passou por auditoria de segurança para produção.

## Testes

```bash
python -m pip install -r requirements-dev.txt
python teste.py
```

Os testes usam um banco temporário e dados fictícios, sem executar pagamentos reais.
