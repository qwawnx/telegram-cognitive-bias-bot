# telegram-cognitive-bias-bot
# Telegram Bot for Cognitive Bias Analysis

This project implements a Telegram bot that analyzes user decisions for cognitive biases using a large language model (Llama 3 via Groq API).

## Project Description

The system allows users to:

- Describe a decision-making situation
- Provide the chosen action
- Rate the outcome on a 0–10 scale
- Receive structured analysis of possible cognitive biases
- Track personal statistics and decision history

The bot is designed as part of a university coursework project in System Analysis.

## Architecture

The system consists of three main modules:

- `bot.py` — Telegram bot logic (aiogram, FSM)
- `ai_analyzer.py` — LLM interaction and prompt engineering
- `database.py` — SQLite storage layer

## Technologies Used

- Python 3
- aiogram 3
- Groq API
- Llama 3
- SQLite

## Note

API keys and tokens are not included in the repository for security reasons.
