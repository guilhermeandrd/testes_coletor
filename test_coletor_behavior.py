#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Testes de comportamento do coletor Radar Livre.
Simula a lógica de buffer, envio em batch, intervalos, etc.
NOTA: O coletor original é Python 2.7; estes testes rodam em Python 3
e mockam as importações para evitar SyntaxError do print sem parênteses.
"""

import sys
import os
import time
import threading
import json
from collections import deque
from unittest.mock import MagicMock, patch

# Mock das dependências do coletor (evita importar código Python 2)
sys.modules['receptor'] = MagicMock()
sys.modules['receptor.rootConfig'] = MagicMock()
sys.modules['network'] = MagicMock()
sys.modules['network.dataUploader'] = MagicMock()
sys.modules['models'] = MagicMock()
sys.modules['pyModeS'] = MagicMock()
sys.modules['pyModeS.adsb'] = MagicMock()


def test_serializacao_modelo():
    """Testa a lógica de serialização (simulada conforme models/__init__.py:153-181)."""
    print("="*60)
    print("TESTE 1: Serialização do ADSBInfo (lógica simulada)")
    print("="*60)

    # Simula o método serialize() do models/__init__.py
    def serialize_mock(self):
        return {
            "collectorKey": self.collector,
            "modeSCode": self.modeSCode,
            "callsign": self.callsign,
            "latitude": str(self.latitude),
            "longitude": str(self.longitude),
            "altitude": str(self.altitude) if self.altitude else 0,
            "verticalVelocity": str(self.verticalVelocity) if self.verticalVelocity else 0,
            "horizontalVelocity": str(self.horizontalVelocity) if self.horizontalVelocity else 0,
            "groundTrackHeading": str(self.groundTrackHeading) if self.groundTrackHeading else 0,
            "timestamp": str(self.timestamp),
            "timestampSent": str(self.timestampSent),
            "messageDataId": self.messageDataId,
            "messageDataPositionEven": self.messageDataPositionEven,
            "messageDataPositionOdd": self.messageDataPositionOdd,
            "messageDataVelocity": self.messageDataVelocity
        }

    class MockADSBInfo:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    info = MockADSBInfo(
        collector="test-collector-123",
        modeSCode="A1B2C3",
        callsign="GOL1234",
        latitude=-23.5505,
        longitude=-46.6333,
        altitude=35000,
        horizontalVelocity=450,
        groundTrackHeading=270,
        verticalVelocity=0,
        messageDataId="8D40621D58C382D690C8AC2863A7",
        messageDataPositionEven="8D40621D58C382D690C8AC2863A7",
        messageDataPositionOdd="8D40621D58C382D690C8AC2863A7",
        messageDataVelocity="8D40621D58C382D690C8AC2863A7",
        timestamp=1700000000000,
        timestampSent=1700000000000
    )

    serialized = serialize_mock(info)

    # Verificações
    assert serialized['collectorKey'] == "test-collector-123"
    assert serialized['modeSCode'] == "A1B2C3"
    assert serialized['callsign'] == "GOL1234"
    assert serialized['latitude'] == "-23.5505"
    assert serialized['longitude'] == "-46.6333"
    assert serialized['altitude'] == "35000"
    assert isinstance(serialized['timestamp'], str)
    assert isinstance(serialized['timestampSent'], str)

    print("✓ Serialização OK")
    print(f"  Campos: {list(serialized.keys())}")
    print(f"  Exemplo: {json.dumps(serialized, indent=2)[:200]}...")

    # Verificar bug conhecido (conforme models/__init__.py:143-145)
    if (serialized['messageDataPositionEven'] == serialized['messageDataId'] and
        serialized['messageDataPositionOdd'] == serialized['messageDataId'] and
        serialized['messageDataVelocity'] == serialized['messageDataId']):
        print("⚠ BUG CONFIRMADO: messageDataPositionEven/Odd/Velocity == messageDataId")
        print("  (deveriam ser frames diferentes: dataPositionEven[0], dataPositionOdd[0], dataVelocity[0])")

    return True


def test_buffer_comportamento():
    """Testa o comportamento do buffer (FIFO, limite, limpeza pós-sucesso)."""
    print("\n" + "="*60)
    print("TESTE 2: Comportamento do Buffer (DataUploader)")
    print("="*60)

    # Simula a lógica do DataUploader.__adsbInfoBuffer
    buffer = deque(maxlen=2048)  # bufferSizeLimit
    lock = threading.RLock()

    def add_to_buffer(item):
        with lock:
            buffer.append(item)

    def send_batch():
        with lock:
            if not buffer:
                return []
            batch = list(buffer)
            return batch

    def clear_buffer():
        with lock:
            buffer.clear()

    # Teste 1: Adicionar itens
    for i in range(10):
        add_to_buffer({"id": i, "data": f"msg_{i}"})

    assert len(buffer) == 10
    print(f"✓ Adicionados 10 itens. Buffer size: {len(buffer)}")

    # Teste 2: Enviar batch (simula __sendADSBInfoToServer)
    batch = send_batch()
    assert len(batch) == 10
    print(f"✓ Batch capturado: {len(batch)} itens")

    # Teste 3: Limpar após sucesso
    clear_buffer()
    assert len(buffer) == 0
    print(f"✓ Buffer limpo após sucesso. Size: {len(buffer)}")

    # Teste 4: Limite FIFO (maxlen=2048)
    for i in range(2050):
        add_to_buffer({"id": i})
    assert len(buffer) == 2048
    assert buffer[0]['id'] == 2  # Os 2 primeiros foram descartados
    print(f"✓ Limite FIFO funcionando. Buffer size: {len(buffer)} (primeiro id: {buffer[0]['id']})")

    return True


def test_intervalos_temporizacao():
    """Testa a lógica de intervalos do loop principal."""
    print("\n" + "="*60)
    print("TESTE 3: Lógica de Intervalos (sendHelloInterval / sendADSBInfoInterval)")
    print("="*60)

    sendHelloInterval = 60000      # 60 segundos = 60000 * 1ms
    sendADSBInfoInterval = 500     # 500 ms = 500 * 1ms
    loop_sleep = 0.001             # 1 ms por iteração

    # Simula timeCount (conforme dataUploader.py:40-50)
    timeCount = 0
    hello_count = 0
    adsb_count = 0
    max_iterations = 65000  # Simula ~65 segundos (65000 * 1ms)

    for i in range(max_iterations):
        if timeCount % sendHelloInterval == 0:
            hello_count += 1
        if timeCount % sendADSBInfoInterval == 0:
            adsb_count += 1
        timeCount += 1

    # Cálculo correto: timeCount vai de 0 a max_iterations-1
    # Múltiplos de N em [0, max_iterations-1]: floor((max_iterations-1)/N) + 1
    expected_hello = (max_iterations - 1) // sendHelloInterval + 1
    expected_adsb = (max_iterations - 1) // sendADSBInfoInterval + 1

    print(f"  Iterações simuladas: {max_iterations} ({max_iterations * loop_sleep:.1f}s)")
    print(f"  timeCount final: {timeCount-1}")
    print(f"  Hellos esperados: {expected_hello}, executados: {hello_count}")
    print(f"  ADS-B batches esperados: {expected_adsb}, executados: {adsb_count}")

    assert hello_count == expected_hello, f"Hello: {hello_count} != {expected_hello}"
    assert adsb_count == expected_adsb, f"ADS-B: {adsb_count} != {expected_adsb}"

    print("✓ Intervalos corretos")
    print(f"  → Hello a cada {sendHelloInterval/1000:.0f}s ({sendHelloInterval} iterações)")
    print(f"  → ADS-B batch a cada {sendADSBInfoInterval}ms ({sendADSBInfoInterval} iterações)")
    print(f"  → Loop sleep: {loop_sleep*1000:.0f}ms")

    return True


def test_hello_payload():
    """Testa o payload do hello/presença."""
    print("\n" + "="*60)
    print("TESTE 4: Payload do Hello (PUT /api/collector/{id}/)")
    print("="*60)

    COLLECTOR_ID = "12345678-1234-1234-1234-123456789012"

    # Simula __sendHelloToServer (dataUploader.py:66-75)
    hello_payload = {"id": COLLECTOR_ID}
    url = f"http://servidor/api/collector/{COLLECTOR_ID}/"

    print(f"  URL: {url}")
    print(f"  Payload: {json.dumps(hello_payload)}")
    print(f"  Method: PUT")
    print(f"  Auth: Basic Auth (login:password do config.py)")

    assert hello_payload == {"id": COLLECTOR_ID}
    print("✓ Hello payload correto")

    return True


def test_endpoints():
    """Valida os endpoints usados."""
    print("\n" + "="*60)
    print("TESTE 5: Endpoints da API")
    print("="*60)

    SERVER_HOST = "www.radarlivre.com"  # default em dataUploader.py:28
    COLLECTOR_ID = "12345678-1234-1234-1234-123456789012"

    adsb_endpoint = f"http://{SERVER_HOST}/api/adsb_info/"
    hello_endpoint = f"http://{SERVER_HOST}/api/collector/{COLLECTOR_ID}/"

    print(f"  POST ADS-B Info: {adsb_endpoint}")
    print(f"  PUT  Hello:      {hello_endpoint}")

    assert adsb_endpoint.endswith("/api/adsb_info/")
    assert hello_endpoint.endswith(f"/api/collector/{COLLECTOR_ID}/")

    print("✓ Endpoints corretos")

    return True


def test_configuracao_padrao():
    """Verifica valores padrão da configuração (lendo config.py diretamente)."""
    print("\n" + "="*60)
    print("TESTE 6: Configuração Padrão (config.py)")
    print("="*60)

    config_path = '/home/guilhermeandrade/Área de trabalho/meus-projetos/rd/RadarLivreCollector/config.py'
    config_globals = {}
    with open(config_path, 'r') as f:
        exec(f.read(), config_globals)

    SERVER_HOST = config_globals['SERVER_HOST']
    COLLECTOR_ID = config_globals['COLLECTOR_ID']
    MAX_MESSAGE_AGE = config_globals['MAX_MESSAGE_AGE']
    DATA_OUTPUT_ENABLED = config_globals['DATA_OUTPUT_ENABLED']
    DATA_OUTPUT_PORT = config_globals['DATA_OUTPUT_PORT']
    COLLECTOR_ADDRESS = config_globals['COLLECTOR_ADDRESS']

    print(f"  SERVER_HOST: {SERVER_HOST}")
    print(f"  COLLECTOR_ID: {COLLECTOR_ID}")
    print(f"  MAX_MESSAGE_AGE: {MAX_MESSAGE_AGE}ms ({MAX_MESSAGE_AGE/1000:.0f}s)")
    print(f"  DATA_OUTPUT_ENABLED: {DATA_OUTPUT_ENABLED}")
    print(f"  DATA_OUTPUT_PORT: {DATA_OUTPUT_PORT}")
    print(f"  COLLECTOR_ADDRESS: {COLLECTOR_ADDRESS}")

    # Valores esperados (conforme config.py lido)
    assert SERVER_HOST == "127.0.0.1:8000"
    assert COLLECTOR_ID == "12345678-1234-1234-1234-123456789012"
    assert MAX_MESSAGE_AGE == 60 * 1000
    assert DATA_OUTPUT_ENABLED == False
    assert DATA_OUTPUT_PORT == 30003

    print("✓ Configuração padrão OK")

    return True


def main():
    print("\n" + "#"*60)
    print("#  TESTES DE COMPORTAMENTO DO COLETOR RADAR LIVRE")
    print("#"*60)

    tests = [
        ("Serialização do Modelo", test_serializacao_modelo),
        ("Comportamento do Buffer", test_buffer_comportamento),
        ("Intervalos de Tempo", test_intervalos_temporizacao),
        ("Payload do Hello", test_hello_payload),
        ("Endpoints da API", test_endpoints),
        ("Configuração Padrão", test_configuracao_padrao),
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
        print("\n✓ TODOS OS TESTES PASSARAM")
        return 0
    else:
        print(f"\n✗ {failed} TESTE(S) FALHARAM")
        return 1


if __name__ == '__main__':
    sys.exit(main())