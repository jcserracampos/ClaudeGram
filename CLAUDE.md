# ClaudeGram - Integração com Telegram

Este projeto tem integração bidirecional com Telegram.

## Modos de operação

### Modo normal (padrão)
- Conversa acontece no terminal
- Notificações automáticas vão pro Telegram quando Claude termina (via hook)

### Modo Telegram
Ativado quando o usuário digita `tg` no terminal.

1. **Ao receber `tg`:**
   - Entre em loop de comunicação via Telegram
   - Use `send_telegram` para enviar mensagens
   - Use `wait_telegram_reply` para aguardar respostas
   - Não espere input do terminal

2. **Formato das mensagens:**
   - Seja conciso (Telegram tem limite de 4096 chars)
   - Para respostas longas, resuma e pergunte se quer detalhes

3. **Para sair do modo Telegram:**
   - Usuário envia "sair", "exit" ou "terminal" no Telegram
   - Confirme a saída e volte ao terminal

## Exemplo de fluxo

```
[Terminal]
Usuário: tg

[Telegram]
Claude: "Modo Telegram ativado! Como posso ajudar?"
Usuário: "Lista os arquivos do projeto"
Claude: "Encontrei 5 arquivos: ..."
Usuário: "sair"
Claude: "Voltando pro terminal!"

[Terminal]
Claude: "De volta ao terminal. Como posso ajudar?"
```
