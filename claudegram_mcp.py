#!/usr/bin/env python3
"""
ClaudeGram MCP Server
Integração bidirecional entre Claude Code e Telegram
"""

import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# Configurações
CONFIG_FILE = Path.home() / ".claudegram.env"
SESSIONS_FILE = Path.home() / ".claudegram-sessions.json"
LAST_UPDATE_FILE = Path.home() / ".claudegram-last-update"

server = Server("claudegram")


def load_config() -> dict:
    """Carrega configurações do arquivo .claudegram.env"""
    config = {}
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    # Remove aspas se existirem
                    value = value.strip().strip('"').strip("'")
                    config[key.strip()] = value
    return config


def load_sessions() -> dict:
    """Carrega mapeamento message_id -> session_id"""
    if SESSIONS_FILE.exists():
        with open(SESSIONS_FILE) as f:
            return json.load(f)
    return {}


def save_sessions(sessions: dict):
    """Salva mapeamento message_id -> session_id"""
    with open(SESSIONS_FILE, "w") as f:
        json.dump(sessions, f, indent=2)


def get_last_update_id() -> int:
    """Retorna o último update_id processado"""
    if LAST_UPDATE_FILE.exists():
        return int(LAST_UPDATE_FILE.read_text().strip())
    return 0


def save_last_update_id(update_id: int):
    """Salva o último update_id processado"""
    LAST_UPDATE_FILE.write_text(str(update_id))


async def telegram_request(method: str, params: dict = None) -> dict:
    """Faz requisição para a API do Telegram"""
    config = load_config()
    token = config.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN não configurado em ~/.claudegram.env")

    url = f"https://api.telegram.org/bot{token}/{method}"

    async with httpx.AsyncClient() as client:
        response = await client.post(url, data=params or {}, timeout=60)
        return response.json()


@server.list_tools()
async def list_tools() -> list[Tool]:
    """Lista as tools disponíveis"""
    return [
        Tool(
            name="send_telegram",
            description="Envia mensagem para o Telegram. Retorna message_id para rastrear replies.",
            inputSchema={
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "Mensagem a enviar"
                    }
                },
                "required": ["message"]
            }
        ),
        Tool(
            name="wait_telegram_reply",
            description="Aguarda resposta do usuário no Telegram. Use após send_telegram.",
            inputSchema={
                "type": "object",
                "properties": {
                    "message_id": {
                        "type": "integer",
                        "description": "ID da mensagem enviada (retornado por send_telegram)"
                    },
                    "timeout_seconds": {
                        "type": "integer",
                        "description": "Tempo máximo de espera em segundos (padrão: 300)",
                        "default": 300
                    }
                },
                "required": ["message_id"]
            }
        ),
        Tool(
            name="check_telegram_replies",
            description="Verifica replies pendentes no Telegram sem bloquear.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": []
            }
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Executa uma tool"""

    if name == "send_telegram":
        return await tool_send_telegram(arguments)
    elif name == "wait_telegram_reply":
        return await tool_wait_telegram_reply(arguments)
    elif name == "check_telegram_replies":
        return await tool_check_telegram_replies(arguments)
    else:
        return [TextContent(type="text", text=f"Tool desconhecida: {name}")]


async def tool_send_telegram(arguments: dict) -> list[TextContent]:
    """Envia mensagem para o Telegram"""
    message = arguments.get("message", "")
    if not message:
        return [TextContent(type="text", text="Erro: mensagem vazia")]

    config = load_config()
    chat_id = config.get("TELEGRAM_CHAT_ID")
    if not chat_id:
        return [TextContent(type="text", text="Erro: TELEGRAM_CHAT_ID não configurado")]

    # Envia mensagem
    result = await telegram_request("sendMessage", {
        "chat_id": chat_id,
        "text": message
    })

    if not result.get("ok"):
        return [TextContent(type="text", text=f"Erro ao enviar: {result}")]

    message_id = result["result"]["message_id"]

    # Salva mapeamento para rastrear replies
    session_id = os.environ.get("CLAUDE_SESSION_ID", "unknown")
    sessions = load_sessions()
    sessions[str(message_id)] = {
        "session_id": session_id,
        "sent_at": datetime.now().isoformat(),
        "message": message[:100]  # Primeiros 100 chars para referência
    }
    save_sessions(sessions)

    return [TextContent(
        type="text",
        text=json.dumps({
            "ok": True,
            "message_id": message_id,
            "info": "Use wait_telegram_reply com este message_id para aguardar resposta"
        })
    )]


async def tool_wait_telegram_reply(arguments: dict) -> list[TextContent]:
    """Aguarda resposta do Telegram"""
    message_id = arguments.get("message_id")
    timeout_seconds = arguments.get("timeout_seconds", 300)

    if not message_id:
        return [TextContent(type="text", text="Erro: message_id obrigatório")]

    config = load_config()
    chat_id = config.get("TELEGRAM_CHAT_ID")

    start_time = asyncio.get_event_loop().time()
    last_update_id = get_last_update_id()

    while True:
        elapsed = asyncio.get_event_loop().time() - start_time
        if elapsed > timeout_seconds:
            return [TextContent(type="text", text=json.dumps({
                "ok": False,
                "error": "timeout",
                "message": f"Nenhuma resposta recebida em {timeout_seconds}s"
            }))]

        # Busca updates
        result = await telegram_request("getUpdates", {
            "offset": last_update_id + 1,
            "timeout": 10,
            "allowed_updates": json.dumps(["message"])
        })

        if result.get("ok") and result.get("result"):
            for update in result["result"]:
                update_id = update.get("update_id", 0)
                last_update_id = max(last_update_id, update_id)
                save_last_update_id(last_update_id)

                msg = update.get("message", {})

                # Verifica se é do chat correto
                if str(msg.get("chat", {}).get("id")) != str(chat_id):
                    continue

                # Verifica se é reply à mensagem que estamos esperando
                reply_to = msg.get("reply_to_message", {})
                if reply_to.get("message_id") == message_id:
                    reply_text = msg.get("text", "")
                    return [TextContent(type="text", text=json.dumps({
                        "ok": True,
                        "reply": reply_text,
                        "from": msg.get("from", {}).get("first_name", "Usuário")
                    }))]

        # Espera antes de próximo polling
        await asyncio.sleep(2)


async def tool_check_telegram_replies(arguments: dict) -> list[TextContent]:
    """Verifica replies pendentes sem bloquear"""
    config = load_config()
    chat_id = config.get("TELEGRAM_CHAT_ID")
    sessions = load_sessions()

    last_update_id = get_last_update_id()

    # Busca updates recentes
    result = await telegram_request("getUpdates", {
        "offset": last_update_id + 1,
        "timeout": 1,
        "allowed_updates": json.dumps(["message"])
    })

    replies = []

    if result.get("ok") and result.get("result"):
        for update in result["result"]:
            update_id = update.get("update_id", 0)
            last_update_id = max(last_update_id, update_id)

            msg = update.get("message", {})

            # Verifica se é do chat correto
            if str(msg.get("chat", {}).get("id")) != str(chat_id):
                continue

            # Verifica se é reply a alguma mensagem nossa
            reply_to = msg.get("reply_to_message", {})
            reply_to_id = str(reply_to.get("message_id", ""))

            if reply_to_id in sessions:
                replies.append({
                    "original_message_id": int(reply_to_id),
                    "original_message": sessions[reply_to_id].get("message", ""),
                    "reply_text": msg.get("text", ""),
                    "from": msg.get("from", {}).get("first_name", "Usuário")
                })

        save_last_update_id(last_update_id)

    return [TextContent(type="text", text=json.dumps({
        "ok": True,
        "pending_replies": len(replies),
        "replies": replies
    }))]


async def main():
    """Inicia o servidor MCP"""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())
