#!/usr/bin/env python3
"""
AlphaTrackerBot v3.0 - Part 3
Telegram Integration, Background Tasks, and Main Entry Point
"""

import os
import threading
import time
from datetime import datetime, timedelta
from alpha_bot_part1 import (
    Database, TZ, AP_DEDUCTION, DAILY_AP_GAIN, REFUND_DAYS,
    DAILY_REMINDER_HOUR, WEEKLY_REPORT_DAY, WEEKLY_REPORT_HOUR,
    MONTHLY_REPORT_DAY, MONTHLY_REPORT_HOUR
)
from alpha_bot_part2 import AlphaTrackerBot


# ============================================================================
# ФОНОВЫЕ ЗАДАЧИ
# ============================================================================

class BackgroundAutomation:
    def __init__(self, bot: AlphaTrackerBot, telegram_bot=None):
        self.bot = bot
        self.telegram_bot = telegram_bot
        self.db = bot.db
        self.last_check_hour = -1
        self.last_check_day = -1
        self.daily_deduction_done = False
        self.daily_reminder_done = False
        self.weekly_report_done = False
        self.monthly_report_done = False

    def run_forever(self):
        """Запускает фоновый цикл проверки задач"""
        print("🔄 Автоматика запущена")
        
        while True:
            try:
                now = datetime.now(TZ)
                current_hour = now.hour
                current_day = now.day
                current_weekday = now.weekday()
                
                # Сброс флагов при смене часа
                if current_hour != self.last_check_hour:
                    self.last_check_hour = current_hour
                    self.daily_reminder_done = False
                
                # Сброс флагов при смене дня
                if current_day != self.last_check_day:
                    self.last_check_day = current_day
                    self.daily_deduction_done = False
                    self.weekly_report_done = False
                    self.monthly_report_done = False
                
                # 00:01 - Обработка списаний/возвратов AP
                if current_hour == 0 and now.minute >= 1 and not self.daily_deduction_done:
                    self.process_ap_changes()
                    self.daily_deduction_done = True
                
                # 12:00 - Ежедневное напоминание
                if current_hour == DAILY_REMINDER_HOUR and not self.daily_reminder_done:
                    self.send_daily_reminder()
                    self.daily_reminder_done = True
                
                # Понедельник 10:00 - Недельный отчёт
                if (current_weekday == WEEKLY_REPORT_DAY and 
                    current_hour == WEEKLY_REPORT_HOUR and 
                    not self.weekly_report_done):
                    self.send_weekly_report()
                    self.weekly_report_done = True
                
                # 1-го числа 10:00 - Месячный отчёт
                if (current_day == MONTHLY_REPORT_DAY and 
                    current_hour == MONTHLY_REPORT_HOUR and 
                    not self.monthly_report_done):
                    self.send_monthly_report()
                    self.monthly_report_done = True
                
            except Exception as e:
                print(f"❌ Ошибка в автоматике: {e}")
            
            time.sleep(60)

    def process_ap_changes(self):
        """Обработка списаний и возвратов AP в 00:01"""
        print("🔄 Обработка списаний/возвратов AP...")
        today = datetime.now(TZ).date().isoformat()
        
        # Списания
        deductions = self.db.get_participants_for_deduction(today)
        for p in deductions:
            member = self.db.get_member(p['member_name'])
            if member:
                new_ap = member['ap'] - AP_DEDUCTION
                self.db.update_member_ap(p['member_name'], new_ap)
                self.db.update_participant_status(p['id'], 'pending_refund', new_ap)
                self.db.add_ap_history(
                    p['member_name'], 
                    -AP_DEDUCTION, 
                    'deduction', 
                    p['event_id'],
                    f"Списание за дроп #{p['event_id']}"
                )
                print(f"  ✅ {p['member_name']}: -{AP_DEDUCTION} AP ({member['ap']} → {new_ap})")
        
        # Возвраты
        refunds = self.db.get_participants_for_refund(today)
        for p in refunds:
            member = self.db.get_member(p['member_name'])
            if member:
                new_ap = member['ap'] + AP_DEDUCTION
                self.db.update_member_ap(p['member_name'], new_ap)
                self.db.update_participant_status(p['id'], 'refunded')
                self.db.add_ap_history(
                    p['member_name'], 
                    AP_DEDUCTION, 
                    'refund', 
                    p['event_id'],
                    f"Возврат за дроп #{p['event_id']}"
                )
                print(f"  ✅ {p['member_name']}: +{AP_DEDUCTION} AP ({member['ap']} → {new_ap})")
        
        # Начисление ежедневных AP
        members = self.db.get_all_members()
        for m in members:
            new_ap = m['ap'] + DAILY_AP_GAIN
            self.db.update_member_ap(m['name'], new_ap)
            self.db.add_ap_history(
                m['name'], 
                DAILY_AP_GAIN, 
                'daily_gain',
                notes="Ежедневное начисление"
            )
        print(f"  ✅ Начислено +{DAILY_AP_GAIN} AP всем участникам")

    def send_daily_reminder(self):
        """Ежедневное напоминание в 12:00"""
        print("📅 Отправка ежедневного напоминания...")
        
        now = datetime.now(TZ)
        today = now.date().isoformat()
        
        message = f"☀️ **ДОБРОЕ УТРО!** ({now.strftime('%d.%m.%Y')})\n\n"
        
        # Кому сегодня спишутся AP
        deductions = self.db.get_participants_for_deduction(today)
        if deductions:
            message += "🔴 **СЕГОДНЯ СПИШУТСЯ AP:**\n"
            for p in deductions:
                member = self.db.get_member(p['member_name'])
                if member:
                    new_ap = member['ap'] - AP_DEDUCTION
                    message += f"  • {p['member_name']}: -{AP_DEDUCTION} AP ({member['ap']} → {new_ap})\n"
            message += "\n"
        
        # Кому сегодня вернутся AP
        refunds = self.db.get_participants_for_refund(today)
        if refunds:
            message += "✅ **СЕГОДНЯ ВЕРНУТСЯ AP:**\n"
            for p in refunds:
                member = self.db.get_member(p['member_name'])
                if member:
                    new_ap = member['ap'] + AP_DEDUCTION
                    message += f"  • {p['member_name']}: +{AP_DEDUCTION} AP ({member['ap']} → {new_ap}) 🎉\n"
            message += "\n"
        
        # Скоро вернутся
        upcoming_refunds = []
        for name in self.db.get_all_members():
            pending = self.db.get_member_pending_refunds(name['name'])
            for p in pending:
                if p.get('refund_date'):
                    try:
                        ref_date = datetime.fromisoformat(p['refund_date']).date()
                        days_until = (ref_date - now.date()).days
                        if 1 <= days_until <= 5:
                            upcoming_refunds.append((name['name'], days_until))
                    except:
                        pass
        
        if upcoming_refunds:
            message += "📅 **СКОРО ВЕРНУТСЯ:**\n"
            for name, days in sorted(upcoming_refunds, key=lambda x: x[1]):
                message += f"  • {name}: через {days}д (+{AP_DEDUCTION} AP)\n"
            message += "\n"
        
        # Ближайшие дропы
        drops = self.db.get_upcoming_drops()
        if drops:
            message += "💧 **БЛИЖАЙШИЕ ДРОПЫ:**\n"
            for drop in drops[:3]:
                when_dt = datetime.fromisoformat(drop['when_dt'])
                days_until = (when_dt.date() - now.date()).days
                time_desc = "сегодня" if days_until == 0 else f"через {days_until}д"
                message += f"  • {drop['symbol']} — {when_dt.strftime('%d.%m %H:%M')} ({time_desc})\n"
        
        self.send_to_telegram(message)

    def send_weekly_report(self):
        """Недельный отчёт (понедельник 10:00)"""
        print("📊 Отправка недельного отчёта...")
        
        trades = self.db.get_trade_reports(days=7)
        if not trades:
            return
        
        total_net = sum(t['net_usd'] for t in trades)
        
        # Предыдущая неделя для сравнения
        prev_trades = self.db.get_trade_reports(days=14)
        prev_week_trades = [t for t in prev_trades if t not in trades]
        prev_total = sum(t['net_usd'] for t in prev_week_trades) if prev_week_trades else 0
        
        change = 0
        if prev_total > 0:
            change = ((total_net - prev_total) / prev_total) * 100
        
        now = datetime.now(TZ)
        week_start = (now - timedelta(days=7)).strftime('%d.%m')
        week_end = now.strftime('%d.%m.%Y')
        
        message = f"📊 **НЕДЕЛЬНЫЙ ОТЧЁТ** ({week_start}-{week_end})\n\n"
        message += f"💰 Заработано: ${total_net:.2f}"
        if change != 0:
            sign = "+" if change > 0 else ""
            message += f" ({sign}{change:.0f}% к прошлой неделе)"
        message += f"\n📦 Продаж: {len(trades)}\n\n"
        
        # Топ недели
        stats = {}
        for trade in trades:
            name = trade['member_name']
            if name not in stats:
                stats[name] = {'total': 0, 'count': 0}
            stats[name]['total'] += trade['net_usd']
            stats[name]['count'] += 1
        
        sorted_stats = sorted(stats.items(), key=lambda x: x[1]['total'], reverse=True)
        
        message += "🏆 **Топ недели:**\n"
        for i, (name, data) in enumerate(sorted_stats[:3], 1):
            message += f"  {i}. {name}: ${data['total']:.2f} ({data['count']} дропа)\n"
        
        # Кто мало участвовал
        conn = self.db.get_conn()
        c = conn.cursor()
        cutoff = (now - timedelta(days=7)).isoformat()
        low_activity = []
        
        for name in self.db.get_all_members():
            c.execute("""SELECT COUNT(*) as cnt FROM drop_participants 
                        WHERE member_name=? AND status IN ('claimed', 'pending_refund', 'refunded')
                        AND claimed_at > ?""", (name['name'], cutoff))
            row = c.fetchone()
            if row and row['cnt'] <= 1:
                low_activity.append((name['name'], row['cnt']))
        conn.close()
        
        if low_activity:
            message += "\n⚠️ **Мало участвовали:**\n"
            for name, count in low_activity:
                message += f"  • {name}: {count} дроп (нужно дать приоритет)\n"
        
        self.send_to_telegram(message)

    def send_monthly_report(self):
        """Месячный отчёт (1-го числа 10:00)"""
        print("🎉 Отправка месячного отчёта...")
        message = self.bot.generate_monthly_report()
        message += "\n\n🎯 Следующий месяц: цель +10%!"
        self.send_to_telegram(message)

    def send_to_telegram(self, message: str):
        """Отправка сообщения в Telegram"""
        if self.telegram_bot:
            try:
                # Здесь нужно добавить отправку в группу/канал
                # self.telegram_bot.send_message(CHAT_ID, message, parse_mode="Markdown")
                print(f"📤 Сообщение готово к отправке:\n{message}\n")
            except Exception as e:
                print(f"❌ Ошибка отправки: {e}")
        else:
            print(f"📝 Автоотчёт:\n{message}\n")


# ============================================================================
# TELEGRAM BOT ADAPTER
# ============================================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

class TelegramBotAdapter:
    """Адаптер для pyTelegramBotAPI"""
    
    def __init__(self, token: str):
        try:
            import telebot
            self.bot = telebot.TeleBot(token)
            self.tracker = AlphaTrackerBot()
            self.automation = None
            self.is_connected = True
            print(f"✅ Telegram бот подключен!")
        except ImportError:
            print("❌ Библиотека pyTelegramBotAPI не установлена.")
            self.is_connected = False
        except Exception as e:
            print(f"❌ Ошибка подключения: {e}")
            self.is_connected = False

    def setup_handlers(self):
        """Регистрирует обработчики сообщений"""
        if not self.is_connected:
            return

        @self.bot.message_handler(func=lambda message: True)
        def handle_message(message):
            text = message.text.strip()
            response = self.tracker.handle_command(text)
            try:
                self.bot.reply_to(message, response, parse_mode="Markdown")
            except Exception as e:
                self.bot.reply_to(message, response)

    def start_polling(self):
        """Запускает polling"""
        if not self.is_connected:
            print("❌ Telegram адаптер не инициализирован.")
            return
        
        # Запускаем фоновую автоматику
        self.automation = BackgroundAutomation(self.tracker, self.bot)
        automation_thread = threading.Thread(target=self.automation.run_forever, daemon=True)
        automation_thread.start()

        print("🚀 Telegram бот начал слушать сообщения...")
        try:
            self.bot.infinity_polling()
        except KeyboardInterrupt:
            print("\n👋 Бот остановлен")


# ============================================================================
# ГЛАВНОЕ МЕНЮ (CLI + Telegram)
# ============================================================================

def main():
    print("🤖 AlphaTrackerBot v3.0\n")
    
    # Проверяем токен
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE" or not BOT_TOKEN:
        print("❌ Ошибка: токен Telegram не установлен!")
        print("\n📌 Установите переменную окружения BOT_TOKEN")
        print("   export BOT_TOKEN='123456:ABCDEFghijklmnop'")
        print("   python3 alpha_bot_part3.py\n")
        return

    # На Render/Replit/серверах запускаем только Telegram режим
    is_render = os.getenv("RENDER") == "true"
    is_replit = os.getenv("REPL_ID") is not None
    
    if is_render or is_replit:
        print("🚀 Запуск в режиме Telegram бота\n")
        tg_bot = TelegramBotAdapter(BOT_TOKEN)
        if tg_bot.is_connected:
            tg_bot.setup_handlers()
            tg_bot.start_polling()
    else:
        # Локально: спрашиваем режим
        try:
            choice = input("CLI (1) или Telegram (2)? [2]: ").strip() or "2"
        except EOFError:
            choice = "2"

        if choice == "2":
            tg_bot = TelegramBotAdapter(BOT_TOKEN)
            if tg_bot.is_connected:
                tg_bot.setup_handlers()
                tg_bot.start_polling()
        else:
            # CLI режим для тестирования
            bot = AlphaTrackerBot()
            automation = BackgroundAutomation(bot)
            automation_thread = threading.Thread(target=automation.run_forever, daemon=True)
            automation_thread.start()
            
            print("🤖 AlphaTrackerBot v3.0 (CLI режим)")
            print("Автоматика запущена в фоне")
            print("Введи команду или /start для справки. /exit для выхода.\n")

            while True:
                try:
                    user_input = input(">>> ").strip()
                    if user_input.lower() == "/exit":
                        print("👋 До свидания!")
                        break
                    if not user_input:
                        continue

                    response = bot.handle_command(user_input)
                    print(f"\n{response}\n")
                except KeyboardInterrupt:
                    print("\n👋 Выход...")
                    break
                except Exception as e:
                    print(f"❌ Ошибка: {e}\n")


if __name__ == "__main__":
    main()
