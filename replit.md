# AlphaTrackerBot v3.0

## Overview
AlphaTrackerBot v3.0 is a comprehensive Telegram bot for managing cryptocurrency airdrops (drops) for a 7-person team. The bot automatically tracks Activity Points (AP), prioritizes participants based on intelligent scoring, sends automated reminders and reports, and manages financial accounting with different commission structures.

## Project Type
- **Platform**: Telegram Bot (Worker/Background Service)
- **Language**: Python 3.11
- **Database**: SQLite (local file-based)
- **Framework**: pyTelegramBotAPI
- **Architecture**: Modular 3-file structure

## Team Structure

### Members with 20% Commission:
- Ваня
- Дима
- Ярик
- Серёга

### Members receiving 100% of profits:
- releZz
- Назар
- Ангелина

## Core Features

### 1. AP (Activity Points) Management
- Each participant has an AP balance
- **Daily gain**: +17 AP automatically at 00:01
- **Deduction**: -15 AP the day AFTER participating in a drop
- **Refund**: +15 AP returns 15 days after deduction
- All changes tracked in `ap_history` table

### 2. Drop Lifecycle
1. **Creation** (`/newdrop`): Create drop event with date, time, and AP threshold
2. **Recommendation**: Bot automatically suggests top 3 candidates based on scoring
3. **Reservation** (`/reserve`): Participant reserves slot (AP not yet deducted)
4. **Confirmation** (`/claimed` or `/failed`): Confirm participation or failure
5. **Automatic Processing**: Bot handles AP deduction and refund automatically

### 3. Status Flow
- `reserved` → Participant booked the drop
- `claimed` → Confirmed participation (triggers deduction tomorrow)
- `failed` → Didn't get the drop (AP untouched)
- `pending_refund` → Waiting for AP refund
- `refunded` → AP returned

### 4. Intelligent Scoring System
Bot calculates priority score (0-4) based on:
- **+2 points**: AP refund due within ≤3 days
- **+1 point**: AP ≥ (threshold + 20) - has surplus
- **+1 point**: Last successful drop ≥7 days ago
- **+1 point**: Never participated before

Sorting: Score (DESC) → AP (DESC) → Nearest refund date (ASC)

### 5. Automated Tasks
All running in background thread:

**Daily at 00:01:**
- Process AP deductions (for yesterday's claims)
- Process AP refunds (15 days after deduction)
- Award +17 daily AP to all members

**Daily at 12:00:**
- Morning reminder with:
  - AP deductions happening today
  - AP refunds happening today
  - Upcoming refunds (next 5 days)
  - Upcoming drops

**Monday at 10:00:**
- Weekly report with earnings, top performers, low activity warnings

**1st of month at 10:00:**
- Monthly report with totals, top 3, breakdown by token

## Architecture

### File Structure
```
.
├── alpha_bot_part1.py    # Database, configuration, core calculations
├── alpha_bot_part2.py    # Bot commands, reports, parsers
├── alpha_bot_part3.py    # Telegram integration, automation, main()
├── main.py               # Entry point (imports part3)
├── requirements.txt      # Dependencies
├── drops.db             # SQLite database (auto-created)
└── replit.md            # This documentation
```

### Database Schema

**members**: Team member data
- name, ap, daily_ap_gain, updated_at

**drop_events**: Scheduled drops
- id, when_dt, ap_threshold_min/max, symbol, status, created_at, completed_at

**drop_participants**: Individual participation records
- id, event_id, member_name, status, reserved_at, claimed_at
- deduct_date, refund_date, ap_before, ap_after

**ap_history**: Complete audit trail
- id, member_name, change_amount, change_type, event_id, created_at, notes

**trade_reports**: Sales and payouts
- id, event_id, member_name, asset, qty, sell_price
- gross_usd, fees_usd, net_usd, member_payout, share_percent, created_at

## Bot Commands

### Participant Management
- `/drop <Name> <AP>AP` - Update member's AP and show pending refunds
- `/edit <Name> ap <number>` - Manually edit AP value

### Drop Management
- `/newdrop <TOKEN> DD.MM.YYYY HH:MM порог N-M` - Create new drop
- `/reserve <event_id> <Name>` - Reserve slot for drop
- `/claimed <event_id> <Name>` - Confirm successful participation
- `/failed <event_id> <Name>` - Mark as failed (no AP deduction)
- `/force_all <event_id>` - Mark all members as claimed

### Sales & Finance
- `/sold <Name> <ASSET> QTYшт по PRICE$ комса FEE$` - Record sale

### Statistics & Reports
- `/stats` - Current AP of all members with pending drops
- `/calendar` - Upcoming scheduled drops
- `/leaderboard` - Top earners (last 30 days)
- `/rotation` - Fair distribution analysis (last 30 days)
- `/who порог N` - Quick top-3 recommendation without creating drop
- `/export month` - Detailed monthly report

### Help
- `/start` - Show all available commands

## Configuration

### Environment Variables
- **BOT_TOKEN**: Telegram bot token from @BotFather (stored in Replit Secrets)

### Constants (in alpha_bot_part1.py)
```python
TZ = ZoneInfo("Europe/Kyiv")
WORK_START = 11
WORK_END = 23
DAILY_REMINDER_HOUR = 12
WEEKLY_REPORT_DAY = 0  # Monday
WEEKLY_REPORT_HOUR = 10
MONTHLY_REPORT_DAY = 1
MONTHLY_REPORT_HOUR = 10

AP_DEDUCTION = 15
DAILY_AP_GAIN = 17
REFUND_DAYS = 15
```

## Recent Changes

### 2025-10-17: v3.0 Complete Rewrite
- ✅ Implemented 3-file modular architecture
- ✅ Added comprehensive database schema with 5 tables
- ✅ Implemented intelligent scoring system
- ✅ Added background automation thread for scheduled tasks
- ✅ Implemented full drop lifecycle (reserve → claim/fail → refund)
- ✅ Added automatic AP processing at 00:01 daily
- ✅ Added daily reminders at 12:00
- ✅ Added weekly reports (Monday 10:00)
- ✅ Added monthly reports (1st of month 10:00)
- ✅ Implemented all commands from specification
- ✅ Added AP history tracking
- ✅ Added trade reporting with dual commission structure
- ✅ Added calendar, leaderboard, rotation views
- ✅ Set working hours enforcement (11:00-23:00 Kyiv)

### 2025-10-16: Initial Setup
- Installed Python 3.11 and dependencies
- Configured BOT_TOKEN secret
- Set up workflow for continuous operation

## Development Notes

### Working Hours
- Bot responds to most commands only during 11:00-23:00 Kyiv time
- `/start` and `/stats` work 24/7
- Background automation runs 24/7

### Database Management
- Database is local SQLite (not suitable for distributed deployments)
- All AP changes are logged in ap_history for audit trail
- Participants can have multiple pending refunds simultaneously

### Commission Structure
- 20% members: Get 20% of net proceeds, 80% to team
- 100% members: Get 100% of net proceeds

### Background Automation
- Runs in separate daemon thread
- Checks every 60 seconds for scheduled tasks
- Uses flags to prevent duplicate execution
- Flags reset on hour/day changes

## Example Workflows

### Creating and Managing a Drop
```
1. /newdrop FTX 20.10.2025 14:00 порог 200-230
   → Bot creates drop #5 and suggests top 3 candidates

2. /reserve 5 Серёга
   → Серёга reserves slot, AP unchanged

3. (After drop happens)
   /claimed 5 Серёга
   → Status: claimed, AP will be deducted tomorrow

4. (Next day at 00:01 - automatic)
   → Bot deducts 15 AP from Серёга
   → Status changes to pending_refund

5. (15 days later at 00:01 - automatic)
   → Bot refunds 15 AP to Серёга
   → Status changes to refunded
```

### Recording a Sale
```
/sold Серёга CORL 125шт по 0.80$ комса 2.5$
→ Gross: $100.00
→ Net: $97.50
→ Payout to Серёга (20%): $19.50
→ Team gets: $78.00
```

## Future Enhancements
- Reminder notifications before scheduled drops (4h, 2h, 1h, 10min)
- Group chat integration for automated reports
- Export reports to CSV/Excel
- Analytics dashboard
- Multi-language support
