import asyncio
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from database import init_db, save_decision, get_user_stats, get_user_history
from ai_analyzer import analyze_decision

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = "YOUR_BOT_TOKEN"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class DecisionForm(StatesGroup):
    situation = State()
    choice = State()
    score = State()


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Новый анализ"), KeyboardButton(text="Статистика")],
            [KeyboardButton(text="История"), KeyboardButton(text="Помощь")],
        ],
        resize_keyboard=True
    )


def cancel_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Отмена")]],
        resize_keyboard=True
    )


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    text = (
        f"Привет, {message.from_user.first_name}!\n\n"
        "Я помогу тебе анализировать свои решения на предмет когнитивных искажений — "
        "систематических ошибок мышления, которые влияют на качество выборов.\n\n"
        "Как это работает:\n"
        "1️⃣ Ты описываешь ситуацию и своё решение\n"
        "2️⃣ Оцениваешь результат по шкале 0–10\n"
        "3️⃣ ИИ анализирует возможные искажения и даёт рекомендации\n"
        "4️⃣ Все данные сохраняются для твоей личной статистики\n\n"
        "Нажми *«Новый анализ»* чтобы начать!"
    )
    await message.answer(text, parse_mode="Markdown", reply_markup=main_keyboard())


@dp.message(Command("help"))
@dp.message(F.text == "Помощь")
async def cmd_help(message: Message):
    text = (
        "📖 *Доступные команды:*\n\n"
        "Новый анализ — ввести и проанализировать решение\n"
        "Статистика — посмотреть свою личную аналитику\n"
        "История — последние 5 проанализированных решений\n"
        "Помощь — эта справка\n\n"
        "💡 *Совет:* чем подробнее ты опишешь ситуацию, тем точнее будет анализ."
    )
    await message.answer(text, parse_mode="Markdown")


@dp.message(F.text == "Новый анализ")
@dp.message(Command("analyze"))
async def start_analysis(message: Message, state: FSMContext):
    await state.set_state(DecisionForm.situation)
    await message.answer(
        "🔍 *Шаг 1 из 3 — Ситуация*\n\n"
        "Опиши ситуацию, в которой ты принимал решение. "
        "Что происходило? Какой был контекст?\n\n"
        "_Пример: «Мне нужно было сдать проект, но я чувствовал усталость»_",
        parse_mode="Markdown",
        reply_markup=cancel_keyboard()
    )


@dp.message(DecisionForm.situation)
async def process_situation(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await cancel_handler(message, state)
        return
    await state.update_data(situation=message.text)
    await state.set_state(DecisionForm.choice)
    await message.answer(
        "✅ Отлично!\n\n"
        "🔍 *Шаг 2 из 3 — Решение*\n\n"
        "Что именно ты решил сделать? Какой выбор был сделан?\n\n"
        "_Пример: «Решил отдохнуть вместо работы над проектом»_",
        parse_mode="Markdown",
        reply_markup=cancel_keyboard()
    )


@dp.message(DecisionForm.choice)
async def process_choice(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await cancel_handler(message, state)
        return
    await state.update_data(choice=message.text)
    await state.set_state(DecisionForm.score)
    await message.answer(
        "✅ Записал!\n\n"
        "🔍 *Шаг 3 из 3 — Оценка результата*\n\n"
        "Как ты оцениваешь результат этого решения по шкале от *0 до 10*?\n"
        "0 — очень плохо, 10 — отлично\n\n"
        "_Введи только число_",
        parse_mode="Markdown",
        reply_markup=cancel_keyboard()
    )


@dp.message(DecisionForm.score)
async def process_score(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await cancel_handler(message, state)
        return

    try:
        score = int(message.text.strip())
        if not 0 <= score <= 10:
            raise ValueError
    except ValueError:
        await message.answer(
            "⚠️ Пожалуйста, введи *целое число от 0 до 10*",
            parse_mode="Markdown"
        )
        return

    data = await state.get_data()
    await state.clear()

    loading_msg = await message.answer(
        "⏳ Анализирую твоё решение... Это займёт несколько секунд.",
        reply_markup=ReplyKeyboardRemove()
    )

    situation = data["situation"]
    choice = data["choice"]
    result = analyze_decision(situation, choice, score)

    user_id = message.from_user.id
    username = message.from_user.username or message.from_user.first_name
    await save_decision(user_id, username, situation, choice, score, result)

    await loading_msg.delete()
    response = format_analysis_response(situation, choice, score, result)
    await message.answer(response, parse_mode="Markdown", reply_markup=main_keyboard())


def format_analysis_response(situation: str, choice: str, score: int, result: dict) -> str:
    distortions = result.get("distortions", [])
    recommendations = result.get("recommendations", [])
    summary = result.get("summary", "")

    lines = ["🧠 *Анализ твоего решения*\n"]
    lines.append(f"📌 *Ситуация:* {situation[:100]}{'...' if len(situation) > 100 else ''}")
    lines.append(f"🎯 *Выбор:* {choice[:100]}{'...' if len(choice) > 100 else ''}")
    lines.append(f"⭐ *Оценка результата:* {score}/10\n")

    if summary:
        lines.append(f"💬 *Общий вывод:*\n{summary}\n")

    if distortions:
        lines.append("⚠️ *Обнаруженные когнитивные искажения:*")
        for i, d in enumerate(distortions, 1):
            name = d.get("name", "Неизвестное искажение")
            explanation = d.get("explanation", "")
            lines.append(f"\n{i}. *{name}*")
            if explanation:
                lines.append(f"   _{explanation}_")
    else:
        lines.append("✅ *Явных когнитивных искажений не обнаружено*")

    if recommendations:
        lines.append("\n💡 *Рекомендации:*")
        for rec in recommendations:
            lines.append(f"• {rec}")

    return "\n".join(lines)


@dp.message(F.text == "Статистика")
@dp.message(Command("stats"))
async def cmd_stats(message: Message):
    user_id = message.from_user.id
    stats = await get_user_stats(user_id)

    if not stats or stats["total"] == 0:
        await message.answer(
            "📊 У тебя пока нет проанализированных решений.\n"
            "Нажми *«Новый анализ»* чтобы начать!",
            parse_mode="Markdown"
        )
        return

    total = stats["total"]
    avg_score = stats["avg_score"]
    top_bias = stats["top_bias"]
    top_bias_cnt = stats["top_bias_count"]
    trend = stats["trend"]

    trend_str = ""
    if trend:
        bars = ""
        for s in trend:
            filled = int(s)
            bars += "█" * filled + "░" * (10 - filled) + f" {s:.1f}\n"
        trend_str = f"\n📈 *Тренд последних {len(trend)} решений:*\n`{bars}`"

    text = (
        f"📊 *Твоя статистика*\n\n"
        f"🔢 Всего решений: *{total}*\n"
        f"⭐ Средняя оценка: *{avg_score:.1f}/10*\n"
    )
    if top_bias:
        text += f"🔥 Самое частое искажение: *{top_bias}* ({top_bias_cnt} раз)\n"
    text += trend_str

    await message.answer(text, parse_mode="Markdown")


@dp.message(F.text == "История")
@dp.message(Command("history"))
async def cmd_history(message: Message):
    user_id = message.from_user.id
    history = await get_user_history(user_id, limit=5)

    if not history:
        await message.answer(
            "📜 История пуста. Начни с *«Новый анализ»*!",
            parse_mode="Markdown"
        )
        return

    text = "📜 *Последние решения:*\n\n"
    for i, entry in enumerate(history, 1):
        date = entry["date"][:10]
        sit = entry["situation"][:60] + ("..." if len(entry["situation"]) > 60 else "")
        score = entry["score"]
        biases = entry["biases"] or "не выявлено"
        text += f"*{i}. {date}* — ⭐{score}/10\n"
        text += f"_{sit}_\n"
        text += f"Искажения: {biases}\n\n"

    await message.answer(text, parse_mode="Markdown")


@dp.message(Command("cancel"))
@dp.message(F.text == "Отмена")
async def cancel_handler(message: Message, state: FSMContext):
    current = await state.get_state()
    if current:
        await state.clear()
        await message.answer(
            "❌ Ввод отменён. Возвращаюсь в главное меню.",
            reply_markup=main_keyboard()
        )
    else:
        await message.answer("Ты в главном меню.", reply_markup=main_keyboard())


async def main():
    await init_db()
    logger.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
