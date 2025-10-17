#!/usr/bin/env python3
"""
AlphaTrackerBot v3.0 - Part 1
Database, Configuration, and Core Calculations
"""

import sqlite3
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import List, Dict, Optional, Tuple

# ============================================================================
# КОНФИГУРАЦИЯ
# ============================================================================

TZ = ZoneInfo("Europe/Kyiv")
WORK_START = 11
WORK_END = 23
DAILY_REMINDER_HOUR = 12
WEEKLY_REPORT_DAY = 0
WEEKLY_REPORT_HOUR = 10
MONTHLY_REPORT_DAY = 1
MONTHLY_REPORT_HOUR = 10

AP_DEDUCTION = 15
DAILY_AP_GAIN = 17
REFUND_DAYS = 15

MEMBERS_WITH_20_PERCENT = {
    "Ваня": 0.2,
    "Дима": 0.2,
    "Ярик": 0.2,
    "Серёга": 0.2,
}

KNOWN_PARTICIPANTS = [
    "Назар", "releZz", "Ангелина", "Ваня", 
    "Дима", "Ярик", "Серёга"
]

# ============================================================================
# БАЗА ДАННЫХ
# ============================================================================

class Database:
    def __init__(self, db_path="drops.db"):
        self.db_path = db_path
        self.init_db()

    def get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        conn = self.get_conn()
        c = conn.cursor()

        # Члены команды
        c.execute("""CREATE TABLE IF NOT EXISTS members (
            name TEXT PRIMARY KEY,
            ap INTEGER DEFAULT 0,
            daily_ap_gain INTEGER DEFAULT 17,
            updated_at TEXT
        )""")

        # События (дропы)
        c.execute("""CREATE TABLE IF NOT EXISTS drop_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            when_dt TEXT NOT NULL,
            ap_threshold_min INTEGER,
            ap_threshold_max INTEGER,
            symbol TEXT,
            status TEXT DEFAULT 'planned',
            created_at TEXT,
            completed_at TEXT
        )""")

        # Участие в дропах
        c.execute("""CREATE TABLE IF NOT EXISTS drop_participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            member_name TEXT,
            status TEXT DEFAULT 'reserved',
            reserved_at TEXT,
            claimed_at TEXT,
            deduct_date TEXT,
            refund_date TEXT,
            ap_before INTEGER,
            ap_after INTEGER,
            FOREIGN KEY (event_id) REFERENCES drop_events(id)
        )""")

        # История изменений AP
        c.execute("""CREATE TABLE IF NOT EXISTS ap_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_name TEXT,
            change_amount INTEGER,
            change_type TEXT,
            event_id INTEGER,
            created_at TEXT,
            notes TEXT
        )""")

        # Отчёты о продажах
        c.execute("""CREATE TABLE IF NOT EXISTS trade_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            member_name TEXT,
            asset TEXT,
            qty REAL,
            sell_price REAL,
            gross_usd REAL,
            fees_usd REAL,
            net_usd REAL,
            member_payout REAL,
            share_percent REAL,
            created_at TEXT
        )""")

        conn.commit()
        conn.close()
        
        self.init_members()

    def init_members(self):
        conn = self.get_conn()
        c = conn.cursor()
        for name in KNOWN_PARTICIPANTS:
            c.execute("INSERT OR IGNORE INTO members (name, ap, daily_ap_gain, updated_at) VALUES (?, 0, 17, ?)",
                     (name, self._now()))
        conn.commit()
        conn.close()

    @staticmethod
    def _now():
        return datetime.now(TZ).isoformat()

    # ========== MEMBERS ==========
    
    def update_member_ap(self, name: str, ap: int):
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("UPDATE members SET ap=?, updated_at=? WHERE name=?", (ap, self._now(), name))
        conn.commit()
        conn.close()

    def get_member(self, name: str) -> Optional[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM members WHERE name=?", (name,))
        row = c.fetchone()
        conn.close()
        if row:
            return dict(row)
        return None

    def get_all_members(self) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM members ORDER BY name")
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    # ========== DROP EVENTS ==========
    
    def create_drop_event(self, when_dt: str, symbol: str, 
                         ap_min: int, ap_max: int) -> int:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""INSERT INTO drop_events 
                    (when_dt, symbol, ap_threshold_min, ap_threshold_max, status, created_at)
                    VALUES (?, ?, ?, ?, 'planned', ?)""",
                 (when_dt, symbol, ap_min, ap_max, self._now()))
        conn.commit()
        event_id = c.lastrowid
        conn.close()
        return event_id

    def get_drop_event(self, event_id: int) -> Optional[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM drop_events WHERE id=?", (event_id,))
        row = c.fetchone()
        conn.close()
        if row:
            return dict(row)
        return None

    def get_upcoming_drops(self) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        now = self._now()
        c.execute("""SELECT * FROM drop_events 
                    WHERE when_dt > ? AND status='planned' 
                    ORDER BY when_dt""", (now,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_all_drops(self, limit: int = 100) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM drop_events ORDER BY when_dt DESC LIMIT ?", (limit,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    # ========== DROP PARTICIPANTS ==========
    
    def reserve_drop(self, event_id: int, member_name: str, ap_before: int):
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""INSERT INTO drop_participants 
                    (event_id, member_name, status, reserved_at, ap_before)
                    VALUES (?, ?, 'reserved', ?, ?)""",
                 (event_id, member_name, self._now(), ap_before))
        conn.commit()
        conn.close()

    def claim_drop(self, event_id: int, member_name: str):
        conn = self.get_conn()
        c = conn.cursor()
        
        now = datetime.now(TZ)
        deduct_date_obj = (now + timedelta(days=1)).date()
        refund_date_obj = deduct_date_obj + timedelta(days=REFUND_DAYS)
        deduct_date = deduct_date_obj.isoformat()
        refund_date = refund_date_obj.isoformat()
        
        c.execute("""UPDATE drop_participants 
                    SET status='claimed', claimed_at=?, deduct_date=?, refund_date=?
                    WHERE event_id=? AND member_name=?""",
                 (self._now(), deduct_date, refund_date, event_id, member_name))
        conn.commit()
        conn.close()

    def fail_drop(self, event_id: int, member_name: str):
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""UPDATE drop_participants 
                    SET status='failed'
                    WHERE event_id=? AND member_name=?""",
                 (event_id, member_name))
        conn.commit()
        conn.close()

    def get_drop_participants(self, event_id: int) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM drop_participants WHERE event_id=?", (event_id,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_member_pending_refunds(self, member_name: str) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""SELECT * FROM drop_participants 
                    WHERE member_name=? AND status IN ('claimed', 'pending_refund')
                    ORDER BY refund_date""",
                 (member_name,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_participants_for_deduction(self, date_str: str) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""SELECT * FROM drop_participants 
                    WHERE deduct_date=? AND status='claimed'""",
                 (date_str,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_participants_for_refund(self, date_str: str) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""SELECT * FROM drop_participants 
                    WHERE refund_date=? AND status='pending_refund'""",
                 (date_str,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def update_participant_status(self, participant_id: int, status: str, ap_after: int = None):
        conn = self.get_conn()
        c = conn.cursor()
        if ap_after is not None:
            c.execute("""UPDATE drop_participants 
                        SET status=?, ap_after=? WHERE id=?""",
                     (status, ap_after, participant_id))
        else:
            c.execute("UPDATE drop_participants SET status=? WHERE id=?", 
                     (status, participant_id))
        conn.commit()
        conn.close()

    # ========== AP HISTORY ==========
    
    def add_ap_history(self, member_name: str, change_amount: int, 
                      change_type: str, event_id: int = None, notes: str = ""):
        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""INSERT INTO ap_history 
                    (member_name, change_amount, change_type, event_id, created_at, notes)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                 (member_name, change_amount, change_type, event_id, self._now(), notes))
        conn.commit()
        conn.close()

    def get_ap_history(self, member_name: str = None, limit: int = 50) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        if member_name:
            c.execute("""SELECT * FROM ap_history 
                        WHERE member_name=? 
                        ORDER BY created_at DESC LIMIT ?""",
                     (member_name, limit))
        else:
            c.execute("SELECT * FROM ap_history ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    # ========== TRADE REPORTS ==========
    
    def create_trade_report(self, event_id: int, member_name: str, asset: str,
                           qty: float, sell_price: float, fees_usd: float):
        gross = qty * sell_price
        net = gross - fees_usd
        
        share_percent = MEMBERS_WITH_20_PERCENT.get(member_name, 0.0)
        if share_percent > 0:
            member_payout = net * share_percent
        else:
            member_payout = net

        conn = self.get_conn()
        c = conn.cursor()
        c.execute("""INSERT INTO trade_reports 
                    (event_id, member_name, asset, qty, sell_price, gross_usd, 
                     fees_usd, net_usd, member_payout, share_percent, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                 (event_id, member_name, asset, qty, sell_price, gross, 
                  fees_usd, net, member_payout, share_percent, self._now()))
        conn.commit()
        conn.close()

    def get_trade_reports(self, days: int = 30) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        cutoff = (datetime.now(TZ) - timedelta(days=days)).isoformat()
        c.execute("""SELECT * FROM trade_reports 
                    WHERE created_at > ? 
                    ORDER BY created_at DESC""", (cutoff,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_member_trades(self, member_name: str, days: int = 30) -> List[Dict]:
        conn = self.get_conn()
        c = conn.cursor()
        cutoff = (datetime.now(TZ) - timedelta(days=days)).isoformat()
        c.execute("""SELECT * FROM trade_reports 
                    WHERE member_name=? AND created_at > ? 
                    ORDER BY created_at DESC""", (member_name, cutoff))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]


# ============================================================================
# ПРИОРИТИЗАЦИЯ (SCORE)
# ============================================================================

def calculate_score(member: Dict, pending_refunds: List[Dict], 
                   ap_threshold: int, last_drop_days: int = None) -> Tuple[int, List[str]]:
    """
    Расчёт score для участника
    +2 — Возврат AP через ≤3 дня
    +1 — AP ≥ (порог + 20)
    +1 — Последний дроп ≥7 дней назад
    +1 — Никогда не участвовал
    """
    score = 0
    signals = []
    
    # Проверка ближайшей даты возврата
    if pending_refunds:
        refund_dates = []
        for ref in pending_refunds:
            if ref.get('refund_date'):
                try:
                    ref_date = datetime.fromisoformat(ref['refund_date']).date()
                    days_until = (ref_date - datetime.now(TZ).date()).days
                    refund_dates.append(days_until)
                except:
                    pass
        
        if refund_dates:
            min_days = min(refund_dates)
            if min_days <= 3:
                score += 2
                signals.append(f"refund≤3d")
    
    # Проверка AP
    ap = member.get("ap", 0)
    if ap >= ap_threshold + 20:
        score += 1
        signals.append("surplus≥20")
    
    # Проверка последнего дропа
    if last_drop_days is None:
        score += 1
        signals.append("never")
    elif last_drop_days >= 7:
        score += 1
        signals.append("rest≥7d")
    
    return min(score, 4), signals


def get_top_candidates(db: Database, ap_threshold: int, limit: int = 3) -> List[Dict]:
    """Возвращает топ-N кандидатов по score"""
    members = db.get_all_members()
    
    scored = []
    for m in members:
        pending = db.get_member_pending_refunds(m['name'])
        
        # Найти последний успешный дроп (не failed)
        conn = db.get_conn()
        c = conn.cursor()
        c.execute("""SELECT claimed_at FROM drop_participants 
                    WHERE member_name=? AND status IN ('claimed', 'pending_refund', 'refunded')
                    ORDER BY claimed_at DESC LIMIT 1""", (m['name'],))
        row = c.fetchone()
        conn.close()
        
        last_drop_days = None
        if row and row['claimed_at']:
            try:
                last_dt = datetime.fromisoformat(row['claimed_at'])
                last_drop_days = (datetime.now(TZ) - last_dt).days
            except:
                pass
        
        score, signals = calculate_score(m, pending, ap_threshold, last_drop_days)
        
        # Ближайшая дата возврата для сортировки
        min_refund_days = 999
        if pending:
            for ref in pending:
                if ref.get('refund_date'):
                    try:
                        ref_date = datetime.fromisoformat(ref['refund_date']).date()
                        days_until = (ref_date - datetime.now(TZ).date()).days
                        min_refund_days = min(min_refund_days, days_until)
                    except:
                        pass
        
        scored.append({
            "name": m["name"],
            "ap": m["ap"],
            "score": score,
            "signals": signals,
            "pending_refunds": pending,
            "last_drop_days": last_drop_days,
            "min_refund_days": min_refund_days
        })
    
    # Сортировка: score (DESC) → AP (DESC) → min_refund_days (ASC)
    scored.sort(key=lambda x: (-x["score"], -x["ap"], x["min_refund_days"]))
    
    return scored[:limit]
