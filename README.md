# ClaudeGram

Integração bidirecional entre Claude Code e Telegram.

## O que faz

- **Notificações**: Receba no Telegram quando Claude terminar de responder
- **Comunicação bidirecional**: Responda pelo Telegram sem estar no terminal
- **Multi-sessão**: Suporta várias sessões simultâneas do Claude Code

## Requisitos

- [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code)
- [uv](https://github.com/astral-sh/uv) (gerenciador de pacotes Python)
- Bot do Telegram (crie via [@BotFather](https://t.me/botfather))
- Seu Chat ID do Telegram (obtenha via [@userinfobot](https://t.me/userinfobot))

## Instalação

### 1. Clone o repositório

```bash
git clone https://github.com/SEU_USUARIO/ClaudeGram.git
cd ClaudeGram
```

### 2. Instale dependências

```bash
# Instale uv se ainda não tiver
curl -LsSf https://astral.sh/uv/install.sh | sh

# Instale dependências do projeto
uv sync
```

### 3. Configure credenciais

Crie o arquivo `~/.claudegram.env`:

```bash
TELEGRAM_BOT_TOKEN="seu_token_aqui"
TELEGRAM_CHAT_ID="seu_chat_id_aqui"
```

### 4. Configure o hook de notificação

Adicione ao `~/.claude/settings.json`:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/CAMINHO/PARA/ClaudeGram/notify-telegram.sh"
          }
        ]
      }
    ]
  }
}
```

### 5. Configure o MCP Server (opcional, para comunicação bidirecional)

Crie `.mcp.json` na raiz do projeto onde você usa Claude Code:

```json
{
  "mcpServers": {
    "claudegram": {
      "command": "uv",
      "args": ["run", "--directory", "/CAMINHO/PARA/ClaudeGram", "python", "claudegram_mcp.py"]
    }
  }
}
```

Torne o script executável:

```bash
chmod +x notify-telegram.sh
```

## Uso

### Modo Notificação (automático)

Toda vez que Claude terminar de responder, você receberá a resposta no Telegram.

### Modo Telegram (interativo)

Digite `tg` no terminal para ativar comunicação 100% via Telegram:

```
[Terminal]
Você: tg

[Telegram]
Claude: "Modo Telegram ativado! Como posso ajudar?"
Você: "Liste os arquivos do projeto"
Claude: "Encontrei 5 arquivos..."
Você: "sair"
Claude: "Voltando pro terminal!"

[Terminal - Claude continua aqui]
```

Para sair do modo Telegram, envie: `sair`, `exit` ou `terminal`

## Arquitetura

```
┌─────────────────┐     Stop Hook      ┌──────────────────┐
│   Claude Code   │ ──────────────────>│ notify-telegram  │
│                 │                    │      .sh         │
│                 │     MCP Protocol   └────────┬─────────┘
│                 │ <─────────────────>         │
│                 │                    ┌────────▼─────────┐
│                 │     MCP Protocol   │  claudegram_mcp  │
│                 │ <─────────────────>│      .py         │
└─────────────────┘                    └────────┬─────────┘
                                                │
                                       ┌────────▼─────────┐
                                       │   Telegram API   │
                                       └──────────────────┘
```

## Desabilitar notificações

Para desabilitar temporariamente as notificações:

```bash
# Desabilitar
touch ~/.claudegram-disabled

# Reabilitar
rm ~/.claudegram-disabled
```

**Dica:** Adicione aliases ao seu `~/.bashrc` ou `~/.zshrc`:

```bash
alias tg-off="touch ~/.claudegram-disabled && echo 'Notificações desabilitadas'"
alias tg-on="rm -f ~/.claudegram-disabled && echo 'Notificações habilitadas'"
```

## Limitações

- Mensagens > 4096 caracteres são truncadas (limite do Telegram)
- Cada troca via MCP adiciona ~200-300 tokens ao contexto
- O modo Telegram requer que Claude Code esteja rodando

## Alternativa simples (sem programação)

Se você só quer notificações (sem responder pelo Telegram), use [ntfy.sh](https://ntfy.sh):

1. Instale o app ntfy no celular
2. Assine um tópico (ex: `meu-claude-secreto`)
3. Adicione este hook em `~/.claude/settings.json`:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "curl -d 'Claude terminou!' ntfy.sh/meu-topico-secreto"
          }
        ]
      }
    ]
  }
}
```

## Licença

MIT
