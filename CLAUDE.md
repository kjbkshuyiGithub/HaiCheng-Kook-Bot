# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Python-based KOOK (Kaiheila) bot built using the khl.py SDK. The bot provides functionality for daily check-ins, status checking, and extensible future features.

## Development Setup

### Virtual Environment
The project uses a Python virtual environment located at `.venv/`. Activate it before running any commands:

**Windows:**
```bash
.venv\Scripts\activate
```

**Linux/Mac:**
```bash
source .venv/bin/activate
```

### Installation
Install required dependencies:
```bash
pip install khl.py toml
```

### Running the Bot
```bash
python bot.py
```

## Project Architecture

### Configuration
Configuration is managed through `config.toml` file containing:
- Bot token (from KOOK developer console)
- Target channel IDs for command processing
- Connection mode settings (websocket or webhook)

### Logging System
The bot uses Python's built-in `logging` module with:
- Console output for development
- File logging for production debugging
- Configurable log levels

### Command System
Commands are registered using khl.py's `@bot.command` decorator pattern:

```python
@bot.command(name='command_name')
async def command_handler(msg: Message):
    # Command logic
    pass
```

### KMarkdown Messages
Bot responses use KMarkdown format (KOOK's extended Markdown). Use the official [Message Builder](https://www.kookapp.cn/tools/message-builder.html#/kmarkdown) to design card messages.

## Key Components

### `bot.py` - Main entry point
- Initializes the Bot instance with configuration
- Registers all command handlers
- Starts the bot event loop

### `config/` - Configuration directory
- `config.toml` - Bot configuration (add to .gitignore)
- `config.example.toml` - Configuration template

### `handlers/` - Command handlers
- Individual files for each command
- `/签到` - Daily check-in handler
- `/test` - Bot status check handler

### `utils/` - Utility modules
- `logger.py` - Logging configuration
- `config_loader.py` - Configuration loading helpers

## KOOK Developer Resources

- Developer Console: https://developer.kookapp.cn/app/index
- KMarkdown Documentation: https://developer.kookapp.cn/doc/kmarkdown
- khl.py Documentation: https://khl-py.eu.org/
- Message Builder: https://www.kookapp.cn/tools/message-builder.html#/kmarkdown

## Connection Modes

The bot supports two connection modes:

### Websocket (Default)
- No public IP required
- Only needs bot token

### Webhook
- Requires public IP/accessible URL
- Needs token, verify_token, and encrypt_key
- Generally more stable for production

Switch modes via `config.toml` `using_ws` setting.

## Command Requirements

All commands must:
1. Be registered with `@bot.command` decorator
2. Accept `msg: Message` parameter
3. Use async/await for all I/O operations
4. Respond with KMarkdown formatted messages when appropriate
5. Include proper error handling and logging
