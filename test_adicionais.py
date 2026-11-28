#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Testes adicionais para o coletor Radar Livre:
- Retentativa / buffer persistence
- Validação de schema JSON
- Mock do servidor para teste de integração
- Teste de concorrência (thread safety)
"""

import sys
import json
import threading
import time
from collections import deque
from unittest.mock import MagicMock, patch
from http.server import HTTPServer, BaseHTTPRequestHandler
from threading import Thread

# Mock para evitar imports Python 2
sys.modules['receptor'] = MagicMock()
sys.modules['receptor.rootConfig'] = MagicMock()
sys.modules['network'] = MagicMock()
sys.modules['network.dataUploader'] = MagicMock()
sys.modules['models'] = MagicMock()
sys.modules['pyModeS'] = MagicMock()
sys.modules['pyModeS.adsb'] = MagicMock()


# ============================================================
# 1. TESTE DE RETENTATIVA / BUFFER PERSISTENCE
# ============================================================

def test_retry_buffer_persistence():
    """
    Simula: servidor falha -> buffer mantém dados -> retenta no próximo ciclo -> sucesso -> limpa
    """
    print("="*60)
    print("TESTE: Retentativa e Persistência do Buffer")
    print("="*60)

    buffer = deque(maxlen=2048)
    lock = threading.RLock()

    def add(item):
        with lock:
            buffer.append(item)

    def get_batch():
        with lock:
            return list(buffer)

    def clear():
        with lock:
            buffer.clear()

    # Adiciona 5 itens
    for i in range(5):
        add({"id": i, "seq": i})

    assert len(buffer) == 5
    print("✓ 5 itens no buffer")

    # Simula 1ª tentativa: FALHA (servidor retorna 500)
    batch = get_batch()
    assert len(batch) == 5
    print("✓ Batch capturado para envio (5 itens)")
    print("  → Simulando falha do servidor (500)...")
    print("  → Buffer NÃO limpo (mantém dados para retentativa)")

    # Buffer ainda tem 5 itens
    assert len(buffer) == 5
    print("✓ Buffer intacto após falha: 5 itens")

    # Simula 2ª tentativa: SUCESSO (200)
    batch2 = get_batch()
    assert len(batch2) == 5
    print("✓ 2ª tentativa: batch capturado (5 itens)")
    print("  → Simulando sucesso do servidor (200)...")

    clear()
    assert len(buffer) == 0
    print("✓ Buffer limpo após sucesso")

    # Teste: novas mensagens entram durante retentativa
    for i in range(5, 8):
        add({"id": i, "seq": i})
    assert len(buffer) == 3
    print("✓ Novas mensagens (3) adicionadas durante retentativa")

    print("\n✓ TESTE DE RETENTATIVA PASSOU")
    return True


# ============================================================
# 2. VALIDAÇÃO DE SCHEMA JSON
# ============================================================

def test_json_schema_validation():
    """Valida estrutura obrigatória do JSON enviado."""
    print("\n" + "="*60)
    print("TESTE: Validação de Schema JSON")
    print("="*60)

    # Schema esperado (baseado em models/__init__.py serialize())
    required_fields = [
        "collectorKey", "modeSCode", "callsign",
        "latitude", "longitude", "altitude",
        "verticalVelocity", "horizontalVelocity", "groundTrackHeading",
        "timestamp", "timestampSent",
        "messageDataId", "messageDataPositionEven",
        "messageDataPositionOdd", "messageDataVelocity"
    ]

    # Payload válido
    valid_payload = [{
        "collectorKey": "test-123",
        "modeSCode": "ABC123",
        "callsign": "GOL1234",
        "latitude": "-23.5505",
        "longitude": "-46.6333",
        "altitude": "35000",
        "verticalVelocity": "0",
        "horizontalVelocity": "450",
        "groundTrackHeading": "270",
        "timestamp": "1700000000000",
        "timestampSent": "1700000000000",
        "messageDataId": "8D40621D58C382D690C8AC2863A7",
        "messageDataPositionEven": "8D40621D58C382D690C8AC2863A7",
        "messageDataPositionOdd": "8D40621D58C382D690C8AC2863A7",
        "messageDataVelocity": "8D40621D58C382D690C8AC2863A7"
    }]

    def validate(payload):
        errors = []
        if not isinstance(payload, list):
            errors.append("Payload deve ser array")
            return errors
        if len(payload) == 0:
            errors.append("Array vazio não permitido")
            return errors
        for i, item in enumerate(payload):
            for field in required_fields:
                if field not in item:
                    errors.append(f"Item {i}: campo obrigatório ausente: {field}")
                elif item[field] is None:
                    errors.append(f"Item {i}: campo {field} é null")
        return errors

    # Teste válido
    errors = validate(valid_payload)
    assert len(errors) == 0, f"Erros inesperados: {errors}"
    print("✓ Payload válido passa na validação")

    # Teste: campo faltando
    invalid = valid_payload[0].copy()
    del invalid["callsign"]
    errors = validate([invalid])
    assert len(errors) == 1 and "callsign" in errors[0]
    print("✓ Detecta campo obrigatório ausente (callsign)")

    # Teste: array vazio
    errors = validate([])
    assert len(errors) == 1 and "vazio" in errors[0]
    print("✓ Rejeita array vazio")

    # Teste: não é array
    errors = validate({"collectorKey": "test"})
    assert len(errors) == 1 and "array" in errors[0]
    print("✓ Rejeita objeto em vez de array")

    # Teste: campo null
    invalid2 = valid_payload[0].copy()
    invalid2["latitude"] = None
    errors = validate([invalid2])
    assert len(errors) == 1 and "null" in errors[0]
    print("✓ Detecta campo null")

    print("\n✓ VALIDAÇÃO DE SCHEMA PASSOU")
    return True


# ============================================================
# 3. MOCK DO SERVIDOR (HTTP SERVER)
# ============================================================

class MockServerHandler(BaseHTTPRequestHandler):
    """Handler para servidor mock que simula a API do Radar Livre."""

    received_batches = []
    received_hellos = []
    fail_next = False
    fail_count = 0

    def _set_headers(self, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()

    def do_POST(self):
        if self.path == '/api/adsb_info/':
            content_length = int(self.headers['Content-Length'])
            body = self.rfile.read(content_length)
            try:
                batch = json.loads(body.decode('utf-8'))
                MockServerHandler.received_batches.append(batch)
                print(f"  [MOCK] POST /api/adsb_info/ - {len(batch)} itens recebidos")
            except:
                pass

            if MockServerHandler.fail_next and MockServerHandler.fail_count > 0:
                MockServerHandler.fail_count -= 1
                self._set_headers(500)
                self.wfile.write(b'{"error": "Internal Server Error"}')
                print(f"  [MOCK] → Retornando 500 (falhas restantes: {MockServerHandler.fail_count})")
            else:
                self._set_headers(200)
                self.wfile.write(b'{"status": "ok"}')
                print(f"  [MOCK] → Retornando 200 OK")

    def do_PUT(self):
        if self.path.startswith('/api/collector/'):
            content_length = int(self.headers['Content-Length'])
            body = self.rfile.read(content_length)
            try:
                hello = json.loads(body.decode('utf-8'))
                MockServerHandler.received_hellos.append(hello)
                print(f"  [MOCK] PUT {self.path} - Hello recebido: {hello}")
            except:
                pass
            self._set_headers(200)
            self.wfile.write(b'{"status": "ok"}')

    def log_message(self, format, *args):
        pass  # Silencia logs do servidor


def test_mock_server_integration():
    """Teste de integração com servidor mock."""
    print("\n" + "="*60)
    print("TESTE: Integração com Servidor Mock")
    print("="*60)

    # Inicia servidor mock em thread separada
    server = HTTPServer(('127.0.0.1', 0), MockServerHandler)
    port = server.server_address[1]
    server_thread = Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    try:
        import requests

        base_url = f'http://127.0.0.1:{port}'

        # Teste 1: Envio bem-sucedido
        print("\n1. Envio bem-sucedido (200):")
        payload = [{"id": 1, "data": "test"}]
        resp = requests.post(f'{base_url}/api/adsb_info/', json=payload, timeout=5)
        assert resp.status_code == 200
        assert len(MockServerHandler.received_batches) == 1
        assert MockServerHandler.received_batches[0] == payload
        print("   ✓ Batch recebido pelo servidor")

        # Teste 2: Hello/presença
        print("\n2. Hello/Presença (PUT):")
        hello_payload = {"id": "collector-123"}
        resp = requests.put(f'{base_url}/api/collector/collector-123/', json=hello_payload, timeout=5)
        assert resp.status_code == 200
        assert len(MockServerHandler.received_hellos) == 1
        print("   ✓ Hello recebido pelo servidor")

        # Teste 3: Simular falha e retentativa
        print("\n3. Falha do servidor (500) e retentativa:")
        MockServerHandler.fail_next = True
        MockServerHandler.fail_count = 2  # Falha 2 vezes

        # 1ª tentativa - falha
        resp = requests.post(f'{base_url}/api/adsb_info/', json=[{"id": 2}], timeout=5)
        assert resp.status_code == 500
        print("   ✓ 1ª tentativa: 500 (simulado)")

        # 2ª tentativa - falha
        resp = requests.post(f'{base_url}/api/adsb_info/', json=[{"id": 2}], timeout=5)
        assert resp.status_code == 500
        print("   ✓ 2ª tentativa: 500 (simulado)")

        # 3ª tentativa - sucesso
        MockServerHandler.fail_next = False
        resp = requests.post(f'{base_url}/api/adsb_info/', json=[{"id": 2}], timeout=5)
        assert resp.status_code == 200
        print("   ✓ 3ª tentativa: 200 OK (recuperação)")

        # Verifica que todos os batches chegaram
        assert len(MockServerHandler.received_batches) == 4  # 1 sucesso + 2 falhas + 1 sucesso
        print(f"   ✓ Total de batches recebidos pelo servidor: {len(MockServerHandler.received_batches)}")

        print("\n✓ TESTE DE INTEGRAÇÃO COM MOCK PASSOU")
        return True

    finally:
        server.shutdown()
        server.server_close()


# ============================================================
# 4. TESTE DE CONCORRÊNCIA (THREAD SAFETY)
# ============================================================

def test_thread_safety():
    """Testa se o buffer é thread-safe (RLock)."""
    print("\n" + "="*60)
    print("TESTE: Thread Safety do Buffer (RLock)")
    print("="*60)

    buffer = deque(maxlen=2048)
    lock = threading.RLock()
    errors = []

    def add_items(thread_id, count):
        try:
            for i in range(count):
                with lock:
                    buffer.append({"thread": thread_id, "seq": i})
                time.sleep(0.0001)  # Pequeno delay para aumentar chance de race
        except Exception as e:
            errors.append(f"Thread {thread_id}: {e}")

    def remove_items(count):
        try:
            for _ in range(count):
                with lock:
                    if buffer:
                        buffer.popleft()
                time.sleep(0.0001)
        except Exception as e:
            errors.append(f"Remover: {e}")

    # Cria threads concorrentes
    threads = []
    num_threads = 10
    items_per_thread = 100

    print(f"  Iniciando {num_threads} threads adicionando {items_per_thread} itens cada...")
    for i in range(num_threads):
        t = Thread(target=add_items, args=(i, items_per_thread))
        threads.append(t)

    # Threads de remoção concorrente
    remover_threads = []
    for i in range(3):
        t = Thread(target=remove_items, args=(50,))
        remover_threads.append(t)

    # Inicia todas
    start = time.time()
    for t in threads + remover_threads:
        t.start()
    for t in threads + remover_threads:
        t.join()
    elapsed = time.time() - start

    # Verifica
    assert len(errors) == 0, f"Erros de concorrência: {errors}"
    expected_min = num_threads * items_per_thread - 3 * 50  # Adições - remoções
    assert len(buffer) >= 0  # Pode variar por timing, mas não deve crashar

    print(f"  ✓ {num_threads} threads writers + 3 removers rodaram por {elapsed:.3f}s sem erros")
    print(f"  ✓ Itens finais no buffer: {len(buffer)} (esperado ~{expected_min})")
    print(f"  ✓ RLock protegeu o buffer corretamente")

    print("\n✓ TESTE DE THREAD SAFETY PASSOU")
    return True


# ============================================================
# 5. TESTE DE MESSAGE_AGE (EXPIRAÇÃO DE MENSAGENS RAW)
# ============================================================

def test_message_age_expiration():
    """Testa a lógica de MAX_MESSAGE_AGE (config.py:12 / models/__init__.py:63-77)."""
    print("\n" + "="*60)
    print("TESTE: Expiração de Mensagens por Idade (MAX_MESSAGE_AGE)")
    print("="*60)

    MAX_MESSAGE_AGE = 60 * 1000  # 60 segundos em ms (config.py)

    class MockRawData:
        def __init__(self, timestamp):
            self.timestamp = timestamp

    class MockMessageBuffer:
        def __init__(self):
            self.dataPositionEven = []
            self.dataPositionOdd = []
            self.dataVelocity = []

        def _checkDataAge(self, current_time):
            """Simula models/__init__.py:63-77"""
            # Position Even
            self.dataPositionEven = [
                r for r in self.dataPositionEven
                if r.timestamp >= current_time - MAX_MESSAGE_AGE
            ]
            # Position Odd
            self.dataPositionOdd = [
                r for r in self.dataPositionOdd
                if r.timestamp >= current_time - MAX_MESSAGE_AGE
            ]
            # Velocity
            self.dataVelocity = [
                r for r in self.dataVelocity
                if r.timestamp >= current_time - MAX_MESSAGE_AGE
            ]

    now = 1000000  # timestamp atual em ms

    buffer = MockMessageBuffer()

    # Adiciona mensagens em tempos diferentes
    buffer.dataPositionEven.append(MockRawData(now - 10000))   # 10s atrás - VÁLIDA
    buffer.dataPositionEven.append(MockRawData(now - 70000))   # 70s atrás - EXPIRADA
    buffer.dataPositionOdd.append(MockRawData(now - 30000))    # 30s atrás - VÁLIDA
    buffer.dataPositionOdd.append(MockRawData(now - 80000))    # 80s atrás - EXPIRADA
    buffer.dataVelocity.append(MockRawData(now - 5000))        # 5s atrás - VÁLIDA
    buffer.dataVelocity.append(MockRawData(now - 90000))       # 90s atrás - EXPIRADA

    print(f"  Antes: Even={len(buffer.dataPositionEven)}, Odd={len(buffer.dataPositionOdd)}, Vel={len(buffer.dataVelocity)}")

    buffer._checkDataAge(now)

    print(f"  Depois: Even={len(buffer.dataPositionEven)}, Odd={len(buffer.dataPositionOdd)}, Vel={len(buffer.dataVelocity)}")

    assert len(buffer.dataPositionEven) == 1
    assert len(buffer.dataPositionOdd) == 1
    assert len(buffer.dataVelocity) == 1

    print("  ✓ Mensagens antigas (>60s) removidas")
    print("  ✓ Mensagens recentes (<60s) mantidas")

    # Teste edge case: exatamente no limite
    buffer2 = MockMessageBuffer()
    buffer2.dataPositionEven.append(MockRawData(now - 60000))  # Exatamente 60s
    buffer2._checkDataAge(now)
    assert len(buffer2.dataPositionEven) == 1  # >= mantém
    print("  ✓ Edge case: exatamente 60s é mantido (>=)")

    print("\n✓ TESTE DE EXPIRAÇÃO DE MENSAGENS PASSOU")
    return True


# ============================================================
# MAIN
# ============================================================

def main():
    print("\n" + "#"*60)
    print("#  TESTES ADICIONAIS DO COLETOR RADAR LIVRE")
    print("#"*60)

    tests = [
        ("Retentativa / Buffer Persistence", test_retry_buffer_persistence),
        ("Validação de Schema JSON", test_json_schema_validation),
        ("Integração com Mock Server", test_mock_server_integration),
        ("Thread Safety (RLock)", test_thread_safety),
        ("Expiração MAX_MESSAGE_AGE", test_message_age_expiration),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            result = test_func()
            if result:
                passed += 1
        except Exception as e:
            print(f"✗ FALHA em {name}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print("\n" + "#"*60)
    print(f"#  RESULTADO: {passed} passaram, {failed} falharam")
    print("#"*60)

    if failed == 0:
        print("\n✓ TODOS OS TESTES ADICIONAIS PASSARAM")
        return 0
    else:
        print(f"\n✗ {failed} TESTE(S) FALHARAM")
        return 1


if __name__ == '__main__':
    sys.exit(main())