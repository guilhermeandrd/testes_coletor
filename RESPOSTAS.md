# Respostas às Perguntas sobre o Coletor Radar Livre

**Data:** 2026-11-28  
**Responsável:** Guilherme Andrade da Silva  
**Versão do Coletor:** Baseado no código do repositório `RadarLivreCollector` (sem tag de versão explícita no código; usa SemVer — ver tags no [GitHub](https://github.com/FelipePinhoUFC/RadarLivre/tags))  
**Python:** 2.7 (conforme README)

---

## 1. Qual versão do coletor está usando?

O coletor não expõe um número de versão no código (`__version__` ou similar). O versionamento segue **Semantic Versioning** e as versões disponíveis estão nas [tags do repositório oficial](https://github.com/FelipePinhoUFC/RadarLivre/tags).

O código roda em **Python 2.7** (conforme `README.md:23-24`).

---

## 2. Exemplo do JSON enviado (sem credenciais)

### Endpoint
```
POST http://<SERVER_HOST>/api/adsb_info/
```

### Autenticação
**Basic Auth** — `Authorization: Basic <base64(login:password)>`
- `login` e `password` definidos em `config.py`

### Payload (Array de objetos)

```json
[
  {
    "collectorKey": "12345678-1234-1234-1234-123456789012",
    "modeSCode": "A1B2C3",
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
  }
]
```

> ⚠️ **Talvez haja um BUG no código** (`models/__init__.py:143-145`):  
> Os campos `messageDataPositionEven`, `messageDataPositionOdd` e `messageDataVelocity` recebem **todos o mesmo frame** (`dataId[0].frame`).  
> O correto seria:
> - `messageDataPositionEven` → `dataPositionEven[0].frame`
> - `messageDataPositionOdd` → `dataPositionOdd[0].frame`
> - `messageDataVelocity` → `dataVelocity[0].frame`

---

## 3. Envia uma posição por vez ou agrupa várias?

**Agrupa várias (batch).**

### Comportamento (`network/dataUploader.py`):

| Aspecto | Detalhe |
|---------|---------|
| Buffer interno | `__adsbInfoBuffer` (lista em memória) |
| Limite do buffer | **2048 entradas** (`bufferSizeLimit`) |
| Política de cheio | FIFO — remove a mais antiga (`del __adsbInfoBuffer[0]`) |
| Envio | Serializa **todo o buffer** como array JSON |
| Limpeza | Só limpa o buffer **após resposta 2xx do servidor** (linha 96) |
| Retentativa | Em caso de falha, mantém no buffer e retenta no próximo ciclo |

---

## 4. Frequência de envio

| Tipo | Intervalo | Configuração | Código |
|------|-----------|--------------|--------|
| **Posições ADS-B (batch)** | **500 ms** (0,5 s) | `sendADSBInfoInterval=500` | `dataUploader.py:28,46` |
| **Hello / Presença do coletor** | **60.000 ms (60 s)** | `sendHelloInterval=60000` | `dataUploader.py:28,43` |

### Detalhes do loop (`dataUploader.py:40-50`):
```python
timeCount = 0
while self.__running:
    if timeCount % self.sendHelloInterval == 0:
        self.__sendHelloToServer()      # a cada 60.000 iterações = 60s
    if timeCount % self.sendADSBInfoInterval == 0:
        self.__sendADSBInfoToServer()   # a cada 500 iterações = 500ms
    timeCount += 1
    sleep(.001)                         # 1 ms por iteração
```

### Hello (PUT)
```
PUT http://<SERVER_HOST>/api/collector/<COLLECTOR_ID>/
Body: {"id": "<COLLECTOR_ID>"}
```

---

## Arquivos de Referência no Código

| Funcionalidade | Arquivo | Linhas |
|----------------|---------|--------|
| Configuração | `config.py` | 1-17 |
| Upload de dados | `network/dataUploader.py` | 1-115 |
| Serialização JSON | `models/__init__.py` | 153-181 |
| Criação do ADSBInfo | `models/__init__.py` | 122-151 |
| Loop principal do receptor | `receptor/__init__.py` | 50-73 |
| Inicialização | `startReceptor.py` | 1-12 |

---

## Comandos para Testar Localmente

```bash
# 1. Entrar no diretório do coletor
cd /home/.../RadarLivreCollector

# 2. Verificar configuração (sem credenciais reais)
cat config.py

# 3. Rodar testes unitários (se existirem)
python -m pytest tests/ -v 2>/dev/null || echo "Sem pytest; veja pasta tests/"

# 4. Simular envio de JSON para servidor de teste (ex: httpbin)
# Ver arquivo: teste_envio_json.py

# 5. Ver logs do receptor
tail -f log/receptor.log
```

---


