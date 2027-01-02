#!/usr/bin/env python3
"""
Cloud-native 21:00 Madrid Executive Telegram Summary (100% dynamic, zero hardcoded stale text).
"""
import calendar
import datetime as dt
import json
import os
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

import build_test_dashboard

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(ROOT, "data.json")
TZ = ZoneInfo("Europe/Madrid")
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def build_report():
    data = json.load(open(DATA_PATH))
    S = data.get("summary", {})
    g_camps = data.get("google_campaigns", [])
    m_as = data.get("meta_adsets", [])
    m_ads = data.get("meta_ads", [])
    daily = data.get("daily", [])

    now = dt.datetime.now(TZ)
    mes = MESES[now.month - 1]
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    days_left = max(0, days_in_month - now.day)

    tot_spend = float(S.get("total_spend", 0))
    g_spend = float(S.get("google_spend", 0))
    m_spend = float(S.get("meta_spend", 0))
    rem = max(0.0, 1500.0 - tot_spend)
    meta_rem = max(0.0, 200.0 - m_spend)
    net_sales = float(S.get("net_sales", 0))
    orders = int(S.get("orders", 0))
    mer = (net_sales / tot_spend) if tot_spend > 0 else 0.0

    today_row = daily[-1] if daily else {}
    t_sales = float(today_row.get("net_sales", 0))
    t_orders = int(today_row.get("orders", 0))
    t_spend = float(today_row.get("google_spend", 0)) + float(today_row.get("meta_spend", 0))

    # Active Google campaign
    g_active = [c for c in g_camps if c.get("status") == "ENABLED" or c.get("spend", 0) > 0]
    g_lines = []
    for c in sorted(g_active, key=lambda x: -float(x.get("spend", 0)))[:2]:
        sp = float(c.get("spend", 0))
        val = float(c.get("value", 0))
        r = (val / sp) if sp > 0 else 0.0
        g_lines.append(f"• <b>Google ({c['name']}):</b> {sp:.0f}€ → {val:.0f}€ ({r:.1f}x)")

    # Active Meta AdSets only
    m_active = [a for a in m_as if a.get("status") in ("ACTIVE", "IN_PROCESS")]
    m_lines = []
    for a in sorted(m_active, key=lambda x: -float(x.get("daily_budget", 0))):
        sp = float(a.get("spend", 0))
        val = float(a.get("value", 0))
        r = (val / sp) if sp > 0 else 0.0
        short = "M4 IG Followers" if "M4" in a["name"] else ("M2 Warm Closer" if "Retargeting" in a["name"] else ("M3 Advantage+" if "M3" in a["name"] else a["name"][:22]))
        m_lines.append(f"• <b>{short} ({a.get('daily_budget', 0):.1f}€/d):</b> {sp:.0f}€ → {val:.0f}€ ({r:.1f}x · {a.get('atc', 0)} ATC)")

    # Actionable alert ONLY if something actually needs attention
    alerts = []
    for ad in m_ads:
        sp = float(ad.get("spend", 0))
        conv = int(ad.get("conv", 0))
        if ad.get("status") == "ACTIVE" and sp >= 20.0 and conv == 0:
            alerts.append(f"⚠️ <b>Revisar:</b> {ad['name']} lleva {sp:.0f}€ sin compras.")
    if days_left > 0 and (meta_rem / days_left) < 6.0:
        alerts.append(f"⚠️ <b>Ritmo Meta:</b> quedan {meta_rem:.0f}€ de 200€ para {days_left} días ({meta_rem/days_left:.1f}€/día).")

    lines = [
        f"🏛 <b>Nahia Home · Cierre {now.day} {mes}</b>",
        f"💰 <b>Mes:</b> {net_sales:,.0f}€ ({orders} ped.) · <b>MER {mer:.2f}x</b> <i>(obj. 10x)</i>",
        f"💸 <b>Gasto:</b> {tot_spend:.0f}€ / 1.500€ <i>(Meta {m_spend:.0f}€/200€ · {days_left}d)</i>",
        f"📅 <b>Hoy:</b> {t_sales:.0f}€ ({t_orders} ped.) · gasto {t_spend:.1f}€",
        "",
        *g_lines,
        *m_lines,
    ]
    if alerts:
        lines.append("")
        lines.extend(alerts[:2])
    lines.append("")
    lines.append("🔗 <a href='https://josemiguelotaduy-ctrl.github.io/nahia-ads-test/'>Dashboard</a>")
    return "\n".join(lines)


def main():
    build_test_dashboard.main()
    env = build_test_dashboard.load_env()
    text = build_report()
    bot_token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = env.get("TELEGRAM_CHAT_ID", "").strip()
    if bot_token and chat_id:
        send_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = urllib.parse.urlencode({
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }).encode()
        req = urllib.request.Request(send_url, data=payload)
        resp = json.load(urllib.request.urlopen(req, timeout=20))
        print("Cloud Telegram sent:", resp.get("ok"))


if __name__ == "__main__":
    main()
