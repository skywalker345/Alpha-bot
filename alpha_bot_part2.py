#!/usr/bin/env python3
"""
AlphaTrackerBot v3.0 - Part 2
Commands, Reports, and Business Logic
"""

import re
from datetime import datetime, timedelta
from alpha_bot_part1 import (
    Database, TZ, AP_DEDUCTION, DAILY_AP_GAIN, REFUND_DAYS,
    MEMBERS_WITH_20_PERCENT, KNOWN_PARTICIPANTS, WORK_START, WORK_END,
    get_top_candidates
)


# ============================================================================
# ПАРСЕРЫ КОМАНД
# ============================================================================

def parse_drop_command(text: str):
    """Парсит: /drop Серёга 255AP"""
    pattern = r"/drop\s+(.+?)\s+(\d+)\s*AP"
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    return {
        "name": match.group(1).strip(),
        "ap": int(match.group(2))
    }


def parse_newdrop_command(text: str):
    """Парсит: /newdrop FTX 17.10.2025 14:00 порог 200-230"""
    pattern = r"/newdrop\s+(.+?)\s+(\d{1,2})\.(\d{1,2})\.(\d{4})\s+(\d{1,2}):(\d{2})\s+порог\s+(\d+)(?:-(\d+))?"
    match = re.search(pattern, text)
    if not match:
        return None
    
    symbol = match.group(1).strip()
    day = int(match.group(2))
    month = int(match.group(3))
    year = int(match.group(4))
    hour = int(match.group(5))
    minute = int(match.group(6))
    threshold_min = int(match.group(7))
    threshold_max = int(match.group(8)) if match.group(8) else threshold_min
    
    when_dt = datetime(year, month, day, hour, minute, tzinfo=TZ)
    
    return {
        "symbol": symbol,
        "when_dt": when_dt.isoformat(),
        "ap_min": threshold_min,
        "ap_max": threshold_max,
        "dt_obj": when_dt
    }


def parse_reserve_command(text: str):
    """Парсит: /reserve 5 Серёга"""
    pattern = r"/reserve\s+(\d+)\s+(.+)"
    match = re.search(pattern, text)
    if not match:
        return None
    return {
        "event_id": int(match.group(1)),
        "name": match.group(2).strip()
    }


def parse_claimed_command(text: str):
    """Парсит: /claimed 5 Серёга"""
    pattern = r"/claimed\s+(\d+)\s+(.+)"
    match = re.search(pattern, text)
    if not match:
        return None
    return {
        "event_id": int(match.group(1)),
        "name": match.group(2).strip()
    }


def parse_failed_command(text: str):
    """Парсит: /failed 5 Ваня"""
    pattern = r"/failed\s+(\d+)\s+(.+)"
    match = re.search(pattern, text)
    if not match:
        return None
    return {
        "event_id": int(match.group(1)),
        "name": match.group(2).strip()
    }


def parse_sold_command(text: str):
    """Парсит: /sold Серёга CORL 125шт по 0.80$ комса 2.5$"""
    pattern = r"/sold\s+(.+?)\s+(\w+)\s+(\d+)\s*шт\s+по\s+([\d.]+)\s*\$?\s+комса\s+([\d.]+)\s*\$?"
    match = re.search(pattern, text)
    if not match:
        return None
    return {
        "member_name": match.group(1).strip(),
        "asset": match.group(2).strip(),
        "qty": int(match.group(3)),
        "sell_price": float(match.group(4)),
        "fees_usd": float(match.group(5))
    }


def parse_who_command(text: str):
    """Парсит: /who порог 210"""
    pattern = r"/who\s+порог\s+(\d+)"
    match = re.search(pattern, text)
    if not match:
        return None
    return {"threshold": int(match.group(1))}


def parse_edit_command(text: str):
    """Парсит: /edit Серёга ap 260"""
    pattern = r"/edit\s+(.+?)\s+ap\s+(\d+)"
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    return {
        "name": match.group(1).strip(),
        "ap": int(match.group(2))
    }


def parse_force_all_command(text: str):
    """Парсит: /force_all 5"""
    pattern = r"/force_all\s+(\d+)"
    match = re.search(pattern, text)
    if not match:
        return None
    return {"event_id": int(match.group(1))}


# ============================================================================
# ИНТЕРФЕЙС БОТА
# ============================================================================

class AlphaTrackerBot:
    def __init__(self):
        self.db = Database()
        self.last_drop_event = None

    def is_working_hours(self) -> bool:
        now = datetime.now(TZ)
        return WORK_START <= now.hour < WORK_END

    def handle_command(self, text: str) -> str:
        """Основной обработчик команд"""
        
        # /start и /stats работают всегда
        if text.strip() == "/start":
            return self.cmd_start()
        elif text.strip() == "/stats":
            return self.cmd_stats()
        
        # Остальные команды только в рабочие часы
        if not self.is_working_hours():
            return f"😴 Бот отдыхает до {WORK_START}:00 ⏰"

        text = text.strip()

        if text.startswith("/drop "):
            return self.cmd_drop(text)
        elif text.startswith("/newdrop"):
            return self.cmd_newdrop(text)
        elif text.startswith("/reserve"):
            return self.cmd_reserve(text)
        elif text.startswith("/claimed"):
            return self.cmd_claimed(text)
        elif text.startswith("/failed"):
            return self.cmd_failed(text)
        elif text.startswith("/force_all"):
            return self.cmd_force_all(text)
        elif text.startswith("/sold"):
            return self.cmd_sold(text)
        elif text == "/calendar":
            return self.cmd_calendar()
        elif text == "/leaderboard":
            return self.cmd_leaderboard()
        elif text == "/rotation":
            return self.cmd_rotation()
        elif text.startswith("/who"):
            return self.cmd_who(text)
        elif text.startswith("/edit"):
            return self.cmd_edit(text)
        elif text.startswith("/export"):
            return self.cmd_export(text)
        else:
            return "❓ Неизвестная команда. Используй /start для справки."

    def cmd_start(self) -> str:
        return """🤖 **AlphaTrackerBot v3.0**

**📝 Управление участниками:**
• `/drop <Имя> <AP>AP` — обновить AP
• `/edit <Имя> ap <число>` — изменить AP

**💧 Управление дропами:**
• `/newdrop <TOKEN> DD.MM.YYYY HH:MM порог N-M` — создать дроп
• `/reserve <event_id> <Имя>` — забронировать
• `/claimed <event_id> <Имя>` — подтвердить участие
• `/failed <event_id> <Имя>` — не получилось
• `/force_all <event_id>` — все забрали

**💰 Продажи:**
• `/sold <Имя> <ASSET> QTYшт по PRICE$ комса FEE$`

**📊 Статистика:**
• `/stats` — текущие AP всех
• `/calendar` — предстоящие дропы
• `/leaderboard` — топ по заработку (30д)
• `/rotation` — справедливое распределение
• `/who порог N` — быстрый топ-3
• `/export month` — месячный отчёт

🔗 Рабочие часы: 11:00–23:00 (Kyiv)
"""

    def cmd_drop(self, text: str) -> str:
        parsed = parse_drop_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/drop <Имя> <AP>AP"
        
        name = parsed["name"]
        ap = parsed["ap"]
        
        member = self.db.get_member(name)
        if not member:
            return f"❌ Участник {name} не найден"
        
        old_ap = member["ap"]
        self.db.update_member_ap(name, ap)
        
        result = f"✅ {name}: {ap} AP обновлено"
        
        # Показать pending refunds
        pending = self.db.get_member_pending_refunds(name)
        if pending:
            result += "\n\n⏳ Ожидает возврата:"
            for p in pending:
                if p.get('refund_date'):
                    try:
                        ref_date = datetime.fromisoformat(p['refund_date']).date()
                        days_until = (ref_date - datetime.now(TZ).date()).days
                        date_str = ref_date.strftime("%d.%m")
                        result += f"\n  • +{AP_DEDUCTION} AP через {days_until}д ({date_str})"
                    except:
                        pass
        
        return result

    def cmd_newdrop(self, text: str) -> str:
        parsed = parse_newdrop_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/newdrop <TOKEN> DD.MM.YYYY HH:MM порог N-M"
        
        event_id = self.db.create_drop_event(
            parsed["when_dt"],
            parsed["symbol"],
            parsed["ap_min"],
            parsed["ap_max"]
        )
        self.last_drop_event = event_id
        
        # Получаем топ-3
        top3 = get_top_candidates(self.db, parsed["ap_min"], limit=3)
        
        dt_str = parsed["dt_obj"].strftime("%d.%m %H:%M")
        result = f"💧 **Дроп #{event_id} создан**\n"
        result += f"🎯 {parsed['symbol']} | {dt_str} | Порог {parsed['ap_min']}"
        if parsed['ap_max'] != parsed['ap_min']:
            result += f"-{parsed['ap_max']}"
        result += " AP\n"
        
        result += "\n🏆 Рекомендую (топ-3):\n"
        for i, cand in enumerate(top3, 1):
            signals_str = ", ".join(cand['signals']) if cand['signals'] else "—"
            result += f"  {i}️⃣ **{cand['name']}** (score {cand['score']}) — {cand['ap']}AP"
            if cand['pending_refunds']:
                result += f", вернут через {cand['min_refund_days']}д"
            result += f"\n      ↳ {signals_str}\n"
        
        result += f"\n📋 Бронирование: /reserve {event_id} <Имя>"
        result += "\n⏰ Напоминания: за 4ч, 2ч, 1ч, 10мин"
        
        return result

    def cmd_reserve(self, text: str) -> str:
        parsed = parse_reserve_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/reserve <event_id> <Имя>"
        
        event_id = parsed["event_id"]
        name = parsed["name"]
        
        event = self.db.get_drop_event(event_id)
        if not event:
            return f"❌ Дроп #{event_id} не найден"
        
        member = self.db.get_member(name)
        if not member:
            return f"❌ Участник {name} не найден"
        
        self.db.reserve_drop(event_id, name, member['ap'])
        
        when_dt = datetime.fromisoformat(event['when_dt'])
        dt_str = when_dt.strftime("%d.%m %H:%M")
        
        result = f"✅ {name} забронировал дроп #{event_id}\n\n"
        result += f"💧 {event['symbol']} | {dt_str}\n"
        result += f"📊 Текущий AP: {member['ap']}\n\n"
        result += f"❗ AP пока НЕ списываются (ждём подтверждения)\n"
        result += f"⏰ После дропа нажми: /claimed {event_id} {name}"
        
        return result

    def cmd_claimed(self, text: str) -> str:
        parsed = parse_claimed_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/claimed <event_id> <Имя>"
        
        event_id = parsed["event_id"]
        name = parsed["name"]
        
        event = self.db.get_drop_event(event_id)
        if not event:
            return f"❌ Дроп #{event_id} не найден"
        
        self.db.claim_drop(event_id, name)
        
        now = datetime.now(TZ)
        deduct_date = (now + timedelta(days=1)).date()
        refund_date = deduct_date + timedelta(days=REFUND_DAYS)
        days_to_refund_from_now = (refund_date - now.date()).days
        days_between_deduct_refund = (refund_date - deduct_date).days
        
        member = self.db.get_member(name)
        current_ap = member['ap']
        ap_after = current_ap - AP_DEDUCTION
        
        result = f"🎉 {name} успешно забрал дроп #{event_id}!\n\n"
        result += f"📉 Списание ({deduct_date.strftime('%d.%m')}):\n"
        result += f"  • Через 1д спишется: -{AP_DEDUCTION} AP\n"
        result += f"  • AP станет: {current_ap} → {ap_after}\n\n"
        result += f"📈 Возврат ({refund_date.strftime('%d.%m')}):\n"
        result += f"  • Через {days_to_refund_from_now}д вернётся: +{AP_DEDUCTION} AP\n"
        result += f"  • AP станет: {ap_after} → {current_ap}\n\n"
        result += f"⏰ От списания до возврата: {days_between_deduct_refund} дней"
        
        return result

    def cmd_failed(self, text: str) -> str:
        parsed = parse_failed_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/failed <event_id> <Имя>"
        
        event_id = parsed["event_id"]
        name = parsed["name"]
        
        event = self.db.get_drop_event(event_id)
        if not event:
            return f"❌ Дроп #{event_id} не найден"
        
        self.db.fail_drop(event_id, name)
        
        member = self.db.get_member(name)
        
        result = f"😔 {name} не смог забрать дроп #{event_id}\n\n"
        result += f"❗ AP НЕ списываются\n"
        result += f"📊 AP остаётся: {member['ap']}\n"
        result += f"✅ Можешь брать следующий дроп!"
        
        return result

    def cmd_force_all(self, text: str) -> str:
        parsed = parse_force_all_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/force_all <event_id>"
        
        event_id = parsed["event_id"]
        event = self.db.get_drop_event(event_id)
        if not event:
            return f"❌ Дроп #{event_id} не найден"
        
        result = f"💪 **ВСЕ ЗАБРАЛИ ДРОП #{event_id}**\n\n"
        
        now = datetime.now(TZ)
        deduct_date = (now + timedelta(days=1)).date()
        refund_date = deduct_date + timedelta(days=REFUND_DAYS)
        
        for name in KNOWN_PARTICIPANTS:
            member = self.db.get_member(name)
            current_ap = member['ap']
            ap_after = current_ap - AP_DEDUCTION
            
            self.db.reserve_drop(event_id, name, current_ap)
            self.db.claim_drop(event_id, name)
            
            result += f"✅ {name}: {current_ap} → {ap_after} AP\n"
        
        result += f"\n📅 Списание: {deduct_date.strftime('%d.%m')}\n"
        result += f"📅 Возврат: {refund_date.strftime('%d.%m')}"
        
        return result

    def cmd_sold(self, text: str) -> str:
        parsed = parse_sold_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/sold <Имя> <ASSET> QTYшт по PRICE$ комса FEE$"
        
        member_name = parsed["member_name"]
        asset = parsed["asset"]
        qty = parsed["qty"]
        sell_price = parsed["sell_price"]
        fees = parsed["fees_usd"]
        
        gross = qty * sell_price
        net = gross - fees
        
        share_percent = MEMBERS_WITH_20_PERCENT.get(member_name, 0.0)
        if share_percent > 0:
            member_payout = net * share_percent
            result = f"✅ {member_name} продал {qty} {asset} по ${sell_price}\n\n"
            result += f"💵 Gross: ${gross:.2f}\n"
            result += f"💵 Net: ${net:.2f}\n"
            result += f"💰 Участнику (20%): ${member_payout:.2f}"
        else:
            member_payout = net
            result = f"✅ {member_name} продал {qty} {asset} по ${sell_price}\n\n"
            result += f"💵 Gross: ${gross:.2f}\n"
            result += f"💵 Net: ${net:.2f}\n"
            result += f"💰 Участнику (100%): ${member_payout:.2f}"
        
        event_id = self.last_drop_event or 0
        self.db.create_trade_report(event_id, member_name, asset, qty, sell_price, fees)
        
        return result

    def cmd_stats(self) -> str:
        members = self.db.get_all_members()
        if not members:
            return "❌ Нет участников."
        
        result = "📊 **СТАТИСТИКА УЧАСТНИКОВ**\n\n"
        for m in members:
            pending = self.db.get_member_pending_refunds(m['name'])
            status = "🟢"
            extra = ""
            if pending:
                extra = f" (⏳ {len(pending)} дропов)"
            result += f"• {m['name']}: {status} {m['ap']}AP{extra}\n"
        
        return result

    def cmd_calendar(self) -> str:
        drops = self.db.get_upcoming_drops()
        if not drops:
            return "📅 Нет предстоящих дропов"
        
        result = "📅 **КАЛЕНДАРЬ ДРОПОВ**\n\n"
        now = datetime.now(TZ)
        
        for drop in drops:
            when_dt = datetime.fromisoformat(drop['when_dt'])
            dt_str = when_dt.strftime("%d.%m.%Y %H:%M")
            days_until = (when_dt.date() - now.date()).days
            
            time_desc = "сегодня" if days_until == 0 else f"через {days_until}д"
            
            result += f"💧 **Дроп #{drop['id']} — {drop['symbol']}**\n"
            result += f"  📅 {dt_str} ({time_desc})\n"
            result += f"  🎯 Порог: {drop['ap_threshold_min']}"
            if drop['ap_threshold_max'] != drop['ap_threshold_min']:
                result += f"-{drop['ap_threshold_max']}"
            result += " AP\n"
            
            participants = self.db.get_drop_participants(drop['id'])
            if participants:
                names = [p['member_name'] for p in participants]
                result += f"  👥 Забронировали: {', '.join(names)}\n"
            else:
                result += f"  👥 Забронировали: —\n"
            result += "\n"
        
        return result

    def cmd_leaderboard(self) -> str:
        trades = self.db.get_trade_reports(days=30)
        if not trades:
            return "🏆 Нет данных о продажах за последние 30 дней"
        
        # Подсчёт по участникам
        stats = {}
        for trade in trades:
            name = trade['member_name']
            if name not in stats:
                stats[name] = {'total': 0, 'count': 0, 'payout': 0}
            stats[name]['total'] += trade['net_usd']
            stats[name]['payout'] += trade['member_payout']
            stats[name]['count'] += 1
        
        # Сортировка
        sorted_stats = sorted(stats.items(), key=lambda x: x[1]['total'], reverse=True)
        
        result = "🏆 **ЛИДЕРБОРД (30 дней)**\n\n"
        medals = ["🥇", "🥈", "🥉"]
        
        for i, (name, data) in enumerate(sorted_stats):
            medal = medals[i] if i < 3 else f"{i+1}."
            result += f"{medal} {name}: ${data['total']:.2f}\n"
            result += f"    ↳ {data['count']} продаж, выплата: ${data['payout']:.2f}\n\n"
        
        return result

    def cmd_rotation(self) -> str:
        conn = self.db.get_conn()
        c = conn.cursor()
        
        result = "🔄 **СПРАВЕДЛИВОЕ РАСПРЕДЕЛЕНИЕ (30 дней)**\n\n"
        cutoff = (datetime.now(TZ) - timedelta(days=30)).isoformat()
        
        for name in KNOWN_PARTICIPANTS:
            c.execute("""SELECT COUNT(*) as cnt, MAX(claimed_at) as last
                        FROM drop_participants 
                        WHERE member_name=? AND status IN ('claimed', 'pending_refund', 'refunded')
                        AND claimed_at > ?""", (name, cutoff))
            row = c.fetchone()
            
            count = row['cnt'] if row else 0
            last_dt = row['last'] if row and row['last'] else None
            
            stars = "⭐" * count
            result += f"• {name}: {count} дропов {stars}\n"
            
            if last_dt:
                try:
                    last = datetime.fromisoformat(last_dt)
                    days_ago = (datetime.now(TZ) - last).days
                    result += f"    ↳ Последний: {days_ago}д назад\n"
                    if days_ago >= 10:
                        result += f"    ⚠️ Нужно дать приоритет!\n"
                except:
                    pass
            else:
                result += f"    ↳ Не участвовал\n"
            result += "\n"
        
        conn.close()
        return result

    def cmd_who(self, text: str) -> str:
        parsed = parse_who_command(text)
        if not parsed:
            return "❌ Используй: /who порог N"
        
        threshold = parsed["threshold"]
        top3 = get_top_candidates(self.db, threshold, limit=3)
        
        result = f"🎯 **Топ-3 на порог {threshold}AP**\n\n"
        for i, cand in enumerate(top3, 1):
            result += f"{i}. **{cand['name']}** (score {cand['score']}) — {cand['ap']}AP\n"
        
        return result

    def cmd_edit(self, text: str) -> str:
        parsed = parse_edit_command(text)
        if not parsed:
            return "❌ Неверный формат. Используй:\n/edit <Имя> ap <число>"
        
        name = parsed["name"]
        new_ap = parsed["ap"]
        
        member = self.db.get_member(name)
        if not member:
            return f"❌ Участник {name} не найден"
        
        old_ap = member["ap"]
        self.db.update_member_ap(name, new_ap)
        
        return f"✅ {name}: AP обновлено {old_ap} → {new_ap}"

    def cmd_export(self, text: str) -> str:
        if "month" not in text.lower():
            return "❌ Используй: /export month"
        
        return self.generate_monthly_report()

    def generate_monthly_report(self) -> str:
        """Генерация месячного отчёта"""
        trades = self.db.get_trade_reports(days=30)
        if not trades:
            return "📊 Нет данных за последний месяц"
        
        total_gross = sum(t['gross_usd'] for t in trades)
        total_net = sum(t['net_usd'] for t in trades)
        total_payout = sum(t['member_payout'] for t in trades)
        team_share = total_net - total_payout
        
        result = f"🎉 **ИТОГИ МЕСЯЦА**\n\n"
        result += f"💎 Общий заработок: ${total_net:.2f}\n"
        result += f"💰 Выплачено участникам: ${total_payout:.2f}\n"
        result += f"👥 Команде: ${team_share:.2f}\n"
        result += f"📦 Продаж: {len(trades)}\n\n"
        
        # Топ-3
        stats = {}
        for trade in trades:
            name = trade['member_name']
            if name not in stats:
                stats[name] = {'total': 0, 'count': 0, 'payout': 0}
            stats[name]['total'] += trade['net_usd']
            stats[name]['payout'] += trade['member_payout']
            stats[name]['count'] += 1
        
        sorted_stats = sorted(stats.items(), key=lambda x: x[1]['total'], reverse=True)
        
        result += "🏆 **ТОП-3 МЕСЯЦА:**\n"
        medals = ["🥇", "🥈", "🥉"]
        for i, (name, data) in enumerate(sorted_stats[:3]):
            result += f"{medals[i]} {name}: ${data['total']:.2f} "
            result += f"({data['count']} дропов, выплата: ${data['payout']:.2f})\n"
        
        return result
