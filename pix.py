import re
import unicodedata
from binascii import crc_hqx
from io import BytesIO

import qrcode


def normalizar_chave(tipo, chave):
    chave = chave.strip()
    if tipo in ('CPF', 'CNPJ'):
        tamanho = 11 if tipo == 'CPF' else 14
        if not re.fullmatch(r'[0-9.\-/]+', chave):
            raise ValueError('Informe somente os números do documento.')
        chave = re.sub(r'[^0-9]', '', chave)
        if len(chave) != tamanho:
            raise ValueError(f'{tipo} deve ter {tamanho} números.')
    elif tipo == 'Celular':
        if not re.fullmatch(r'\+?[0-9() .-]+', chave):
            raise ValueError('Telefone inválido.')
        numeros = re.sub(r'[^0-9]', '', chave)
        if not chave.startswith('+') and len(numeros) in (10, 11):
            numeros = '55' + numeros
        chave = '+' + numeros
        if not re.fullmatch(r'\+[1-9][0-9]{7,14}', chave):
            raise ValueError('Informe o celular com DDD e código do país.')
    elif tipo == 'E-mail':
        chave = chave.lower()
        if not chave.isascii() or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', chave) or len(chave) > 77:
            raise ValueError('E-mail inválido ou maior que 77 caracteres.')
    elif tipo == 'Chave aleatória':
        chave = chave.lower()
        if not re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', chave):
            raise ValueError('Informe a chave aleatória completa do seu banco.')
    else:
        raise ValueError('Selecione um tipo de chave Pix.')
    return chave


def campo(numero, texto):
    # Cada campo do BR Code tem identificador, tamanho e conteúdo.
    if len(texto) > 99:
        raise ValueError('Campo Pix excede 99 caracteres.')
    return f'{numero}{len(texto):02d}{texto}'


def texto_pix(texto, limite):
    texto = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode()
    texto = re.sub(r'[^A-Za-z0-9 ]', ' ', texto)
    texto = ' '.join(texto.split())[:limite].strip()
    if not texto:
        raise ValueError('Nome e cidade precisam conter letras ou números.')
    return texto


def gerar_pix(chave, nome, cidade):
    conta = campo('00', 'br.gov.bcb.pix') + campo('01', chave)
    codigo = campo('00', '01') + campo('26', conta)
    codigo += campo('52', '0000') + campo('53', '986')
    codigo += campo('58', 'BR') + campo('59', texto_pix(nome, 25))
    codigo += campo('60', texto_pix(cidade, 15))
    codigo += campo('62', campo('05', '***')) + '6304'
    # CRC16 confere a integridade do código, não a existência da chave.
    return codigo + f'{crc_hqx(codigo.encode("ascii"), 0xFFFF):04X}'


def gerar_qr(texto):
    qr = qrcode.QRCode(box_size=10, border=4)
    qr.add_data(texto)
    qr.make(fit=True)
    arquivo = BytesIO()
    qr.make_image().save(arquivo, format='PNG')
    return arquivo.getvalue()
