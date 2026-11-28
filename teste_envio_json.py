#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script de teste para simular o envio do JSON do coletor Radar Livre.

Uso:
    python teste_envio_json.py                    # Envia para httpbin.org (teste)
    python teste_envio_json.py --url http://localhost:8000/api/adsb_info/  # Servidor local
    python teste_envio_json.py --help             # Ajuda

Requer: requests (pip install requests)
"""

import sys
import json
import argparse
from pathlib import Path

try:
    import requests
except ImportError:
    print("Erro: biblioteca 'requests' não instalada.")
    print("Instale com: pip install requests")
    sys.exit(1)


def load_payload(json_file):
    """Carrega o payload JSON do arquivo."""
    with open(json_file, 'r') as f:
        return json.load(f)


def send_adsb_info(url, payload, auth=None, timeout=30):
    """
    Envia o payload ADS-B para o endpoint.

    Args:
        url: URL do endpoint (ex: http://host/api/adsb_info/)
        payload: Lista de dicionários (JSON array)
        auth: Tupla (login, password) para Basic Auth
        timeout: Timeout em segundos

    Returns:
        response object
    """
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }

    print(f"Enviando {len(payload)} registros para: {url}")
    print(f"Payload (primeiro item): {json.dumps(payload[0], indent=2) if payload else '[]'}")

    try:
        response = requests.post(
            url,
            json=payload,
            auth=auth,
            headers=headers,
            timeout=timeout
        )
        return response
    except requests.exceptions.ConnectionError:
        print(f"Erro: Não foi possível conectar em {url}")
        return None
    except requests.exceptions.Timeout:
        print(f"Erro: Timeout ({timeout}s)")
        return None
    except Exception as e:
        print(f"Erro inesperado: {e}")
        return None


def send_hello(url, collector_id, auth=None, timeout=30):
    """Envia o hello/presença do coletor (PUT)."""
    hello_url = f"{url.rstrip('/')}/collector/{collector_id}/"
    payload = {"id": collector_id}

    print(f"\nEnviando HELLO para: {hello_url}")

    try:
        response = requests.put(
            hello_url,
            json=payload,
            auth=auth,
            timeout=timeout
        )
        return response
    except Exception as e:
        print(f"Erro no hello: {e}")
        return None


def main():
    parser = argparse.ArgumentParser(
        description='Testa envio de dados ADS-B do coletor Radar Livre'
    )
    parser.add_argument(
        '--url',
        default='https://httpbin.org/post',
        help='URL do endpoint (padrão: httpbin.org para teste)'
    )
    parser.add_argument(
        '--collector-id',
        default='12345678-1234-1234-1234-123456789012',
        help='ID do coletor (UUID)'
    )
    parser.add_argument(
        '--login',
        default='username',
        help='Login para Basic Auth'
    )
    parser.add_argument(
        '--password',
        default='password',
        help='Senha para Basic Auth'
    )
    parser.add_argument(
        '--json-file',
        default='exemplo_payload.json',
        help='Arquivo JSON com payload de teste'
    )
    parser.add_argument(
        '--no-auth',
        action='store_true',
        help='Não usar autenticação (para httpbin)'
    )
    parser.add_argument(
        '--test-hello',
        action='store_true',
        help='Testar também o endpoint de hello/presença'
    )

    args = parser.parse_args()

    # Carrega payload
    json_path = Path(__file__).parent / args.json_file
    if not json_path.exists():
        print(f"Arquivo não encontrado: {json_path}")
        sys.exit(1)

    payload = load_payload(json_path)
    print(f"Carregado {len(payload)} registros de {json_path}")

    # Configura auth
    auth = None if args.no_auth else (args.login, args.password)

    # Testa envio de posições
    print("\n" + "="*60)
    print("TESTE: Envio de posições ADS-B (POST /api/adsb_info/)")
    print("="*60)

    response = send_adsb_info(args.url, payload, auth=auth)

    if response:
        print(f"\nStatus Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")
        try:
            print(f"Response Body: {json.dumps(response.json(), indent=2)}")
        except:
            print(f"Response Text: {response.text[:500]}")

        if 200 <= response.status_code < 300:
            print("\n✓ SUCESSO: Servidor aceitou o payload")
        else:
            print(f"\n✗ FALHA: Servidor retornou {response.status_code}")
    else:
        print("\n✗ FALHA: Erro na requisição")

    # Testa hello se solicitado
    if args.test_hello:
        base_url = args.url.replace('/api/adsb_info/', '').rstrip('/')
        hello_response = send_hello(base_url, args.collector_id, auth=auth)

        if hello_response:
            print(f"\nHello Status: {hello_response.status_code}")
            try:
                print(f"Hello Response: {json.dumps(hello_response.json(), indent=2)}")
            except:
                print(f"Hello Text: {hello_response.text[:500]}")


if __name__ == '__main__':
    main()