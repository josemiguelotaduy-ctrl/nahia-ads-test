from http.server import BaseHTTPRequestHandler
import calendar
import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data.json")
TZ = ZoneInfo("Europe/Madrid")


def send_reply(bot_token, chat_id, text):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": str(chat_id),
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    req = urllib.request.Request(url, data=payload)
    urllib.request.urlopen(req, timeout=15)


def meta_set_status(env, obj_id, status):
    url = f"https://graph.facebook.com/v21.0/{obj_id}"
    data = urllib.parse.urlencode({"access_token": env.get("META_ACCESS_TOKEN", ""), "status": status}).encode()
    req = urllib.request.Request(url, data=data)
    return json.load(urllib.request.urlopen(req, timeout=15))


def get_fresh_data():
    try:
        t_now = int(dt.datetime.now().timestamp())
        url = f"https://raw.githubusercontent.com/josemiguelotaduy-ctrl/nahia-ads-test/main/data.json?_t={t_now}"
        req = urllib.request.Request(url, headers={"User-Agent": "NahiaTelegramBot"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.load(resp)
    except Exception:
        pass
    if os.path.exists(DATA_PATH):
        try:
            with open(DATA_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def build_live_context(d):
    if not d:
        return "Sin datos sincronizados todavía."

    now = dt.datetime.now(TZ)
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    days_left = max(0, days_in_month - now.day)

    s = d.get("summary", {})
    m_as = d.get("meta_adsets", [])
    m_ads = d.get("meta_ads", [])
    g_c = d.get("google_campaigns", [])
    daily = d.get("daily", [])

    tot_spend = float(s.get("total_spend", 0))
    g_spend = float(s.get("google_spend", 0))
    m_spend = float(s.get("meta_spend", 0))
    net_sales = float(s.get("net_sales", 0))
    orders = int(s.get("orders", 0))
    mer = (net_sales / tot_spend) if tot_spend > 0 else 0.0
    rem = max(0.0, 1500.0 - tot_spend)
    meta_rem = max(0.0, 200.0 - m_spend)
    safe_pace = (meta_rem / days_left) if days_left > 0 else 0.0

    today_d = daily[-1] if daily else {}
    t_sales = float(today_d.get("net_sales", 0))
    t_orders = int(today_d.get("orders", 0))
    t_g = float(today_d.get("google_spend", 0))
    t_m = float(today_d.get("meta_spend", 0))

    as_lines = []
    for a in m_as:
        sp = float(a.get("spend", 0))
        val = float(a.get("value", 0))
        r = (val / sp) if sp > 0 else 0.0
        short_lbl = f"  • {a.get('name')} [{a.get('status')} · {a.get('daily_budget', 0):.2f}€/d]: {sp:.2f}€ | {a.get('clicks', 0)} clics | {a.get('atc', 0)} ATC | {a.get('conv', 0)} compras ({val:.2f}€, ROAS {r:.2f}x)"
        if a.get("status") in ("ACTIVE", "IN_PROCESS") or sp > 0:
            as_lines.append(short_lbl)

    ad_lines = []
    for ad in m_ads:
        sp = float(ad.get("spend", 0))
        val = float(ad.get("value", 0))
        r = (val / sp) if sp > 0 else 0.0
        if ad.get("status") in ("ACTIVE", "IN_PROCESS", "PENDING_REVIEW") or sp > 0:
            ad_lines.append(
                f"  • {ad.get('name')} ({ad.get('adset')}) [{ad.get('status')}]: {sp:.2f}€ | {ad.get('clicks', 0)} clics | {ad.get('atc', 0)} ATC | {ad.get('conv', 0)} compras ({val:.2f}€, ROAS {r:.2f}x)"
            )

    g_lines = []
    for c in g_c:
        sp = float(c.get("spend", 0))
        val = float(c.get("value", 0))
        r = (val / sp) if sp > 0 else 0.0
        if c.get("status") == "ENABLED" or sp > 0:
            g_lines.append(
                f"  • {c.get('name')} [{c.get('status')} · {c.get('daily_budget', 0):.2f}€/d]: {sp:.2f}€ | {c.get('clicks', 0)} clics | {c.get('conv', 0)} conv ({val:.2f}€, ROAS {r:.2f}x)"
            )

    last5 = daily[-5:] if daily else []
    daily_lines = [
        f"  • {x['d']}: ventas {x.get('net_sales', 0):.0f}€ ({x.get('orders', 0)} ped.) | Google {x.get('google_spend', 0):.1f}€ | Meta {x.get('meta_spend', 0):.1f}€"
        for x in last5
    ]

    return f"""ÚLTIMA ACTUALIZACIÓN: {d.get('generated', '')} (Hora Madrid)

RESUMEN MES ACTUAL:
- Gasto acumulado: {tot_spend:.2f}€ / 1.500,00€ (Google {g_spend:.2f}€ / 1.300€ + Meta {m_spend:.2f}€ / 200€). Quedan {meta_rem:.2f}€ en Meta para {days_left} días (ritmo máximo seguro Meta: {safe_pace:.2f}€/día).
- Ventas Shopify mes: {net_sales:.2f}€ ({orders} pedidos, ticket medio {(net_sales/orders if orders else 0):.2f}€).
- ROAS Global Tienda (MER): {mer:.2f}x (Objetivo estricto: 10.0x ROAS).

HOY ({today_d.get('d', '')}):
- Ventas: {t_sales:.2f}€ ({t_orders} pedidos) | Gasto parcial: {t_g + t_m:.2f}€ (Google {t_g:.2f}€ + Meta {t_m:.2f}€).

ÚLTIMOS 5 DÍAS:
{chr(10).join(daily_lines) or '  (sin datos)'}

GOOGLE ADS (Presupuesto usuario: 1.300€/mes ≈ 42€/día en Sales-Shopping-1):
{chr(10).join(g_lines) or '  (sin datos)'}

META ADS — CONJUNTOS (Presupuesto activo: 6,50€/día = M2 4,00€ + M4 2,50€; máx. 200€/mes):
{chr(10).join(as_lines) or '  (sin datos)'}

META ADS — ANUNCIOS INDIVIDUALES:
{chr(10).join(ad_lines) or '  (sin datos)'}

ESTRATEGIA ACTIVA ACTUAL (ENERO 2027):
- Techo mensual estricto: 1.500,00€/mes (Google 1.300€ + Meta máx. 200€; guardián cloud pausa Meta a 194€ o combinado a 1.480€).
- M2 Warm Closer (4,00€/d): 5 públicos calientes (875 compradores históricos Shopify, Web 180d, IG 365d, FB Page 365d, Compradores Pixel 180d) en ES/GB/BE/DK/GR/DE/SE/NL/CH/IT/FR/PT con Catálogo Dinámico (Ad_R1) + Hero Costa Nova.
- M4 IG Quality Followers (2,50€/d): Lookalike 1% compradores Shopify (excl. IG 90d) solo en Instagram con 3 fotos hero sin editar (Abeille, Costa Nova, Casa López) para seguidores de alta calidad.
- Estética Westwing: cero descuentos y cero menciones de envío en anuncios.
"""


def call_gemini(user_prompt, summary_ctx, key):
    now = dt.datetime.now(TZ)
    dias_sem = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    meses = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    fecha_str = f"{dias_sem[now.weekday()]}, {now.day} de {meses[now.month - 1]} de {now.year} ({now.strftime('%H:%M')} Madrid)"

    system_instruction = f"""Eres el director de performance marketing y socio analítico de Jose Miguel, fundador de Nahia Home (nahiahome.com).
HOY ES: {fecha_str}.

CÓMO RESPONDER (OBLIGATORIO):
- Responde en el mismo idioma que Jose Miguel (español o inglés).
- Directo al grano, sin saludos vacíos ni relleno. Máximo 3-6 frases o 3-4 puntos cortos con datos exactos.
- Usa SIEMPRE los datos en tiempo real de abajo. Nunca inventes números ni hables de campañas antiguas de noviembre como si estuvieran activas.
- Si te pide consejo u opinión, sé honesto, cuantitativo y enfocado en llegar a ROAS 10x sin pasar de 1.000€/mes.
- Formato HTML limpio compatible con Telegram (solo <b>, <i>, <code>; nunca markdown con **).

DATOS EN TIEMPO REAL:
{summary_ctx}
"""

    payload = {
        "contents": [{"parts": [{"text": f"{system_instruction}\n\nMensaje de Jose Miguel:\n{user_prompt}"}]}],
        "generationConfig": {"maxOutputTokens": 450, "temperature": 0.4},
    }
    for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.1-flash-lite"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=18) as res:
                data = json.load(res)
                reply = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                reply = re.sub(r"^```(?:html)?\s*", "", reply)
                reply = re.sub(r"\s*```$", "", reply)
                return reply
        except Exception:
            continue
    return "Error temporal conectando con Gemini. Revisa el dashboard: https://josemiguelotaduy-ctrl.github.io/nahia-ads-test/"


def handle_incoming_message(text, env):
    t = text.strip().lower()
    action_note = ""

    if any(w in t for w in ["actualiza", "actualizar", "refresh", "refresca", "refrescar"]):
        try:
            try:
                from api.cron_refresh import decrypt_github_token, dispatch_workflows
            except ImportError:
                from .cron_refresh import decrypt_github_token, dispatch_workflows
            gh_tok = decrypt_github_token(env)
            d_res = dispatch_workflows(gh_tok)
            action_note = f"Lanzada actualización en la nube de P&L y Ads Lab ({d_res}). Tarda ~60s en publicarse."
        except Exception as e:
            action_note = f"Error al lanzar actualización: {e}"

    elif any(w in t for w in ["pausa", "pausar", "para", "parar", "apaga", "apagar", "pause", "stop"]):
        if "todo" in t or "all" in t or "meta" in t:
            try:
                for mid in ["120253195692930646", "120252764624920646", "120252159334630646", "120252159334580646"]:
                    meta_set_status(env, mid, "PAUSED")
                action_note = "Pausadas las campañas de Meta (M4, M3, M2, M1)."
            except Exception as e:
                action_note = f"Error al pausar Meta: {e}"
        elif "m4" in t or "follower" in t or "seguidor" in t or "instagram" in t:
            try:
                meta_set_status(env, "120253195692930646", "PAUSED")
                action_note = "Pausada campaña M4 IG Quality Followers."
            except Exception as e:
                action_note = f"Error: {e}"
        elif "m3" in t or "advantage" in t:
            try:
                meta_set_status(env, "120252764624920646", "PAUSED")
                action_note = "Pausada campaña M3 Advantage+."
            except Exception as e:
                action_note = f"Error: {e}"
        elif "m2" in t or "retargeting" in t:
            try:
                meta_set_status(env, "120252159334630646", "PAUSED")
                action_note = "Pausada campaña M2 Warm Retargeting."
            except Exception as e:
                action_note = f"Error: {e}"

    elif any(w in t for w in ["activa", "activar", "enciende", "reanuda", "resume"]):
        if "m4" in t or "follower" in t or "seguidor" in t or "instagram" in t:
            try:
                meta_set_status(env, "120253195692930646", "ACTIVE")
                action_note = "Activada campaña M4 IG Quality Followers."
            except Exception as e:
                action_note = f"Error: {e}"
        elif "m3" in t or "advantage" in t:
            try:
                meta_set_status(env, "120252764624920646", "ACTIVE")
                action_note = "Activada campaña M3 Advantage+."
            except Exception as e:
                action_note = f"Error: {e}"
        elif "m2" in t or "retargeting" in t:
            try:
                meta_set_status(env, "120252159334630646", "ACTIVE")
                action_note = "Activada campaña M2 Warm Retargeting."
            except Exception as e:
                action_note = f"Error: {e}"

    data = get_fresh_data()
    summary_ctx = build_live_context(data)
    reply = call_gemini(text, summary_ctx, env.get("GEMINI_API_KEY", ""))
    if action_note:
        reply = f"{reply}\n\n⚡ <i>Acción ejecutada: {action_note}</i>"
    return reply


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Nahia Home Ads Telegram Webhook is active 24/7.".encode("utf-8"))

    def do_POST(self):
        try:
            content_len = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_len).decode("utf-8")
            update = json.loads(body)

            msg = update.get("message") or update.get("edited_message")
            if msg and "text" in msg:
                chat_id = str(msg["chat"]["id"])
                user_text = msg["text"]

                env = os.environ
                bot_token = env.get("TELEGRAM_BOT_TOKEN", "9162420006:AAEgSZmlbVU7KO_LoDdU6LYtN51GhWee_xY")
                allowed_chat = env.get("TELEGRAM_CHAT_ID", "1166601467")

                if chat_id == str(allowed_chat):
                    reply = handle_incoming_message(user_text, env)
                    send_reply(bot_token, chat_id, reply)

            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK")
        except Exception as e:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(f"Error handled: {e}".encode("utf-8"))
