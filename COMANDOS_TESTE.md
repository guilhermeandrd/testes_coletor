# Comandos de Teste do Coletor Radar Livre

## Preparação do Ambiente

```bash
# Entrar no diretório do coletor
cd /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector

# Verificar estrutura
ls -la

# Verificar configuração (sem expor credenciais)
cat config.py | grep -v PASSWORD

# Instalar dependências de teste (se necessário)
pip install requests pytest
```

---

## 1. Teste Unitário do Modelo (Serialização)

```bash
# Criar script rápido de teste do serialize()
cat > /tmp/test_serialize.py << 'EOF'
import sys
sys.path.insert(0, '/home/guilhermeandrade/Área de trabalho/meus-projetos/rd/RadarLivreCollector')

from models import ADSBInfo

# Criar instância mock
info = ADSBInfo(
    collector="12345678-1234-1234-1234-123456789012",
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

import json
print(json.dumps(info.serialize(), indent=2, ensure_ascii=False))
EOF

python /tmp/test_serialize.py
```

---

## 2. Teste de Envio JSON (com httpbin.org - não requer servidor)

```bash
cd /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/testes_coletor

# Teste básico (sem auth, usa httpbin)
python teste_envio_json.py --no-auth

# Teste com autenticação (para servidor real)
python teste_envio_json.py \
    --url http://localhost:8000/api/adsb_info/ \
    --login seu_usuario \
    --password sua_senha \
    --collector-id 12345678-1234-1234-1234-123456789012

# Teste incluindo hello/presença
python teste_envio_json.py \
    --url http://localhost:8000/api/adsb_info/ \
    --login seu_usuario \
    --password sua_senha \
    --test-hello
```

---

## 3. Teste com curl (direto, sem Python)

```bash
# Enviar payload para httpbin (teste)
curl -X POST https://httpbin.org/post \
  -H "Content-Type: application/json" \
  -d @exemplo_payload.json

# Enviar para servidor local (com auth)
curl -X POST http://localhost:8000/api/adsb_info/ \
  -H "Content-Type: application/json" \
  -u usuario:senha \
  -d @exemplo_payload.json

# Testar hello/presença (PUT)
curl -X PUT http://localhost:8000/api/collector/12345678-1234-1234-1234-123456789012/ \
  -H "Content-Type: application/json" \
  -u usuario:senha \
  -d '{"id": "12345678-1234-1234-1234-123456789012"}'
```

---

## 4. Verificar Logs do Coletor (se estiver rodando)

```bash
# Ver logs em tempo real
tail -f /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector/log/receptor.log

# Ver últimas 100 linhas
tail -100 /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector/log/receptor.log

# Filtrar apenas envios para servidor
grep "Sending data to server" /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector/log/receptor.log

# Filtrar hellos
grep "Sending hello to server" /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector/log/receptor.log
```

---

## 5. Rodar o Coletor Localmente (para teste de integração)

```bash
cd /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector

# Configurar (já feito se config.py existe)
# sudo ./CONFIGURE.sh

# Iniciar receptor (precisa de receptor ADS-B físico ou simulado)
# sudo ./startReceptor.py

# Ou rodar direto com Python (para debug)
python startReceptor.py
```

> **Nota:** O coletor precisa de um dispositivo ADS-B conectado em `/dev/ttyACM0` (configurável em `config.py:11`). Para testes sem hardware, use o `DataOutput` que simula mensagens (`network/dataOutput.py:34-49` lê de `tests/msg.txt`).

---

## 6. Simular Mensagens ADS-B (sem hardware)

```bash
# Ver mensagens de teste disponíveis
cat /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector/tests/msg.txt

# O DataOutput envia essas mensagens na porta 30003 (config: DATA_OUTPUT_PORT)
# Para testar, inicie o DataOutput em outro terminal:
cd /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector
python -c "
from network.dataOutput import DataOutput
import time
out = DataOutput('127.0.0.1', 30003)
out.start()
time.sleep(2)
print('DataOutput rodando na porta 30003...')
while True: time.sleep(1)
"
```

---

## 7. Validar JSON Gerado pelo Coletor

```bash
# Script para capturar e validar JSON real do coletor
cat > /tmp/capture_json.py << 'EOF'
import json
import sys

# Simula o que o DataUploader faz (models/__init__.py serialize)
from models import ADSBInfo

# Exemplo com dados reais de um avião
info = ADSBInfo(
    collector="test-collector-id",
    modeSCode="484196",  # ICAO hex
    callsign="GOL1234",
    latitude=-23.5505,
    longitude=-46.6333,
    altitude=35000,
    horizontalVelocity=450,
    groundTrackHeading=270,
    verticalVelocity=0,
    messageDataId="8D48419620C382D690C8AC2863A7",
    messageDataPositionEven="8D48419620C382D690C8AC2863A7",
    messageDataPositionOdd="8D48419620C382D690C8AC2863A7",
    messageDataVelocity="8D48419620C382D690C8AC2863A7",
    timestamp=1700000000000,
    timestampSent=1700000000000
)

payload = [info.serialize()]
print(json.dumps(payload, indent=2, ensure_ascii=False))

# Validar campos obrigatórios
required = ['collectorKey', 'modeSCode', 'callsign', 'latitude', 'longitude', 'altitude']
for field in required:
    if field not in payload[0]:
        print(f"AVISO: Campo obrigatório ausente: {field}", file=sys.stderr)
    elif not payload[0][field]:
        print(f"AVISO: Campo vazio: {field}", file=sys.stderr)

print("\n✓ Validação básica OK", file=sys.stderr)
EOF

cd /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector
python /tmp/capture_json.py
```

---

## 8. Teste de Carga Básico (simular múltiplos envios)

```bash
# Enviar 10 batches sequenciais para testar buffer/throughput
for i in {1..10}; do
    echo "Batch $i..."
    python /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/testes_coletor/teste_envio_json.py --no-auth 2>&1 | grep -E "(Status|SUCESSO|FALHA|Enviando)"
    sleep 0.5  # Simula intervalo de 500ms
done
```

---

## 9. Verificar Configuração Atual

```bash
cat /home/guilhermeandrade/Área\ de\ trabalho/meus-projetos/rd/RadarLivreCollector/config.py
```

Saída esperada:
```
SERVER_HOST = "127.0.0.1:8000"
LOGIN = "username"
PASSWORD = "password"
COLLECTOR_ID = "12345678-1234-1234-1234-123456789012"
DATABASE_DIR = "data"
LOG_DIR = "log"
COLLECTOR_ADDRESS = '/dev/ttyACM0'
MAX_MESSAGE_AGE = 60 * 1000
DATA_OUTPUT_ENABLED = False
DATA_OUTPUT_HOST = "127.0.0.1"
DATA_OUTPUT_PORT = 30003
LOCAL_DATA_ENABLED = False
```

---

## 10. Resumo dos Parâmetros de Tempo (para documentação)

| Parâmetro | Valor | Arquivo | Descrição |
|-----------|-------|---------|-----------|
| `sendADSBInfoInterval` | 500 ms | `dataUploader.py:28` | Intervalo entre batches de posições |
| `sendHelloInterval` | 60000 ms | `dataUploader.py:28` | Intervalo entre hellos/presença |
| `bufferSizeLimit` | 2048 | `dataUploader.py:28` | Máximo de posições no buffer |
| `MAX_MESSAGE_AGE` | 60000 ms | `config.py:12` | Idade máx de msg raw (1 min) |
| Loop sleep | 1 ms | `dataUploader.py:50` | Granularidade do loop principal |

---

## 11. Testes Automatizados Disponíveis

```bash
# Testes de comportamento (6 testes: serialização, buffer, intervalos, hello, endpoints, config)
python test_coletor_behavior.py

# Testes adicionais (5 testes: retentativa, schema, mock server, thread safety, expiração)
python test_adicionais.py

# Rodar todos
python test_coletor_behavior.py && python test_adicionais.py
```

### Cobertura dos Testes

| Arquivo | Testes | O que valida |
|---------|--------|--------------|
| `test_coletor_behavior.py` | 6 | Serialização, buffer FIFO, intervalos (500ms/60s), hello payload, endpoints, config |
| `test_adicionais.py` | 5 | Retentativa em falha, schema JSON (16 campos), mock server HTTP, thread safety (RLock), expiração MAX_MESSAGE_AGE |