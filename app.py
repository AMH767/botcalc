#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import telebot
import re
import json
import os
from telethon import TelegramClient
from telebot import types

# ========== НАСТРОЙКИ ==========
BOT_TOKEN = "8324524343:AAGi-aNZgd6aFhu6Keqpk4tqAVFKIgGsRas"
API_ID = 24899230
API_HASH = "8bdba50b59f72a3d38f932955e130814"
TARGET_BOT = "MBEX5bot"

# Файл для хранения персональных фиксированных курсов пользователей
USER_RATES_FILE = "user_fixed_rates.json"

# Файл сессии Telethon
SESSION_FILE = "user_session.session"

# Загружаем сохраненные курсы пользователей
user_fixed_rates = {}
if os.path.exists(USER_RATES_FILE):
    try:
        with open(USER_RATES_FILE, 'r') as f:
            user_fixed_rates = json.load(f)
    except:
        user_fixed_rates = {}

# Инициализируем бота
bot = telebot.TeleBot(BOT_TOKEN)

# Словарь для отслеживания, ожидает ли пользователь ввод курса
user_waiting_for_rate = {}

# Словарь для временного хранения данных расчета между шагами
temp_calculation_data = {}

# ========== АВТОРИЗАЦИЯ TELETHON ==========
async def authorize_telethon():
    """Авторизация Telethon клиента"""
    print("🔐 Проверка авторизации Telethon...")
    
    client = TelegramClient(SESSION_FILE, API_ID, API_HASH)
    
    try:
        await client.connect()
        
        if not await client.is_user_authorized():
            print("\n" + "="*50)
            print("❌ Telethon не авторизован!")
            print("\nДля авторизации выполните следующие шаги:")
            print("1. Запустите этот скрипт вручную один раз")
            print("2. Введите номер телефона в формате +79991234567")
            print("3. Введите код из Telegram")
            print("="*50 + "\n")
            
            await client.start()
            print("✅ Авторизация Telethon прошла успешно!")
        else:
            print("✅ Telethon уже авторизован")
        
        await client.disconnect()
        
    except Exception as e:
        print(f"❌ Ошибка при авторизации Telethon: {e}")
        print("\nЕсли проблемы с авторизацией, удалите файл 'user_session.session' и попробуйте снова")
        return False
    
    return True

# ========== ФУНКЦИЯ ДЛЯ ПОЛУЧЕНИЯ КУРСА ==========
def get_exchange_rates():
    """Получаем оба курса (покупки и продажи) от целевого бота"""

    async def async_get_rates():
        """Асинхронная часть получения курсов"""
        client = None
        try:
            client = TelegramClient(SESSION_FILE, API_ID, API_HASH)
            await client.connect()

            if not await client.is_user_authorized():
                return None, None, "❌ Ошибка: Telethon не авторизован"

            target = await client.get_entity(TARGET_BOT)
            await client.send_message(target, '/course')
            await asyncio.sleep(3)

            messages = await client.get_messages(target, limit=2)

            for message in messages:
                if not message.out:
                    text = message.message

                    buy_rate = None
                    sell_rate = None

                    # Ищем оба курса в тексте
                    for line in text.split('\n'):
                        line = line.strip()

                        # Ищем курс покупки
                        if line.startswith('Купить') and 'USDT' in line:
                            match = re.search(r'(\d+[.,]\d+)', line)
                            if match:
                                buy_rate = float(match.group(1).replace(',', '.'))

                        # Ищем курс продажи
                        elif line.startswith('Продать') and 'USDT' in line:
                            match = re.search(r'(\d+[.,]\d+)', line)
                            if match:
                                sell_rate = float(match.group(1).replace(',', '.'))

                    if buy_rate is not None and sell_rate is not None:
                        return buy_rate, sell_rate, None
                    elif buy_rate is not None:
                        return buy_rate, None, "Нашел только курс покупки"
                    elif sell_rate is not None:
                        return None, sell_rate, "Нашел только курс продажи"
                    else:
                        return None, None, "Не нашел курсы в ответе бота"

            return None, None, "Не получил ответа от бота с курсом"

        except Exception as e:
            return None, None, f"Ошибка: {str(e)}"
        finally:
            if client and client.is_connected():
                await client.disconnect()

    # Создаем новый event loop для каждого вызова
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        buy_rate, sell_rate, error = loop.run_until_complete(async_get_rates())
        return buy_rate, sell_rate, error
    finally:
        loop.close()

def save_user_rates():
    """Сохраняет курсы пользователей в файл"""
    try:
        with open(USER_RATES_FILE, 'w') as f:
            json.dump(user_fixed_rates, f)
    except Exception as e:
        print(f"Ошибка сохранения курсов: {e}")

# ========== ОБРАБОТЧИКИ КОМАНД ==========
@bot.message_handler(commands=['start'])
def send_welcome(message):
    welcome_text = (
        "🌱*Как пользоваться:*\n"
        "1. Отправить данные так *сумма физ*:\n"
        "   *22000 физ* - для физического лица (вычет 15%)\n"
        "   *22000 ИП* - для ИП (вычет 40%)\n\n"
        "2. Бот считает:\n"
        "   • Сумму после вычета\n"
        "   • Заработок\n"
        "   • 15% и 5% Мага\n"
        "   • Доп(тезер).расчет: (сумма/ваш_фикс_курс) × акт.курс покупки USDT\n\n"
        "*Команды:*\n"
        "• /курс - показать текущие курсы\n"
        "• /мойкурс - показать/установить фикс.курс\n"
        "• /calculate - формат ввода данных\n\n"
        "*Курсы USDT обновляются из @MBEX5bot*"
    )
    bot.send_message(message.chat.id, welcome_text, parse_mode="Markdown")
    # Сбрасываем состояние ожидания
    user_id = str(message.chat.id)
    if user_id in user_waiting_for_rate:
        del user_waiting_for_rate[user_id]

@bot.message_handler(commands=['help'])
def send_help(message):
    help_text = (
        "📋 *Форматы ввода:*\n\n"
        "1. *Сумма и тип:*\n"
        "   `22000 физ` - для физического лица\n"
        "   `22000 ИП` - для индивидуального предпринимателя\n\n"
        "2. *Пример:*\n"
        "   • `15000 физ`\n"
        "   • `30000 ИП`\n"
        "   • `5000 физ`\n\n"
        "3. *Что считает бот:*\n"
        "   • 15% вычет (физ) или 40% вычет (ИП)\n"
        "   • 5% вычет Мага\n"
        "   • Итоговые суммы\n"
        "   • Дополнительный расчет:\n"
        "     (сумма ÷ ваш_фикс_курс) × актуальный курс покупки USDT\n\n"
        "4. *Управление фиксированным курсом:*\n"
        "   • /мойкурс - показать/установить ваш курс\n"
        "   • /мойкурс 95 - установить фикс.курс 95\n\n"
        "По умолчанию фикс.курс = 98"
    )
    bot.send_message(message.chat.id, help_text, parse_mode="Markdown")

@bot.message_handler(commands=['calculate'])
def start_calculation(message):
    bot.send_message(message.chat.id,
                     "Формат отправки данных: *сумма физ* или *сумма ИП*\n\n"
                     "Например: `22000 физ`",
                     parse_mode="Markdown")

@bot.message_handler(commands=['курс'])
def show_rate(message):
    """Команда для проверки текущих курсов"""
    bot.send_chat_action(message.chat.id, 'typing')
    buy_rate, sell_rate, error = get_exchange_rates()

    if buy_rate is not None or sell_rate is not None:
        response = "🌱 *Текущие курсы USDT:*\n"
        if buy_rate is not None:
            response += f"• *Купить:* {buy_rate} руб.\n"
        if sell_rate is not None:
            response += f"• *Продать:* {sell_rate} руб.\n"

        user_id = str(message.chat.id)
        user_rate = user_fixed_rates.get(user_id, 98.0)
        response += f"\n*фикс.курс для тезеров:* {user_rate} руб.\n"
        response += f"(обновляется из @MBEX5bot)"

        bot.send_message(message.chat.id, response, parse_mode="Markdown")
    else:
        bot.send_message(message.chat.id,
                        f"❌ Не удалось получить курсы: {error}",
                        parse_mode="Markdown")

@bot.message_handler(commands=['мойкурс'])
def manage_user_rate(message):
    """Управление фиксированным курсом пользователя"""
    user_id = str(message.chat.id)

    parts = message.text.split()

    if len(parts) == 2:
        try:
            new_rate = float(parts[1].replace(',', '.'))
            if new_rate <= 0:
                raise ValueError("Курс должен быть положительным")

            user_fixed_rates[user_id] = new_rate
            save_user_rates()

            bot.send_message(message.chat.id,
                           f"✅ фиксированный курс установлен: *{new_rate}* руб.\n"
                           f"Теперь доп.расчет будет: (сумма ÷ {new_rate}) × акт.курс покупки",
                           parse_mode="Markdown")
        except ValueError as e:
            bot.send_message(message.chat.id,
                           f"❌ Неверный формат курса. Используй: `/мойкурс 95` или `/мойкурс 100.5`",
                           parse_mode="Markdown")
    else:
        current_rate = user_fixed_rates.get(user_id, 98.0)
        bot.send_message(message.chat.id,
                       f"📊 *Ваш текущий фиксированный курс:* {current_rate} руб.\n\n"
                       f"Используется в формуле: (сумма ÷ {current_rate}) × акт.курс покупки\n\n"
                       f"*Изменить курс:*\n"
                       f"• `/мойкурс 95` - установить 95\n"
                       f"• `/мойкурс 100` - установить 100\n"
                       f"• `/мойкурс 98` - вернуть по умолчанию",
                       parse_mode="Markdown")

# ========== ГЛАВНЫЙ ОБРАБОТЧИК ВСЕХ СООБЩЕНИЙ ==========
@bot.message_handler(func=lambda message: True)
def handle_all_messages(message):
    text = message.text.strip()
    chat_id = message.chat.id
    user_id = str(chat_id)

    # 1. Проверяем, ожидает ли пользователь ввод курса
    if user_id in user_waiting_for_rate:
        # Пользователь вводит курс (например: 100)
        try:
            custom_rate = float(text.replace(',', '.'))
            if custom_rate <= 0:
                bot.send_message(chat_id, "❌ Курс должен быть положительным")
                return

            # Сохраняем курс пользователя
            user_fixed_rates[user_id] = custom_rate
            save_user_rates()

            # Получаем сохраненные данные расчета
            if user_id in temp_calculation_data:
                data = temp_calculation_data[user_id]

                # Выполняем расчет
                perform_final_calculation(
                    data['amount'],
                    data['percentage'],
                    data['type_name'],
                    data['deduction_percent'],
                    custom_rate,
                    chat_id
                )

                # Очищаем данные
                del temp_calculation_data[user_id]
                del user_waiting_for_rate[user_id]

                # Удаляем клавиатуру
                bot.send_message(chat_id, "✅ Расчет завершен", reply_markup=types.ReplyKeyboardRemove())
            else:
                bot.send_message(chat_id, "❌ Данные расчета потеряны. Введите сумму заново.")
                del user_waiting_for_rate[user_id]

        except ValueError:
            bot.send_message(chat_id,
                            "❌ Неверный формат курса. Введите число (например: 95 или 100.5)")
        return

    # 2. Обработка команды "рассчет"
    if text.lower() in ["рассчет", "рассчет"]:
        start_calculation(message)
        return

    # 3. Если пользователь выбрал "Ввести свой курс" из клавиатуры
    if text == "Ввести свой курс":
        # Проверяем, есть ли сохраненные данные расчета
        if user_id in temp_calculation_data:
            # Устанавливаем флаг, что ожидаем ввод курса
            user_waiting_for_rate[user_id] = True

            bot.send_message(chat_id,
                           "отправить фикс курс (например: 95 или 100.5):",
                           reply_markup=types.ReplyKeyboardRemove())
        else:
            bot.send_message(chat_id,
                            "❌ Надо ввести сумму для расчета (например: 30000 физ)")
        return

    # 4. Если пользователь выбрал "По текущему (XX)" из клавиатуры
    if text.startswith("По текущему ("):
        # Проверяем, есть ли сохраненные данные расчета
        if user_id in temp_calculation_data:
            # Извлекаем курс из текста
            match = re.search(r'\((\d+\.?\d*)\)', text)
            if match:
                fixed_rate = float(match.group(1))

                # Получаем сохраненные данные расчета
                data = temp_calculation_data[user_id]

                # Выполняем расчет
                perform_final_calculation(
                    data['amount'],
                    data['percentage'],
                    data['type_name'],
                    data['deduction_percent'],
                    fixed_rate,
                    chat_id
                )

                # Очищаем данные
                del temp_calculation_data[user_id]

                # Удаляем клавиатуру
                bot.send_message(chat_id, "✅ Расчет завершен", reply_markup=types.ReplyKeyboardRemove())
        else:
            bot.send_message(chat_id,
                            "❌ Надо ввести сумму для расчета (например: 30000 физ)")
        return

    # 5. Пытаемся обработать как ввод суммы для расчета (например: 30000 физ)
    try:
        parts = text.lower().split()

        if len(parts) < 2:
            raise ValueError("отправь данные в таком формате `сумма ип или физ`")

        # Извлекаем сумму
        amount_str = parts[0].replace(',', '.').replace(' ', '')
        amount = float(amount_str)

        # Определяем тип
        user_type = ' '.join(parts[1:])

        if 'физ' in user_type:
            percentage = 0.15
            type_name = "Физическое лицо"
            deduction_percent = 15
        elif 'ип' in user_type:
            percentage = 0.40
            type_name = "Индивидуальный предприниматель (ИП)"
            deduction_percent = 40
        else:
            raise ValueError("Укажите тип: 'физ' или 'ИП' после суммы")

        # Сохраняем данные расчета во временный словарь
        temp_calculation_data[user_id] = {
            'amount': amount,
            'percentage': percentage,
            'type_name': type_name,
            'deduction_percent': deduction_percent
        }

        # Получаем текущий фиксированный курс пользователя
        fixed_rate = user_fixed_rates.get(user_id, 98.0)

        # Показываем клавиатуру для выбора курса
        markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
        btn_current = types.KeyboardButton(f"По текущему ({fixed_rate})")
        btn_custom = types.KeyboardButton("Ввести свой курс")
        markup.add(btn_current, btn_custom)

        bot.send_message(chat_id,
                        f"📊 *Начальная сумма:* {amount:,.0f} ₽\n"
                        f"🌱 *Тип:* {type_name}\n\n"
                        f"*По какому фиксированному курсу считать тезеры?*",
                        parse_mode="Markdown",
                        reply_markup=markup)

    except ValueError as e:
        error_text = (
            "🌱*Ошибка в формате*\n\n"
            "🌱*Примеры:*\n"
            "• `22000 физ`\n"
            "• `15000 ИП`\n"
            "• `5000 физ`\n\n"
        )
        bot.send_message(chat_id, error_text, parse_mode="Markdown")
    except Exception as e:
        bot.send_message(chat_id,
                        f"Произошла ошибка: {str(e)}",
                        parse_mode="Markdown")

def perform_final_calculation(amount, percentage, type_name, deduction_percent, fixed_rate, chat_id):
    """Выполняет финальный расчет и показывает результат"""
    try:
        # Получаем актуальный курс ПОКУПКИ USDT
        bot.send_chat_action(chat_id, 'typing')
        buy_rate, sell_rate, rate_error = get_exchange_rates()

        # Основные расчёты
        deduction = amount * percentage
        amount_after_deduction = amount - deduction
        earnings = deduction
        fifteen_percent = amount * 0.15
        five_percent = amount * 0.05

        # Дополнительный расчет
        usd_calculation = ""
        if buy_rate is not None:
            usd_amount = amount / fixed_rate
            usd_rounded = int(usd_amount)
            converted_back = usd_rounded * buy_rate

            usd_calculation = (
                f"\n🌱 *Расчет с актуал курсом :*\n"
                f"   {amount:,.0f} ₽ ÷ {fixed_rate} = {usd_amount:.3f}\n"
                f"   → Округляем: {usd_rounded}\n"
                f"   {usd_rounded} × {buy_rate} = {converted_back:,.1f} ₽\n"
                f"   *Фикс.курс:* {fixed_rate} | *Акт.курс покупки:* {buy_rate} руб./USDT\n"
            )
        else:
            usd_calculation = f"\n⚠️ *Курс покупки не получен:* {rate_error}\n"

        # Форматируем результат
        result_text = (
            f"📊 *Рассчет:*\n\n"
            f"🌱*Начальная сумма:* {amount:,.0f} ₽\n"
            f"🌱*Тип:* {type_name}\n"
            f"🌱*Вычет ({deduction_percent}%):* {deduction:,.0f} ₽\n"
            f"🌱*Сумма после вычета:* {amount_after_deduction:,.0f} ₽\n"
            f"🌱*Заработок:* {earnings:,.0f} ₽\n\n"
            f"🌱*По 5% и 15%(Мага):*\n"
            f"   15% от {amount:,.0f} ₽ = {fifteen_percent:,.0f} ₽\n"
            f"   5%(Мага) от {amount:,.0f} ₽ = {five_percent:,.0f} ₽\n"
            f"{usd_calculation}"
        )

        bot.send_message(chat_id, result_text, parse_mode="Markdown")

    except Exception as e:
        bot.send_message(chat_id,
                        f"Ошибка при расчете: {str(e)}",
                        parse_mode="Markdown")

# ========== ОСНОВНАЯ ФУНКЦИЯ ЗАПУСКА ==========
def main():
    print("=" * 50)
    print("🤖 ЗАПУСК РАСЧЕТНОГО БОТА С КУРСОМ USDT")
    print("=" * 50)
    print()
    
    # Проверяем и выполняем авторизацию Telethon
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    telethon_authorized = loop.run_until_complete(authorize_telethon())
    
    if not telethon_authorized:
        print("❌ Telethon не авторизован. Бот не может получать курсы.")
        print("Запустите скрипт еще раз для авторизации.")
        return
    
    print()
    print("✅ Все системы готовы")
    print("Бот запускается...")
    print("Для остановки нажмите Ctrl+C")
    print()
    
    # Запускаем бота
    try:
        bot.infinity_polling()
    except KeyboardInterrupt:
        print("\n👋 Бот остановлен")
    except Exception as e:
        print(f"\n❌ Ошибка при запуске бота: {e}")

if __name__ == "__main__":
    main()