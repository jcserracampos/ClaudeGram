#!/bin/bash
# ClaudeGram - Notificação no Telegram quando Claude responde
# Envia o conteúdo da resposta para o Telegram

# Arquivo de log para debug
LOG_FILE="/tmp/claudegram-debug.log"
DEBUG=false

log_debug() {
    if [ "$DEBUG" = true ]; then
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE"
    fi
}

log_debug "=== Início da execução ==="

# Verifica se notificações estão desabilitadas
if [ -f ~/.claudegram-disabled ]; then
    log_debug "Notificações desabilitadas (~/.claudegram-disabled existe)"
    exit 0
fi

# Carrega configurações
if [ -f ~/.claudegram.env ]; then
    source ~/.claudegram.env
    log_debug "Arquivo .claudegram.env carregado"
else
    log_debug "ERRO: Arquivo ~/.claudegram.env não encontrado"
    exit 1
fi

# Verifica variáveis
if [ -z "$TELEGRAM_BOT_TOKEN" ] || [ -z "$TELEGRAM_CHAT_ID" ]; then
    log_debug "ERRO: TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID não definidos"
    exit 1
fi
log_debug "Variáveis de ambiente OK"

# Lê input do hook (JSON com transcript_path)
INPUT=$(cat)
log_debug "INPUT recebido: $INPUT"

# Obtém nome do projeto
PROJECT_NAME=$(basename "${CLAUDE_PROJECT_DIR:-$(pwd)}")
log_debug "PROJECT_NAME: $PROJECT_NAME"
log_debug "CLAUDE_PROJECT_DIR: ${CLAUDE_PROJECT_DIR:-não definido}"

# Extrai a última resposta do transcript usando Python
RESPONSE=$(HOOK_INPUT="$INPUT" python3 << 'PYTHON_SCRIPT'
import sys
import json
import os

LOG_FILE = "/tmp/claudegram-debug.log"

def log(msg):
    with open(LOG_FILE, 'a') as f:
        f.write(f"[PYTHON] {msg}\n")

try:
    # Lê o input do hook via variável de ambiente
    stdin_content = os.environ.get("HOOK_INPUT", "")
    log(f"HOOK_INPUT: {stdin_content[:500]}")

    hook_input = json.loads(stdin_content)
    transcript_path = hook_input.get("transcript_path", "")
    log(f"transcript_path extraído: {transcript_path}")

    # Expande ~ para home
    transcript_path = os.path.expanduser(transcript_path)
    log(f"transcript_path expandido: {transcript_path}")

    if not transcript_path:
        log("ERRO: transcript_path está vazio")
        print("")
        sys.exit(0)

    if not os.path.exists(transcript_path):
        log(f"ERRO: arquivo não existe: {transcript_path}")
        print("")
        sys.exit(0)

    log(f"Arquivo existe, tamanho: {os.path.getsize(transcript_path)} bytes")

    # Lê o transcript (JSONL)
    last_assistant_message = ""
    line_count = 0
    assistant_count = 0

    with open(transcript_path, 'r') as f:
        for line in f:
            line_count += 1
            try:
                entry = json.loads(line.strip())
                entry_type = entry.get("type", "desconhecido")

                if entry_type == "assistant":
                    assistant_count += 1
                    # Extrai texto do conteúdo
                    message = entry.get("message", {})
                    content = message.get("content", [])
                    text_parts = []
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            text_parts.append(item.get("text", ""))
                        elif isinstance(item, str):
                            text_parts.append(item)
                    if text_parts:
                        last_assistant_message = "\n".join(text_parts)
            except Exception as parse_err:
                log(f"Erro ao parsear linha {line_count}: {parse_err}")
                continue

    log(f"Total linhas: {line_count}, mensagens assistant: {assistant_count}")
    log(f"Tamanho da resposta extraída: {len(last_assistant_message)} chars")

    if not last_assistant_message:
        log("AVISO: Nenhuma mensagem de assistant encontrada")

    # Trunca em 3800 chars (deixa espaço para header)
    if len(last_assistant_message) > 3800:
        last_assistant_message = last_assistant_message[:3800] + "..."
        log("Resposta truncada para 3800 chars")

    print(last_assistant_message)
except Exception as e:
    log(f"EXCEÇÃO: {type(e).__name__}: {e}")
    print("")
PYTHON_SCRIPT
)

# Monta mensagem
log_debug "Tamanho RESPONSE: ${#RESPONSE} chars"
log_debug "RESPONSE (primeiros 200 chars): ${RESPONSE:0:200}"

if [ -n "$RESPONSE" ]; then
    MESSAGE="*${PROJECT_NAME}*

${RESPONSE}"
    log_debug "Usando mensagem com conteúdo"
else
    MESSAGE="Claude terminou de responder no projeto: ${PROJECT_NAME}"
    log_debug "Usando mensagem fallback (RESPONSE vazio)"
fi

log_debug "Tamanho MESSAGE final: ${#MESSAGE} chars"

# Envia para Telegram
log_debug "Enviando para Telegram..."
CURL_RESULT=$(curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    -d chat_id="${TELEGRAM_CHAT_ID}" \
    -d text="$MESSAGE" \
    -d parse_mode="Markdown" 2>&1)
CURL_EXIT=$?

log_debug "curl exit code: $CURL_EXIT"
log_debug "curl result: $CURL_RESULT"

# Se falhou com Markdown, tenta sem parse_mode
if echo "$CURL_RESULT" | grep -q '"ok":false'; then
    log_debug "Primeira tentativa falhou, tentando sem Markdown..."
    CURL_RESULT=$(curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
        -d chat_id="${TELEGRAM_CHAT_ID}" \
        --data-urlencode "text=$MESSAGE" 2>&1)
    log_debug "Segunda tentativa result: $CURL_RESULT"
fi

# Salva mapeamento message_id -> session_id para o MCP server
if echo "$CURL_RESULT" | grep -q '"ok":true'; then
    SESSION_ID=$(echo "$INPUT" | python3 -c "import sys,json; print(json.loads(sys.stdin.read()).get('session_id',''))" 2>/dev/null)
    MESSAGE_ID=$(echo "$CURL_RESULT" | python3 -c "import sys,json; print(json.loads(sys.stdin.read()).get('result',{}).get('message_id',''))" 2>/dev/null)

    if [ -n "$SESSION_ID" ] && [ -n "$MESSAGE_ID" ]; then
        SESSIONS_FILE="$HOME/.claudegram-sessions.json"

        # Cria ou atualiza o arquivo de sessões
        if [ -f "$SESSIONS_FILE" ]; then
            SESSIONS=$(cat "$SESSIONS_FILE")
        else
            SESSIONS="{}"
        fi

        # Adiciona nova entrada usando Python
        echo "$SESSIONS" | HOOK_INPUT="$INPUT" python3 << PYTHON_SAVE
import sys
import json
import os
from datetime import datetime

sessions = json.loads(sys.stdin.read())
message_id = "${MESSAGE_ID}"
session_id = "${SESSION_ID}"
project = "${PROJECT_NAME}"
message_preview = """${MESSAGE:0:100}"""

sessions[message_id] = {
    "session_id": session_id,
    "project": project,
    "sent_at": datetime.now().isoformat(),
    "message": message_preview
}

# Mantém apenas as últimas 100 sessões
if len(sessions) > 100:
    sorted_keys = sorted(sessions.keys(), key=lambda k: sessions[k].get("sent_at", ""), reverse=True)
    sessions = {k: sessions[k] for k in sorted_keys[:100]}

with open(os.path.expanduser("~/.claudegram-sessions.json"), "w") as f:
    json.dump(sessions, f, indent=2)
PYTHON_SAVE

        log_debug "Sessão salva: message_id=$MESSAGE_ID, session_id=$SESSION_ID"
    fi
fi

log_debug "=== Fim da execução ==="
