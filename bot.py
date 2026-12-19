# -*- coding: utf-8 -*-
import telebot
import subprocess
import os
import zipfile
import tempfile
import shutil
from telebot import types


def make_colored_button(*args, **kwargs):
    """Create an inline button with Telegram's supported color style when available.

    Telegram supports button styles only for inline keyboard buttons on Bot API versions
    that implement the `style` field. Reply-keyboard buttons cannot be colored by bots.
    """
    label = str(kwargs.get("text", args[0] if args else "")).lower()
    action = str(kwargs.get("callback_data", "")).lower()
    combined = f"{label} {action}"
    style_override = kwargs.pop("style", None)
    danger_terms = (
        "delete", "remove", "ban", "block", "lock", "stop", "cancel",
        "reject", "deny", "clear", "reset", "terminate", "kick", "🗑", "🔴", "❌"
    )
    success_terms = (
        "start", "run", "upload", "add", "approve", "confirm", "verify",
        "join", "unlock", "enable", "save", "yes", "✅", "🟢", "➕"
    )
    if style_override in ("danger", "success", "primary"):
        style = style_override
    elif any(term in combined for term in danger_terms):
        style = "danger"
    elif any(term in combined for term in success_terms):
        style = "success"
    else:
        style = "primary"

    # Prefer the library's native support; fall back for older pyTelegramBotAPI versions.
    try:
        button = types.InlineKeyboardButton(*args, style=style, **kwargs)
    except TypeError:
        button = types.InlineKeyboardButton(*args, **kwargs)
        try:
            button.style = style
        except Exception:
            pass
    return button
import time
from datetime import datetime, timedelta
import logging
import psutil
import sqlite3
import json
import hashlib
import threading
import re
import sys
import atexit
import requests

# --- Flask Keep Alive ---
import socket as _socket
from flask import Flask
from threading import Thread

app = Flask('')

# Silence Werkzeug's startup/request logs
import logging as _logging
_logging.getLogger('werkzeug').setLevel(_logging.ERROR)

@app.route('/')
def home():
    return "I'm Astroneth Hosting"

def _is_port_free(port):
    """Return True if the port is available to bind."""
    with _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM) as s:
        s.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
        try:
            s.bind(('0.0.0.0', port))
            return True
        except OSError:
            return False

def run_flask():
    base_port = int(os.environ.get("PORT", 8080))
    candidates = [base_port] + [p for p in range(8081, 8096) if p != base_port]
    for port in candidates:
        if _is_port_free(port):
            try:
                logger.info(f"Flask Keep-Alive starting on port {port}")
                app.run(host='0.0.0.0', port=port, use_reloader=False)
                break
            except Exception as e:
                logger.warning(f"Flask: failed on port {port}: {e}")
        else:
            logger.warning(f"Flask: port {port} in use, skipping...")
    else:
        logger.warning("Flask Keep-Alive: no free port found. Bot will run without keep-alive.")

def keep_alive():
    t = Thread(target=run_flask)
    t.daemon = True
    t.start()
    logger.info("Flask Keep-Alive server started.")
# --- End Flask Keep Alive ---

# --- Configuration ---
TOKEN = ''.join(os.environ.get('BOT_TOKEN', '').split())  # strip accidental spaces/newlines
OWNER_ID = int(os.environ.get('OWNER_ID', '5742494294'))
ADMIN_ID = int(os.environ.get('ADMIN_ID', '5742494294'))
YOUR_USERNAME = os.environ.get('YOUR_USERNAME', '@Teadernoyon')
UPDATES_CHANNEL = os.environ.get('UPDATES_CHANNEL', '@Teadernoyon')

# Folder setup
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
IROTECH_DIR = os.path.join(BASE_DIR, 'inf')
UPLOAD_BOTS_DIR = os.path.join(IROTECH_DIR, 'upload_bots')
DATABASE_PATH = os.path.join(IROTECH_DIR, 'bot_data.db')
PENDING_ZIPS_DIR = os.path.join(IROTECH_DIR, 'pending_zips')  # persisted zip files awaiting approval

# File upload limits
FREE_USER_LIMIT = 1
SUBSCRIBED_USER_LIMIT = 15
ADMIN_LIMIT = float('inf')  # admins: unlimited
OWNER_LIMIT = float('inf')


os.makedirs(UPLOAD_BOTS_DIR, exist_ok=True)
os.makedirs(IROTECH_DIR, exist_ok=True)
os.makedirs(PENDING_ZIPS_DIR, exist_ok=True)

bot = telebot.TeleBot(TOKEN)

# --- Member-context shim -------------------------------------------------
# When an admin approves a file, run_script() used to receive the ADMIN's message,
# so every status/error went to the admin chat and the member never learned that
# the project did not start. UserCtx makes those messages go to the member instead.
import types as _pytypes
def UserCtx(user_id):
    m = _pytypes.SimpleNamespace()
    m.chat = _pytypes.SimpleNamespace(id=user_id, type='private')
    m.from_user = _pytypes.SimpleNamespace(id=user_id)
    m.message_id = None
    m._is_user_ctx = True
    return m

_orig_reply_to = bot.reply_to
def _safe_reply_to(message, text, *args, **kwargs):
    if getattr(message, '_is_user_ctx', False):
        kwargs.pop('reply_parameters', None); kwargs.pop('reply_to_message_id', None)
        return bot.send_message(message.chat.id, text, **kwargs)
    return _orig_reply_to(message, text, *args, **kwargs)
bot.reply_to = _safe_reply_to

# =====================================================================
# PREMIUM EMOJI LAYER  (every emoji in the bot is shown as a premium emoji)
# ---------------------------------------------------------------------
# * Message text / captions : emoji -> <tg-emoji emoji-id="..."> (auto, Markdown is converted to HTML)
# * Inline + reply buttons  : leading emoji -> icon_custom_emoji_id
# * Callback alerts / command-menu descriptions cannot hold custom emoji -> emoji removed there
# * If Telegram rejects a message, it is re-sent once in its original form (safety net)
# To change an emoji, just edit the ID in PREMIUM_EMOJI below.
# =====================================================================
import inspect as _inspect

PREMIUM_EMOJI = {
    # ---- News Emoji pack ----
    "👀": "5210956306952758910", "🙂": "5461117441612462242", "⚡": "5456140674028019486",
    "☄": "5224607267797606837", "🛍": "5229064374403998351", "⛔": "5260293700088511294",
    "🚫": "5240241223632954241", "❗": "5274099962655816924", "‼": "5440660757194744323",
    "⁉": "5314504236132747481", "❓": "5436113877181941026", "⚠": "5447644880824181073",
    "🌐": "5447410659077661506", "💬": "5443038326535759644", "💭": "5467538555158943525",
    "📊": "5231200819986047254", "🔼": "5449683594425410231", "🔽": "5447183459602669338",
    "🕯": "5451882707875276247", "📈": "5244837092042750681", "📉": "5246762912428603768",
    "✔": "5206607081334906820", "❌": "5210952531676504517", "🆒": "5222079954421818267",
    "🔔": "5458603043203327669", "🥸": "5391112412445288650", "🤡": "5269531045165816230",
    "🫦": "5395444514028529554", "📌": "5397782960512444700", "💵": "5409048419211682843",
    "💸": "5233326571099534068", "💱": "5402186569006210455", "▶": "5264919878082509254",
    "🔴": "5411225014148014586", "🟢": "5416081784641168838", "➡": "5416117059207572332",
    "🔥": "5424972470023104089", "💥": "5276032951342088188", "🎙": "5294339927318739359",
    "🎤": "5224736245665511429", "📣": "5424818078833715060", "🤫": "5431609822288033666",
    "👎": "5449875686837726134", "🗣": "5460795800101594035", "🔍": "5231012545799666522",
    "🛡": "5251203410396458957", "🔗": "5271604874419647061", "🖥": "5282843764451195532",
    "©": "5323442290708985472", "ℹ": "5334544901428229844", "👍": "5337080053119336309",
    "⏸": "5359543311897998264", "💯": "5341498088408234504", "🔄": "5375338737028841420",
    "🔝": "5415655814079723871", "🆕": "5382357040008021292", "🔜": "5440621591387980068",
    "📍": "5391032818111363540", "➕": "5397916757333654639", "💎": "5427168083074628963",
    "⭐": "5438496463044752972", "✨": "5325547803936572038", "👑": "5217822164362739968",
    "🗑": "5445267414562389170", "🔖": "5222444124698853913", "✉": "5253742260054409879",
    "🔒": "5296369303661067030", "😮": "5303479226882603449", "📎": "5305265301917549162",
    "⚙": "5341715473882955310", "🎮": "5361741454685256344", "🔈": "5388632425314140043",
    "⌛": "5386367538735104399", "⬇": "5406745015365943482", "☀": "5402477260982731644",
    "🌧": "5399913388845322366", "🌛": "5449569374065152798", "❄": "5449449325434266744",
    "🌈": "5409109841538994759", "💧": "5393512611968995988", "🗓": "5413879192267805083",
    "💡": "5422439311196834318", "🥇": "5440539497383087970", "🥈": "5447203607294265305",
    "🥉": "5453902265922376865", "🎵": "5463107823946717464", "🆓": "5406756500108501710",
    "✏": "5395444784611480792", "🚨": "5395695537687123235", "🏠": "5416041192905265756",
    "🚩": "5460755126761312667", "🎉": "5461151367559141950",
    # ---- from the other packs ----
    "✅": "6183877359976848723", "❤": "6183703336491947069", "🔸": "6183890347957949352",
    "🔹": "6183873670599939020", "😀": "6183683854520293119", "😎": "6147464060305676048",
    "🌟": "6147629438021408084", "💀": "6147902731085420231", "👇": "6147439566107186310",
    "💰": "6235459831302460476", "⬅": "6149981933343352012", "👉": "6149680070156886393",
    "🍎": "6149980571838736641", "♻": "6149841848690024966", "📥": "6149759252173954568",
    "🧭": "6147498063561761186", "🥳": "6237769162203076727", "🎁": "6242498410822244114",
    "🙏": "6237491767445296588", "👆": "6235622095166904824", "🤑": "6237742262822901946",
    "☠": "6237927637906364256", "🔫": "6238007481348397469", "🌹": "6235350382650859086",
    "🍾": "6235635353730946325", "🥂": "6235275083284223858", "🗿": "6235353887344170203",
    "⏩": "6235307467337635626", "↪": "6235234890980269200", "🔀": "6150173793827430886",
    # ---- no exact premium twin in your packs -> closest premium look-alike ----
    "🔙": "6149981933343352012",  # back arrow (⬅)
    "📦": "5406683434124859552",  # package -> shopping bag
    "👤": "5461117441612462242",  # user -> smiley
    "👥": "6147464060305676048",  # users -> cool face
    "📢": "5424818078833715060",  # loudspeaker -> megaphone
    "📁": "5305265301917549162", "📂": "5305265301917549162", "📄": "5305265301917549162",
    "🗜": "5305265301917549162",  # folders / files / zip -> paperclip
    "📋": "5222444124698853913", "🧾": "5222444124698853913", "📜": "5222444124698853913",
    "📛": "5222444124698853913", "📖": "5222444124698853913",  # lists / logs -> bookmark
    "💳": "5409048419211682843",  # card -> money
    "🛒": "5406683434124859552",  # cart -> shopping bag
    "📤": "5449683594425410231",  # upload -> up arrow
    "📲": "5447183459602669338",  # download -> down arrow
    "🆔": "5334544901428229844",  # id -> info
    "🎧": "5224736245665511429",  # support -> microphone
    "📞": "5294339927318739359",  # phone -> mic
    "🐍": "5282843764451195532", "🤖": "5282843764451195532", "💾": "5282843764451195532",  # tech -> computer
    "📝": "5395444784611480792", "✍": "5395444784611480792",  # writing -> pencil
    "🔓": "5296369303661067030",  # unlock -> lock
    "⚪": "5359543311897998264",  # white dot -> pause
    "🚀": "5415655814079723871",  # rocket -> top arrow
    "🏖": "5402477260982731644",  # beach -> sun
    "🏓": "5361741454685256344",  # ping pong -> game
    "🟨": "5420323339723881652", "🟡": "5420323339723881652", "🐛": "5420323339723881652",  # yellow/bug -> warning
    "🟠": "5424972470023104089",  # orange -> fire
    "🟣": "5427168083074628963",  # purple -> gem
    "✳": "5325547803936572038",   # sparkle
    "📅": "5413879192267805083",  # calendar
    "🔧": "5341715473882955310",  # wrench -> gear
    "🖼": "5409109841538994759",  # picture -> rainbow
    "🎨": "5409109841538994759",  # palette -> rainbow
    "🔘": "5411225014148014586",  # radio button -> dot
    "➖": "5406745015365943482",  # minus -> down arrow
    "👋": "5461117441612462242",  # wave -> smiley
    "🏃": "5456140674028019486",  # runner -> bolt
    "🚦": "5460755126761312667",  # traffic light -> flag
    "🔕": "5240241223632954241",  # muted bell -> prohibited
    "😕": "5303479226882603449",  # confused -> surprised
    "🔰": "5251203410396458957",  # beginner -> shield
    "📨": "5253742260054409879",  # incoming envelope -> envelope
    "🩷": "6183703336491947069",  # pink heart -> heart
    "🔁": "5375338737028841420",  # repeat -> refresh
    "🕒": "5386367538735104399", "⏰": "5386367538735104399", "⏱": "5386367538735104399",
    "⏳": "5386367538735104399",  # clocks -> hourglass
    "⏭": "6235307467337635626",  # next -> fast-forward
    "〽": "5325547803936572038",  # -> sparkle
    "→": "5416117059207572332", "↳": "5416117059207572332",  # arrows -> arrow
    "🔑": "5296369303661067030", "🔐": "5296369303661067030",  # keys -> lock
    "🛠": "5341715473882955310",  # tools -> gear
    "💼": "5406683434124859552",  # briefcase -> bag
    "⬆": "5449683594425410231",  # up -> up arrow
}

_PE_DEFAULTS = dict(PREMIUM_EMOJI)

def _pe_norm(s):
    return s.replace("\ufe0f", "").replace("\u200d", "")

_PE_KEYS = sorted(PREMIUM_EMOJI, key=len, reverse=True)
_PE_RE = re.compile("(" + "|".join(re.escape(k) for k in _PE_KEYS) + ")\ufe0f?")
# any emoji at all (used for unmapped emoji detection / stripping)
_ANY_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2460-\u24FF\u25A0-\u27BF\u2900-\u297F"
    "\u2B00-\u2BFF\u3030\u303D\u3297\u3299\u00A9\u00AE\u203C\u2049\u2122\u2139]"
    "[\ufe0f\u200d\U0001F3FB-\U0001F3FF]*")
_PE_UNMAPPED = set()

def _pe_id(em):
    return PREMIUM_EMOJI.get(_pe_norm(em))

def _pe_tag(m):
    em = m.group(0)
    eid = _pe_id(m.group(1))
    return '<tg-emoji emoji-id="%s">%s</tg-emoji>' % (eid, em) if eid else em

def _pe_html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def _pe_wrap(plain):
    """escape plain text for HTML and turn every emoji into a premium emoji tag"""
    esc = _pe_html_escape(plain)
    out = _PE_RE.sub(_pe_tag, esc)
    for m in _ANY_EMOJI_RE.finditer(_PE_RE.sub("", esc)):
        _PE_UNMAPPED.add(m.group(0))
    return out

_PE_PH_RE = re.compile(r"\{\{pe:(\d+)\}\}")


def _pe_md_to_html(text):
    """Telegram legacy 'Markdown' (*bold* _italic_ `code` ```pre``` [a](url)) -> HTML with premium emoji"""
    out, i, n = [], 0, len(text)
    buf = []

    def flush():
        if buf:
            out.append(_pe_wrap("".join(buf)))
            buf.clear()

    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n and text[i + 1] in "_*`[":
            buf.append(text[i + 1]); i += 2; continue
        if c == "{":
            ph = _PE_PH_RE.match(text, i)
            if ph:
                flush()
                out.append('<tg-emoji emoji-id="%s">💸</tg-emoji>' % ph.group(1))
                i = ph.end(); continue
        if text.startswith("```", i):
            j = text.find("```", i + 3)
            if j != -1:
                flush()
                body = text[i + 3:j]
                body = re.sub(r"^[A-Za-z0-9_+-]*\n", "", body, count=1) if "\n" in body else body
                out.append("<pre>%s</pre>" % _pe_html_escape(body.strip("\n")))
                i = j + 3; continue
        if c == "`":
            j = text.find("`", i + 1)
            if j != -1:
                flush()
                out.append("<code>%s</code>" % _pe_html_escape(text[i + 1:j]))
                i = j + 1; continue
        if c in "*_":
            j = text.find(c, i + 1)
            if j != -1 and j > i + 1:
                flush()
                tag = "b" if c == "*" else "i"
                out.append("<%s>%s</%s>" % (tag, _pe_wrap(text[i + 1:j]), tag))
                i = j + 1; continue
        if c == "[":
            m = re.match(r"\[([^\]]+)\]\(([^)\s]+)\)", text[i:])
            if m:
                flush()
                out.append('<a href="%s">%s</a>' % (m.group(2).replace('"', "&quot;").replace("&", "&amp;"), _pe_wrap(m.group(1))))
                i += m.end(); continue
        buf.append(c); i += 1
    flush()
    return "".join(out)

def _pe_html_passthrough(html):
    """text already in HTML: wrap emoji that sit outside tags / code / pre / existing tg-emoji"""
    parts = re.split(r"(<pre.*?</pre>|<code.*?</code>|<tg-emoji.*?</tg-emoji>|<[^>]+>)", html, flags=re.S)
    return "".join(p if (i % 2) else _PE_RE.sub(_pe_tag, p) for i, p in enumerate(parts))

def _pe_convert(text, parse_mode):
    """returns (new_text, new_parse_mode) or None when nothing needs converting"""
    if not isinstance(text, str) or not (_ANY_EMOJI_RE.search(text) or '{{pe:' in text):
        return None
    pm = (parse_mode or "").lower()
    if pm == "html":
        return _pe_html_passthrough(text), "HTML"
    if pm in ("markdown", ""):
        return (_pe_md_to_html(text) if pm else _pe_wrap(text)), "HTML"
    return None   # MarkdownV2 etc.: untouched

def _pe_strip(text):
    if not isinstance(text, str):
        return text
    return re.sub(r"\s{2,}", " ", _ANY_EMOJI_RE.sub("", text)).strip() or text

def _pe_retry_worthy(err):
    s = str(err).lower()
    return any(k in s for k in ("parse entities", "entity", "emoji", "tag", "can't parse", "unsupported start tag"))

def _pe_patch_method(name, text_arg, mode_arg="parse_mode"):
    orig = getattr(bot, name, None)
    if orig is None:
        return
    sig = _inspect.signature(orig)

    def wrapper(*args, **kwargs):
        try:
            ba = sig.bind(*args, **kwargs)
        except TypeError:
            return orig(*args, **kwargs)
        a = ba.arguments
        has_entities = a.get("entities") or a.get("caption_entities")
        conv = None if has_entities else _pe_convert(a.get(text_arg), a.get(mode_arg))
        if conv is None:
            return orig(*args, **kwargs)
        new = dict(a)
        new[text_arg], new[mode_arg] = conv
        try:
            return orig(**new)
        except telebot.apihelper.ApiTelegramException as e:
            if _pe_retry_worthy(e):
                logger.warning("Premium emoji send failed (%s) - re-sending original text: %s", name, e)
                fb = dict(a)
                if isinstance(fb.get(text_arg), str):
                    fb[text_arg] = _PE_PH_RE.sub("💸", fb[text_arg])
                return orig(**fb)
            raise

    setattr(bot, name, wrapper)

for _n, _t in (("send_message", "text"), ("edit_message_text", "text"), ("send_photo", "caption"),
               ("send_document", "caption"), ("send_video", "caption"), ("send_audio", "caption"),
               ("send_voice", "caption"), ("send_animation", "caption"), ("edit_message_caption", "caption")):
    _pe_patch_method(_n, _t)

# callback alerts cannot contain custom emoji -> drop emoji there
_orig_acq = bot.answer_callback_query
def _pe_answer_callback_query(callback_query_id, text=None, *a, **kw):
    return _orig_acq(callback_query_id, _pe_strip(text) if text else text, *a, **kw)
bot.answer_callback_query = _pe_answer_callback_query

# ---- buttons: leading emoji -> icon_custom_emoji_id --------------------------------
_PE_REPLY_BACK = {}   # stripped reply-button label -> original label (so old handlers keep matching)
_PE_LEAD_RE = re.compile("^(" + "|".join(re.escape(k) for k in _PE_KEYS) + ")\ufe0f?\\s*")

_BTN_OVERRIDES = {}   # button label -> premium emoji id, or "off" (admin changed / added / deleted it)

def _pe_split_label(text):
    """-> (label_text, icon_emoji_id).  Per-button admin settings win over the global emoji table."""
    text = text or ""
    m = _PE_LEAD_RE.match(text)
    rest = text[m.end():].strip() if m else text.strip()
    label = rest if rest else text
    ov = _BTN_OVERRIDES.get(label)
    if ov == "off":
        return label, None
    if ov:
        return label, ov
    if not m:
        return text, None
    return label, _pe_id(m.group(1))

_orig_ikb_init = types.InlineKeyboardButton.__init__
def _pe_ikb_init(self, text, *a, **kw):
    if not kw.get("icon_custom_emoji_id"):
        text, eid = _pe_split_label(text)
        if eid:
            kw["icon_custom_emoji_id"] = eid
    try:
        _orig_ikb_init(self, text, *a, **kw)
    except TypeError:
        kw.pop("icon_custom_emoji_id", None)
        _orig_ikb_init(self, text, *a, **kw)
types.InlineKeyboardButton.__init__ = _pe_ikb_init

_orig_kb_init = types.KeyboardButton.__init__
def _pe_kb_init(self, text, *a, **kw):
    original = text
    if not kw.get("icon_custom_emoji_id"):
        text, eid = _pe_split_label(text)
        if eid:
            kw["icon_custom_emoji_id"] = eid
        if text != original:
            _PE_REPLY_BACK[text] = original
    try:
        _orig_kb_init(self, text, *a, **kw)
    except TypeError:
        kw.pop("icon_custom_emoji_id", None)
        _orig_kb_init(self, original, *a, **kw)
types.KeyboardButton.__init__ = _pe_kb_init

# the user taps a reply button -> Telegram sends the stripped label -> restore the original label
_orig_pnm = bot.process_new_messages
def _pe_process_new_messages(new_messages):
    for _m in new_messages:
        _t = getattr(_m, "text", None)
        if _t in _PE_REPLY_BACK:
            _m.text = _PE_REPLY_BACK[_t]
    return _orig_pnm(new_messages)
bot.process_new_messages = _pe_process_new_messages

# command-menu descriptions cannot contain custom emoji
_orig_bc_init = types.BotCommand.__init__
def _pe_bc_init(self, command, description, *a, **kw):
    _orig_bc_init(self, command, _pe_strip(description), *a, **kw)
types.BotCommand.__init__ = _pe_bc_init
# ===== END PREMIUM EMOJI LAYER =====
BOT_START_TIME = time.time()

# --- Data structures ---
bot_scripts = {}
user_subscriptions = {}
user_files = {}
active_users = set()
admin_ids = {ADMIN_ID, OWNER_ID}
banned_users = set()
user_limits = {}
pending_zip_files = {}
pending_script_files = {}  # {user_id: {file_name: {'path', 'type', 'is_safe', 'security_msg', 'chat_id'}}}
pending_modules = {}         # {user_id: {module_name: package_name}}
# Holds in-progress upload state while asking user for project name / main file
# {user_id: {'file_content': bytes, 'file_name': str, 'file_ext': str, 'project_name': str|None}}
pending_file_uploads = {}
bot_locked = False

# Auto Hosting (admin switch): ON  -> members with an active plan are hosted instantly
#                                      (if the scan finds nothing dangerous), no approval needed.
#                              OFF -> every member upload waits for admin Approve (default).
AUTO_HOST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'inf', 'auto_host.json')
def _load_auto_host():
    try:
        with open(AUTO_HOST_FILE, 'r', encoding='utf-8') as _f:
            return bool(json.load(_f).get('enabled', False))
    except Exception:
        return False
def _save_auto_host(v):
    try:
        os.makedirs(os.path.dirname(AUTO_HOST_FILE), exist_ok=True)
        with open(AUTO_HOST_FILE, 'w', encoding='utf-8') as _f:
            json.dump({'enabled': bool(v)}, _f)
    except Exception as _e:
        logger.warning(f"could not save auto-host setting: {_e}")
auto_host_enabled = _load_auto_host()
force_join_channels = []  # list of channels users must join before using the bot

# --- Logging Setup ---
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Command Button Layouts ---
COMMAND_BUTTONS_LAYOUT_USER_SPEC = [
    ["📤 Upload File", "📂 Check Files"],
    ["🛒 Plans", "💰 Deposit"],
    ["👤 My Info", "🎧 Support"],
    ["🎁 Refer"],
]
# Admins get the same member keyboard + one "Admin Panel" button (everything else lives inside the panel)
ADMIN_COMMAND_BUTTONS_LAYOUT_USER_SPEC = COMMAND_BUTTONS_LAYOUT_USER_SPEC + [
    ["👑 Admin Panel"],
]

# ============================================================
# --- Database Setup ---
# ============================================================
def init_db():
    logger.info(f"Initializing database at: {DATABASE_PATH}")
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS subscriptions
                     (user_id INTEGER PRIMARY KEY, expiry TEXT)''')
        # New schema: project_name is the unique key per user, main_file is the entry point
        c.execute('''CREATE TABLE IF NOT EXISTS user_files
                     (user_id INTEGER, project_name TEXT, main_file TEXT, file_type TEXT,
                      PRIMARY KEY (user_id, project_name))''')
        # Migrate old schema: if main_file column is missing, add it and rename file_name → project_name
        try:
            c.execute('SELECT main_file FROM user_files LIMIT 1')
        except Exception:
            try:
                c.execute('ALTER TABLE user_files ADD COLUMN main_file TEXT')
                c.execute('UPDATE user_files SET main_file = file_name WHERE main_file IS NULL')
                conn.commit()
            except Exception as mig_e:
                logger.warning(f"Migration attempt: {mig_e}")
        c.execute('''CREATE TABLE IF NOT EXISTS active_users
                     (user_id INTEGER PRIMARY KEY, join_date TEXT, last_seen TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS admins
                     (user_id INTEGER PRIMARY KEY)''')
        c.execute('''CREATE TABLE IF NOT EXISTS banned_users
                     (user_id INTEGER PRIMARY KEY, reason TEXT, banned_by INTEGER, ban_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_limits
                     (user_id INTEGER PRIMARY KEY, file_limit INTEGER, set_by INTEGER, set_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS install_logs
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      module_name TEXT,
                      package_name TEXT,
                      status TEXT,
                      log TEXT,
                      install_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS settings
                     (key TEXT PRIMARY KEY, value TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS force_join_channels
                     (channel TEXT PRIMARY KEY, title TEXT, invite_link TEXT, added_by INTEGER, added_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS pending_scripts
                     (user_id INTEGER, project_name TEXT, file_path TEXT, file_type TEXT,
                      is_safe INTEGER, security_msg TEXT, chat_id INTEGER, main_file TEXT,
                      queued_at TEXT,
                      PRIMARY KEY (user_id, project_name))''')
        c.execute('''CREATE TABLE IF NOT EXISTS pending_zips
                     (user_id INTEGER, project_name TEXT, zip_path TEXT, file_name_zip TEXT,
                      main_file TEXT, patterns TEXT, queued_at TEXT,
                      PRIMARY KEY (user_id, project_name))''')
        # --- Wallet / Plans / Deposits ---
        c.execute('''CREATE TABLE IF NOT EXISTS plans
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price REAL, days INTEGER,
                      max_projects INTEGER, storage_mb INTEGER, photo_id TEXT,
                      active INTEGER DEFAULT 1, created_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_plans
                     (user_id INTEGER PRIMARY KEY, plan_id INTEGER, plan_name TEXT, expiry TEXT,
                      max_projects INTEGER, storage_mb INTEGER, notified INTEGER DEFAULT 0)''')
        c.execute('''CREATE TABLE IF NOT EXISTS wallets
                     (user_id INTEGER PRIMARY KEY, balance REAL DEFAULT 0)''')
        c.execute('''CREATE TABLE IF NOT EXISTS payment_methods
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, number TEXT, note TEXT,
                      active INTEGER DEFAULT 1, created_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS deposits
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, method_name TEXT,
                      method_number TEXT, amount REAL, trx_id TEXT, status TEXT DEFAULT 'pending',
                      reason TEXT, created_at TEXT, decided_by INTEGER, decided_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS plan_purchases
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, plan_name TEXT,
                      price REAL, days INTEGER, created_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS referrals
                     (referred_id INTEGER PRIMARY KEY, referrer_id INTEGER, created_at TEXT,
                      active INTEGER DEFAULT 0, activated_at TEXT, plans_bought INTEGER DEFAULT 0,
                      reward_paid REAL DEFAULT 0, commission_total REAL DEFAULT 0, deposited INTEGER DEFAULT 0)''')
        try: c.execute('ALTER TABLE referrals ADD COLUMN deposited INTEGER DEFAULT 0')
        except Exception: pass
        for _col, _typ in (('min_amount', 'REAL'), ('max_amount', 'REAL'), ('emoji_id', 'TEXT')):
            try: c.execute(f'ALTER TABLE payment_methods ADD COLUMN {_col} {_typ}')
            except Exception: pass
        c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (OWNER_ID,))
        if ADMIN_ID != OWNER_ID:
            c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (ADMIN_ID,))
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"❌ Database initialization error: {e}", exc_info=True)

def load_data():
    logger.info("Loading data from database...")
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute('SELECT user_id, expiry FROM subscriptions')
        for user_id, expiry in c.fetchall():
            try:
                user_subscriptions[user_id] = {'expiry': datetime.fromisoformat(expiry)}
            except ValueError:
                logger.warning(f"⚠️ Invalid expiry for user {user_id}: {expiry}. Skipping.")
        c.execute('SELECT user_id, project_name, main_file, file_type FROM user_files')
        for user_id, project_name, main_file, file_type in c.fetchall():
            if user_id not in user_files:
                user_files[user_id] = []
            user_files[user_id].append((project_name, main_file or project_name, file_type))
        c.execute('SELECT user_id FROM active_users')
        active_users.update(user_id for (user_id,) in c.fetchall())
        c.execute('SELECT user_id FROM admins')
        admin_ids.update(user_id for (user_id,) in c.fetchall())
        # Load banned users
        try:
            c.execute('SELECT user_id FROM banned_users')
            banned_users.update(user_id for (user_id,) in c.fetchall())
        except Exception: pass
        # Load user limits
        try:
            c.execute('SELECT user_id, file_limit FROM user_limits')
            for user_id, file_limit in c.fetchall():
                user_limits[user_id] = file_limit
        except Exception: pass
        # Load force join channels list
        try:
            global force_join_channels
            c.execute("SELECT channel, title, invite_link FROM force_join_channels")
            force_join_channels = [
                {'channel': row[0], 'title': row[1] or row[0], 'invite_link': row[2]}
                for row in c.fetchall()
            ]
            logger.info(f"Loaded {len(force_join_channels)} force-join channel(s).")
        except Exception: pass
        # Load pending script files
        try:
            import json as _json
            c.execute('SELECT user_id, project_name, file_path, file_type, is_safe, security_msg, chat_id, main_file FROM pending_scripts')
            for uid, pname, fpath, ftype, is_safe, sec_msg, chat_id, main_file in c.fetchall():
                if not os.path.exists(fpath):
                    logger.warning(f"Pending script file missing on disk, skipping: {fpath}")
                    continue
                if uid not in pending_script_files:
                    pending_script_files[uid] = {}
                pending_script_files[uid][pname] = {
                    'path': fpath, 'type': ftype, 'is_safe': bool(is_safe),
                    'security_msg': sec_msg or '', 'chat_id': chat_id,
                    'project_name': pname, 'main_file': main_file or pname,
                }
            logger.info(f"Loaded {sum(len(v) for v in pending_script_files.values())} pending script(s) from DB.")
        except Exception as e:
            logger.warning(f"Could not load pending_scripts: {e}")
        # Load pending zip files
        try:
            c.execute('SELECT user_id, project_name, zip_path, file_name_zip, main_file, patterns FROM pending_zips')
            for uid, pname, zip_path, fname_zip, main_file, patterns_json in c.fetchall():
                if not os.path.exists(zip_path):
                    logger.warning(f"Pending zip file missing on disk, skipping: {zip_path}")
                    continue
                with open(zip_path, 'rb') as zf:
                    file_content = zf.read()
                patterns = _json.loads(patterns_json) if patterns_json else []
                if uid not in pending_zip_files:
                    pending_zip_files[uid] = {}
                pending_zip_files[uid][pname] = {
                    'content': file_content, 'patterns': patterns,
                    'file_name_zip': fname_zip or f"{pname}.zip",
                    'project_name': pname, 'main_file': main_file,
                }
            logger.info(f"Loaded {sum(len(v) for v in pending_zip_files.values())} pending zip(s) from DB.")
        except Exception as e:
            logger.warning(f"Could not load pending_zips: {e}")
        conn.close()
        logger.info(f"Data loaded: {len(active_users)} users, {len(user_subscriptions)} subs, {len(admin_ids)} admins, {len(banned_users)} banned.")
    except Exception as e:
        logger.error(f"❌ Error loading data: {e}", exc_info=True)

# ============================================================
# --- Helper Functions ---
# ============================================================
def md_escape(text):
    """Escape special Markdown v1 characters in dynamic text before sending."""
    for ch in ['\\', '`', '*', '_', '[', ']', '(', ')', '~', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']:
        text = str(text).replace(ch, f'\\{ch}')
    return text

def get_user_folder(user_id, project_name=None):
    if project_name:
        user_folder = os.path.join(UPLOAD_BOTS_DIR, str(user_id), str(project_name))
    else:
        user_folder = os.path.join(UPLOAD_BOTS_DIR, str(user_id))
    os.makedirs(user_folder, exist_ok=True)
    return user_folder

def _limit_setting(key, default):
    try:
        row = _db('SELECT value FROM settings WHERE key = ?', (key,), 'one')
        if row and row[0] is not None:
            return max(0, int(float(row[0])))
    except Exception:
        pass
    return default

def get_user_file_limit(user_id):
    if user_id == OWNER_ID: return OWNER_LIMIT
    if user_id in admin_ids: return ADMIN_LIMIT
    if user_id in user_limits: return user_limits[user_id]
    _plan = get_active_plan(user_id)
    if _plan: return _plan['max_projects']
    if user_id in user_subscriptions and user_subscriptions[user_id]['expiry'] > datetime.now():
        return _limit_setting('premium_user_limit', SUBSCRIBED_USER_LIMIT)
    return _limit_setting('free_user_limit', FREE_USER_LIMIT)

def get_user_file_count(user_id):
    """Hosted projects + uploads waiting for approval (unique project names), so a member
    cannot queue more files than the plan allows."""
    names = {f[0] for f in user_files.get(user_id, [])}
    names |= set(pending_script_files.get(user_id, {}).keys())
    names |= set(pending_zip_files.get(user_id, {}).keys())
    return len(names)

def is_user_banned(user_id):
    return user_id in banned_users

# ============================================================
# --- Force Join Channel Helpers ---
# ============================================================
def add_force_join_channel_db(channel, title, invite_link, added_by):
    """Add a channel to the mandatory join list."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO force_join_channels (channel, title, invite_link, added_by, added_at) VALUES (?, ?, ?, ?, ?)",
                (channel, title, invite_link, added_by, datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            logger.error(f"Error adding force_join channel {channel}: {e}")
        finally:
            conn.close()

def remove_force_join_channel_db(channel):
    """Remove a specific channel from the mandatory join list."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            conn.execute("DELETE FROM force_join_channels WHERE channel = ?", (channel,))
            conn.commit()
        except Exception as e:
            logger.error(f"Error removing force_join channel {channel}: {e}")
        finally:
            conn.close()

def is_user_in_channel(user_id, channel):
    """Return True if user has joined the given channel."""
    try:
        member = bot.get_chat_member(channel, user_id)
        return member.status in ('member', 'administrator', 'creator')
    except Exception:
        return False

def check_force_join(message):
    """
    Check that the user has joined ALL mandatory channels.
    If any are missing, sends one message listing all unjoined channels with join buttons.
    Returns False if the user fails the check, True otherwise.
    Admins are always exempt.
    """
    if not force_join_channels:
        return True
    user_id = message.from_user.id
    if user_id == OWNER_ID:
        return True  # Only Owner is exempt; Admins must also join

    unjoined = [e for e in force_join_channels if not is_user_in_channel(user_id, e['channel'])]
    if not unjoined:
        return True

    markup = types.InlineKeyboardMarkup(row_width=1)
    for e in unjoined:
        url = e.get('invite_link') or (f"https://t.me/{e['channel'].lstrip('@')}" if e['channel'].startswith('@') else None)
        if url:
            markup.add(make_colored_button(f"📢 Join {e['title']}", url=url))
        else:
            markup.add(make_colored_button(f"📢 {e['title']} (contact admin for link)", callback_data='noop'))
    markup.add(make_colored_button("✅ I've Joined All", callback_data="check_joined"))

    if len(unjoined) == 1:
        text = (f"⚠️ *Access Restricted!*\n\n"
                f"You must join this channel to use this bot:\n"
                f"› *{unjoined[0]['title']}*\n\n"
                f"👇 Join and press *I've Joined All*:")
    else:
        ch_list = '\n'.join(f"› *{e['title']}*" for e in unjoined)
        text = (f"⚠️ *Access Restricted!*\n\n"
                f"You must join *all* of these channels to use this bot:\n\n"
                f"{ch_list}\n\n"
                f"👇 Join all and press *I've Joined All*:")

    bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=markup)
    return False

def is_bot_running(script_owner_id, project_name):
    script_key = f"{script_owner_id}_{project_name}"
    script_info = bot_scripts.get(script_key)
    if script_info and script_info.get('process'):
        try:
            proc = psutil.Process(script_info['process'].pid)
            is_running = proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
            if not is_running:
                if 'log_file' in script_info and hasattr(script_info['log_file'], 'close') and not script_info['log_file'].closed:
                    try: script_info['log_file'].close()
                    except Exception: pass
                if script_key in bot_scripts: del bot_scripts[script_key]
            return is_running
        except psutil.NoSuchProcess:
            if 'log_file' in script_info and hasattr(script_info['log_file'], 'close') and not script_info['log_file'].closed:
                try: script_info['log_file'].close()
                except Exception: pass
            if script_key in bot_scripts: del bot_scripts[script_key]
            return False
        except Exception as e:
            logger.error(f"Error checking process status for {script_key}: {e}")
            return False
    return False

def kill_process_tree(process_info):
    pid = None
    script_key = process_info.get('script_key', 'N/A')
    try:
        if 'log_file' in process_info and hasattr(process_info['log_file'], 'close') and not process_info['log_file'].closed:
            try: process_info['log_file'].close()
            except Exception as log_e: logger.error(f"Error closing log file for {script_key}: {log_e}")
        process = process_info.get('process')
        if process and hasattr(process, 'pid'):
            pid = process.pid
            if pid:
                try:
                    parent = psutil.Process(pid)
                    children = parent.children(recursive=True)
                    for child in children:
                        try: child.terminate()
                        except psutil.NoSuchProcess: pass
                        except Exception:
                            try: child.kill()
                            except Exception: pass
                    gone, alive = psutil.wait_procs(children, timeout=1)
                    for p in alive:
                        try: p.kill()
                        except Exception: pass
                    try:
                        parent.terminate()
                        try: parent.wait(timeout=1)
                        except psutil.TimeoutExpired: parent.kill()
                    except psutil.NoSuchProcess: pass
                    except Exception:
                        try: parent.kill()
                        except Exception: pass
                except psutil.NoSuchProcess: pass
    except Exception as e:
        logger.error(f"❌ Unexpected error killing process tree for PID {pid} ({script_key}): {e}", exc_info=True)

# ============================================================
# --- Security / Dangerous Pattern Detection ---
# ============================================================
# Each entry is (regex, score, label).
# A file gets flagged when its total score hits SECURITY_SCORE_THRESHOLD.
# Using a score system avoids false alarms from common harmless patterns.

SECURITY_SCORE_THRESHOLD = 10

# --- Critical: any single match auto-flags the file (score 10) ---
CRITICAL_PATTERNS = [
    (r'\bos\.system\s*\(',                              10, "os.system() shell execution"),
    (r'\bsubprocess\.(Popen|call|run|check_output|getoutput|getstatusoutput)\s*\(', 10, "subprocess shell execution"),
    (r'\beval\s*\(',                                    10, "eval() code execution"),
    (r'\bexec\s*\(',                                    10, "exec() code execution"),
    (r'\b__import__\s*\(',                              10, "dynamic __import__()"),
    (r'rm\s+-rf\s+[/~\.\*]',                            10, "destructive rm -rf"),
    (r'/bin/(sh|bash|zsh|dash)',                        10, "shell binary reference"),
    (r'nc\s+-[elp]',                                    10, "netcat flag (reverse shell)"),
    (r'\bnetcat\b',                                     10, "netcat usage"),
    (r'\bshellcode\b',                                  10, "shellcode reference"),
    (r'\bmetasploit\b',                                 10, "metasploit framework"),
    (r'\brootkit\b',                                    10, "rootkit reference"),
    (r'\bbackdoor\b',                                   10, "backdoor reference"),
    (r'/etc/shadow',                                    10, "shadow password file"),
    (r'/etc/passwd',                                    10, "passwd file access"),
    (r'\bid_rsa\b',                                     10, "SSH private key"),
    (r'\bauthorized_keys\b',                            10, "SSH authorized_keys"),
    (r'\bdd\s+(if=/dev/(zero|random)|of=/dev/sda)',     10, "disk destruction"),
    (r'wget\s+.*\|\s*(bash|sh)',                        10, "remote code exec via wget"),
    (r'curl\s+.*\|\s*(bash|sh)',                        10, "remote code exec via curl"),
    (r'\bos\.(remove|unlink)\s*\(',                     10, "file deletion via os"),
    (r'\bos\.(popen|fork|execv|execvp|spawnl)\s*\(',    10, "os process spawning"),
    (r'shutil\.rmtree\s*\(',                            10, "recursive directory removal"),
    (r'\bwin32api\b|\bwin32com\b|\bwin32process\b',     10, "Windows API abuse"),
    (r'\bGetAsyncKeyState\b|\bSetWindowsHookEx\b',      10, "Windows keystroke hook"),
]

# --- Obfuscation: techniques used to hide malicious code (score 8) ---
OBFUSCATION_PATTERNS = [
    (r'base64\.b64decode',   8, "base64 decode (obfuscation)"),
    (r'(?<!re\.)(?<!pattern\.)(?<!\.)(?<![a-zA-Z_]re)\bcompile\s*\(', 8, "dynamic compile() call"),
    (r'marshal\.loads',      8, "marshal deserialization"),
    (r'zlib\.decompress',    8, "zlib decompression (obfuscation)"),
]

# --- High-risk: dangerous libraries or techniques (score 5) ---
HIGH_RISK_PATTERNS = [
    (r'\bparamiko\b',                   5, "SSH/SFTP library"),
    (r'\bnmap\b',                       5, "network scanner"),
    (r'\bscapy\b',                      5, "packet manipulation"),
    (r'\bpynput\b',                     5, "keylogger library"),
    (r'\bpyautogui\b',                  5, "screen automation/capture"),
    (r'\bpyscreenshot\b|\bImageGrab\b', 5, "screen capture"),
    (r'\bptrace\b',                     5, "process tracing (anti-debug)"),
    (r'\bmmap\b',                       5, "memory mapping"),
    (r'VirtualAlloc|VirtualProtect|HeapAlloc', 5, "memory manipulation"),
    (r'\bimportlib\b',                  5, "dynamic module loading"),
    (r'\bpickle\.loads\b',              5, "unsafe pickle deserialization"),
    (r'\bcPickle\b',                    5, "unsafe cPickle"),
    (r'\bftplib\b',                     5, "FTP library"),
    (r'nc\s+.*\s+-[0-9]',              5, "netcat connection"),
    (r'\bschtasks\b|\btaskkill\b',      5, "Windows task manipulation"),
    (r'\bchattr\b',                     5, "file attribute manipulation"),
]

# --- Medium-risk: can appear in legit bots too, depends on context (score 2) ---
MEDIUM_RISK_PATTERNS = [
    (r'\bsocket\.socket\s*\(',  2, "raw socket creation"),
    (r'\bos\.environ\b',        2, "environment variable access"),
    (r'\.ssh/',                 2, "SSH directory reference"),
    (r'\bgetpass\b',            2, "password input"),
    (r'\bcrontab\b',            2, "crontab manipulation"),
    (r'\bsystemctl\b',          2, "systemctl service control"),
    (r'chmod\s+777|chmod\s+\+x',2, "permissive chmod"),
    (r'\bwhoami\b',             2, "system identity query"),
    (r'/proc/',                 2, "procfs access"),
    (r'\bsudo\b',               2, "sudo privilege escalation"),
    (r'\busermod\b|\badduser\b|\bdeluser\b', 2, "user account manipulation"),
]

# Flat list of all patterns for ZIP scan backward compatibility
DANGEROUS_PATTERNS = (
    [p for p, _, _ in CRITICAL_PATTERNS] +
    [p for p, _, _ in OBFUSCATION_PATTERNS] +
    [p for p, _, _ in HIGH_RISK_PATTERNS] +
    [p for p, _, _ in MEDIUM_RISK_PATTERNS]
)


# All pattern tiers merged for scored scanning
_ALL_SCORED_PATTERNS = CRITICAL_PATTERNS + OBFUSCATION_PATTERNS + HIGH_RISK_PATTERNS + MEDIUM_RISK_PATTERNS

def scan_code_security(content):
    """
    Scored security scan on raw code content.
    Returns (matched_labels: list[str], total_score: int).
    A score >= SECURITY_SCORE_THRESHOLD means the file is dangerous.
    Using scores prevents common-but-harmless patterns (open, requests, threading)
    from causing false positives, while critical patterns auto-trigger on their own.
    """
    matched_labels = []
    total_score = 0
    seen_patterns = set()
    for pattern, score, label in _ALL_SCORED_PATTERNS:
        if pattern in seen_patterns:
            continue
        if re.search(pattern, content, re.IGNORECASE):
            seen_patterns.add(pattern)
            matched_labels.append(label)
            total_score += score
    return matched_labels, total_score

def check_code_security(file_path, file_type='py'):
    """
    Scan a script file for dangerous patterns using scored detection.
    Returns (is_safe: bool, message: str).
    """
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        labels, score = scan_code_security(content)
        if score >= SECURITY_SCORE_THRESHOLD:
            logger.warning(f"🚨 Security score {score} in {file_path}: {labels[:5]}")
            return False, f"⚠️ Risk score: {score}/10 — Detected: {', '.join(labels[:3])}"
        return True, "✅ Code passed security scan"
    except Exception as e:
        logger.error(f"Error in security check: {e}")
        return False, f"Security check error: {str(e)}"

def scan_zip_file(zip_path):
    """
    Deep scan all .py/.js files inside a ZIP for dangerous patterns.
    Returns list of (filename, matched_labels, score) for any risky files.
    """
    findings = []
    try:
        with zipfile.ZipFile(zip_path, 'r') as z:
            for file in z.namelist():
                if file.endswith(('.py', '.js')):
                    try:
                        content = z.read(file).decode('utf-8', errors='ignore')
                    except Exception:
                        continue
                    labels, score = scan_code_security(content)
                    if score >= SECURITY_SCORE_THRESHOLD:
                        findings.append((file, labels, score))
    except Exception as e:
        logger.error(f"Error in ZIP deep scan: {e}")
    return findings

def scan_zip_security(zip_path):
    """
    Scan ZIP contents using the scored security system.
    Returns (is_safe: bool, message: str).
    """
    try:
        findings = scan_zip_file(zip_path)
        if findings:
            first_file, labels, score = findings[0]
            return False, (f"⚠️ '{first_file}' — Risk score: {score} — "
                           f"Detected: {', '.join(labels[:3])}")
        return True, "✅ Archive passed security scan"
    except Exception as e:
        return False, f"Error scanning archive: {str(e)}"

# ============================================================
# --- Sandboxed Environment for User Scripts ---
# ============================================================
# User scripts run in a clean, isolated environment.
# get_clean_env() returns a minimal env with no host secrets passed through.

_SECRET_ENV_KEYS = ('BOT_TOKEN', 'FIREBASE_KEY_JSON', 'OWNER_ID', 'ADMIN_ID', 'PORT')

def get_clean_env():
    env = {k: v for k, v in os.environ.items() if k not in _SECRET_ENV_KEYS}
    env["HOME"] = os.environ.get("HOME", "/data/data/com.termux/files/home")
    env["LANG"] = "en_US.UTF-8"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env

# ============================================================
# --- Manual Module Installation System ---
# ============================================================
TELEGRAM_MODULES = {
    # Main Bot Frameworks (verified on PyPI)
    'telebot': 'pyTelegramBotAPI',
    'telegram': 'python-telegram-bot',
    'python_telegram_bot': 'python-telegram-bot',
    'aiogram': 'aiogram',
    'pyrogram': 'pyrogram',
    'telethon': 'telethon',
    'telethon.sync': 'telethon',
    'from telethon.sync import telegramclient': 'telethon',

    # Additional verified libraries
    'telepot': 'telepot',
    'tgcrypto': 'tgcrypto',
    'telegram_upload': 'telegram-upload',
    'telegram_send': 'telegram-send',

    # MTProto & Low-Level
    'tl': 'telethon',

    # Common non-telegram packages (verified on PyPI)
    'bs4': 'beautifulsoup4',
    'requests': 'requests',
    'pillow': 'Pillow',
    'PIL': 'Pillow',
    'cv2': 'opencv-python',
    'yaml': 'PyYAML',
    'dotenv': 'python-dotenv',
    'dateutil': 'python-dateutil',
    'pandas': 'pandas',
    'numpy': 'numpy',
    'flask': 'Flask',
    'django': 'Django',
    'sqlalchemy': 'SQLAlchemy',
    'aiohttp': 'aiohttp',
    'httpx': 'httpx',
    'psutil': 'psutil',
    'pymongo': 'pymongo',
    'redis': 'redis',
    'celery': 'celery',
    'pydantic': 'pydantic',
    'fastapi': 'fastapi',
    'uvicorn': 'uvicorn',
    'cryptography': 'cryptography',
    'paramiko': 'paramiko',
    'qrcode': 'qrcode',
    'barcode': 'python-barcode',
    'schedule': 'schedule',
    'apscheduler': 'APScheduler',
    'pytz': 'pytz',
    'motor': 'motor',
    'aiosqlite': 'aiosqlite',

    # Core modules — skip installation
    'asyncio': None,
    'json': None,
    'datetime': None,
    'os': None,
    'sys': None,
    're': None,
    'time': None,
    'math': None,
    'random': None,
    'logging': None,
    'threading': None,
    'subprocess': None,
    'zipfile': None,
    'tempfile': None,
    'shutil': None,
    'sqlite3': None,
    'atexit': None,
    'pathlib': None,
    'collections': None,
    'itertools': None,
    'functools': None,
    'typing': None,
    'abc': None,
    'copy': None,
    'io': None,
    'struct': None,
    'hashlib': None,
    'hmac': None,
    'base64': None,
    'urllib': None,
    'http': None,
    'socket': None,
    'ssl': None,
    'uuid': None,
    'enum': None,
    'dataclasses': None,
    'contextlib': None,
    'traceback': None,
    'inspect': None,
    'gc': None,
    'weakref': None,
    'signal': None,
    'platform': None,
    'glob': None,
    'fnmatch': None,
    'stat': None,
    'pickle': None,
    'csv': None,
    'configparser': None,
    'argparse': None,
    'string': None,
    'textwrap': None,
    'unicodedata': None,
    'html': None,
    'xml': None,
}

def save_install_log(user_id, module_name, package_name, status, log):
    """Save installation log to database."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            install_date = datetime.now().isoformat()
            c.execute('INSERT INTO install_logs (user_id, module_name, package_name, status, log, install_date) VALUES (?, ?, ?, ?, ?, ?)',
                      (user_id, module_name, package_name, status, log, install_date))
            conn.commit()
        except Exception as e:
            logger.error(f"❌ Error saving install log: {e}")
        finally:
            conn.close()

def attempt_install_pip(module_name, message, manual_request=False):
    """Install a Python package via pip."""
    package_name = TELEGRAM_MODULES.get(module_name.lower(), module_name)
    if package_name is None:
        bot.reply_to(message, f"ℹ️ `{module_name}` is a core Python module — no installation needed.", parse_mode='Markdown')
        return False, "Core module"
    try:
        prefix = "🔄 Manual install" if manual_request else "🐍 Auto-installing"
        bot.reply_to(message, f"{prefix}: `{module_name}` → `{package_name}`...", parse_mode='Markdown')
        result = subprocess.run([sys.executable, '-m', 'pip', 'install', package_name],
                                capture_output=True, text=True, check=False, encoding='utf-8', errors='ignore')
        if result.returncode == 0:
            log_msg = f"Installed {package_name}.\n{result.stdout}"
            bot.reply_to(message, f"✅ `{package_name}` installed successfully!", parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, package_name, "success", log_msg)
            return True, log_msg
        else:
            err = (result.stderr or result.stdout)[:3000]
            error_msg = f"❌ Failed to install `{package_name}`.\n```\n{err}\n```"
            bot.reply_to(message, error_msg, parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, package_name, "failed", error_msg)
            return False, error_msg
    except Exception as e:
        error_msg = f"❌ Error: {str(e)}"
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, package_name, "error", error_msg)
        return False, error_msg

def attempt_install_npm(module_name, user_folder, message, manual_request=False):
    """Install a Node.js package via npm."""
    try:
        prefix = "🔄 Manual install" if manual_request else "🟠 Auto-installing"
        bot.reply_to(message, f"{prefix} Node package: `{module_name}`...", parse_mode='Markdown')
        result = subprocess.run(['npm', 'install', module_name], capture_output=True, text=True,
                                check=False, cwd=user_folder, encoding='utf-8', errors='ignore')
        if result.returncode == 0:
            log_msg = f"Installed {module_name}.\n{result.stdout}"
            bot.reply_to(message, f"✅ Node package `{module_name}` installed!", parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, module_name, "success", log_msg)
            return True, log_msg
        else:
            err = (result.stderr or result.stdout)[:3000]
            error_msg = f"❌ Failed to install `{module_name}`.\n```\n{err}\n```"
            bot.reply_to(message, error_msg, parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, module_name, "failed", error_msg)
            return False, error_msg
    except FileNotFoundError:
        error_msg = "❌ `npm` not found. Make sure Node.js is installed."
        bot.reply_to(message, error_msg, parse_mode='Markdown')
        save_install_log(message.from_user.id, module_name, module_name, "error", error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f"❌ Error: {str(e)}"
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, module_name, "error", error_msg)
        return False, error_msg

# ============================================================
# --- Dependency Auto-Install Helpers ---
# ============================================================

# ── Dependency-install helpers ────────────────────────────────────────────────

def _dep_file_hash(file_path):
    """SHA-256 hex digest of a file."""
    import hashlib
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()
def _dep_marker_path(user_folder, marker_name):
    """
    Return a path for a hash-marker file stored under the project folder.
    """
    import hashlib

    folder_key = hashlib.sha256(user_folder.encode()).hexdigest()[:16]
    marker_dir = os.path.join(user_folder, ".deps_cache", folder_key)
    os.makedirs(marker_dir, exist_ok=True)

    return os.path.join(marker_dir, marker_name)

def _dep_read_marker(marker_path):
    try:
        with open(marker_path, 'r') as f:
            return f.read().strip()
    except Exception:
        return None

def _dep_write_marker(marker_path, hash_value):
    try:
        with open(marker_path, 'w') as f:
            f.write(hash_value)
    except Exception as e:
        logger.warning(f"Could not write dep marker {marker_path}: {e}")

# ──────────────────────────────────────────────────────────────────────────────

def install_requirements_if_present(user_folder, user_id, message_obj):
    """
    Install packages from requirements.txt if present.

    Skips installation when requirements.txt is unchanged since the last
    successful install in this server session (hash stored in /tmp).
    On server restart /tmp is wiped, so deps are always installed fresh once.
    Returns True on success or when no requirements.txt exists, False on error.
    """
    req_path = os.path.join(user_folder, 'requirements.txt')
    if not os.path.exists(req_path):
        return True

    current_hash = _dep_file_hash(req_path)
    marker_path  = _dep_marker_path(user_folder, 'pip_deps_hash')
    if _dep_read_marker(marker_path) == current_hash:
        logger.info(f"pip deps unchanged for user {user_id} – skipping install.")
        return True

    try:
        bot.reply_to(message_obj,
            "🔄 Installing dependencies from `requirements.txt`...",
            parse_mode='Markdown')
        result = subprocess.run(
            [sys.executable, '-m', 'pip', 'install', '-r', req_path],
            capture_output=True, text=True, check=False,
            encoding='utf-8', errors='ignore', env=get_clean_env()
        )
        if result.returncode == 0:
            _dep_write_marker(marker_path, current_hash)
            bot.reply_to(message_obj,
                "✅ Dependencies from `requirements.txt` installed successfully.",
                parse_mode='Markdown')
            return True
        else:
            err = (result.stderr or result.stdout)[:1500]
            bot.reply_to(message_obj,
                f"❌ Failed to install `requirements.txt` dependencies:\n```\n{err}\n```",
                parse_mode='Markdown')
            return False
    except Exception as e:
        logger.error(f"install_requirements_if_present error for {user_id}: {e}")
        bot.reply_to(message_obj,
            f"❌ Error installing `requirements.txt` dependencies: {e}",
            parse_mode='Markdown')
        return False


def install_package_json_if_present(user_folder, user_id, message_obj):
    """
    Run npm install if package.json is present.

    Skips installation when package.json is unchanged since the last
    successful install in this server session (hash stored in /tmp).
    On server restart /tmp is wiped, so deps are always installed fresh once.
    Returns True on success or when no package.json exists, False on error.
    """
    pkg_path = os.path.join(user_folder, 'package.json')
    if not os.path.exists(pkg_path):
        return True

    current_hash = _dep_file_hash(pkg_path)
    marker_path  = _dep_marker_path(user_folder, 'npm_deps_hash')
    if _dep_read_marker(marker_path) == current_hash:
        logger.info(f"npm deps unchanged for user {user_id} – skipping install.")
        return True

    try:
        bot.reply_to(message_obj,
            "🔄 Installing Node.js dependencies from `package.json`...",
            parse_mode='Markdown')
        result = subprocess.run(
            ['npm', 'install'],
            capture_output=True, text=True, check=False,
            cwd=user_folder, encoding='utf-8', errors='ignore', env=get_clean_env()
        )
        if result.returncode == 0:
            _dep_write_marker(marker_path, current_hash)
            bot.reply_to(message_obj,
                "✅ Node.js dependencies installed successfully.",
                parse_mode='Markdown')
            return True
        else:
            err = (result.stderr or result.stdout)[:1500]
            bot.reply_to(message_obj,
                f"❌ Failed to install Node.js dependencies:\n```\n{err}\n```",
                parse_mode='Markdown')
            return False
    except FileNotFoundError:
        bot.reply_to(message_obj,
            "❌ `npm` not found. Install Node.js on the server.", parse_mode='Markdown')
        return False
    except Exception as e:
        logger.error(f"install_package_json_if_present error for {user_id}: {e}")
        bot.reply_to(message_obj,
            f"❌ Error installing Node.js dependencies: {e}", parse_mode='Markdown')
        return False


def auto_install_py_imports(script_path, user_folder, user_id, message_obj):
    """
    Scan a single .py file for top-level import statements and proactively install
    any third-party packages that are not yet importable.
    Also writes a requirements.txt with ALL detected third-party packages so that
    deps are automatically reinstalled on server restart (via install_requirements_if_present).
    """
    try:
        with open(script_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
    except Exception:
        return

    import_names = set()
    for m in re.finditer(r'^\s*import\s+([\w\.]+)', content, re.MULTILINE):
        import_names.add(m.group(1).split('.')[0])
    for m in re.finditer(r'^\s*from\s+([\w\.]+)\s+import', content, re.MULTILINE):
        name = m.group(1).split('.')[0]
        if name not in ('__future__',):
            import_names.add(name)

    all_packages = []  # all detected packages for requirements.txt
    to_install = []    # only packages not yet installed
    for mod in import_names:
        # TELEGRAM_MODULES maps module name to package; None means it's stdlib
        if mod in TELEGRAM_MODULES:
            if TELEGRAM_MODULES[mod] is None:
                continue  # stdlib, skip
            pkg = TELEGRAM_MODULES[mod]
        else:
            pkg = mod  # best-effort: use the import name as package name
        if not pkg:
            continue
        if pkg not in all_packages:
            all_packages.append(pkg)
        # Try importing — only add to install queue if it fails
        try:
            __import__(mod)
        except ImportError:
            if pkg not in to_install:
                to_install.append(pkg)
        except Exception:
            pass  # not an ImportError (e.g. SyntaxError inside module) — skip

    # --- Persist requirements.txt so dependencies reinstall automatically ---
    # We write ALL detected third-party packages (not just missing ones), because on a
    # fresh deployment even "already installed" packages won't be present.
    if all_packages:
        req_path = os.path.join(user_folder, 'requirements.txt')
        try:
            existing = set()
            if os.path.exists(req_path):
                with open(req_path, 'r', encoding='utf-8') as f:
                    existing = {line.strip() for line in f if line.strip()}
            merged = sorted(existing | set(all_packages))
            with open(req_path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(merged) + '\n')
            logger.info(f"requirements.txt written for user {user_id} in {user_folder}: {merged}")
        except Exception as e:
            logger.warning(f"Could not write requirements.txt for user {user_id}: {e}")

    if not to_install:
        return

    bot.reply_to(message_obj,
        f"📦 *Auto-installing missing packages:* `{', '.join(to_install)}`...",
        parse_mode='Markdown')
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'pip', 'install'] + to_install,
            capture_output=True, text=True, check=False,
            encoding='utf-8', errors='ignore', env=get_clean_env()
        )
        if result.returncode == 0:
            bot.reply_to(message_obj,
                f"✅ Auto-installed: `{', '.join(to_install)}`",
                parse_mode='Markdown')
        else:
            err = (result.stderr or result.stdout)[:1000]
            bot.reply_to(message_obj,
                f"⚠️ Some packages may not have installed:\n```\n{err}\n```",
                parse_mode='Markdown')
    except Exception as e:
        logger.error(f"auto_install_py_imports error for {user_id}: {e}")


def auto_install_js_requires(script_path, user_folder, user_id, message_obj):
    """
    Scan a single .js file for require() calls and install any missing npm packages.
    Used when a user uploads a single .js file (no package.json present).
    Also writes/updates a package.json with ALL detected packages BEFORE running
    npm install, so that deps are automatically reinstalled on server restart
    (via install_package_json_if_present).
    Skips built-in Node.js core modules and relative paths.
    """
    import json as _json

    # Node.js built-in core modules — no npm install needed
    NODE_BUILTINS = {
        # Filesystem & I/O
        'fs': None,
        'path': None,
        'readline': None,
        'stream': None,
        'string_decoder': None,
        'tty': None,
        'buffer': None,

        # Networking
        'http': None,
        'http2': None,
        'https': None,
        'net': None,
        'dgram': None,
        'dns': None,
        'tls': None,
        'url': None,
        'querystring': None,
        'punycode': None,

        # Process & System
        'process': None,
        'os': None,
        'child_process': None,
        'cluster': None,
        'worker_threads': None,
        'timers': None,
        'perf_hooks': None,
        'trace_events': None,
        'sys': None,
        'signal': None,

        # Crypto & Security
        'crypto': None,

        # Utilities
        'util': None,
        'assert': None,
        'events': None,
        'module': None,
        'repl': None,
        'vm': None,
        'v8': None,
        'domain': None,
        'console': None,
        'constants': None,
        'zlib': None,
    }
    try:
        with open(script_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
    except Exception:
        return

    requires = set()
    for m in re.finditer(r'''require\s*\(\s*['"](@?[^'"./][^'"]*)['"]\s*\)''', content):
        raw = m.group(1)
        # Scoped packages: @scope/name → keep as-is; others: take first path segment
        if raw.startswith('@'):
            parts = raw.split('/')
            pkg = '/'.join(parts[:2]) if len(parts) >= 2 else parts[0]
        else:
            pkg = raw.split('/')[0]
        if pkg not in NODE_BUILTINS:
            requires.add(pkg)

    if not requires:
        return

    # --- Persist package.json with ALL detected packages BEFORE npm install ---
    # This ensures install_package_json_if_present can reinstall on server restart,
    # even for single-file projects that didn't originally have a package.json.
    pkg_json_path = os.path.join(user_folder, 'package.json')
    try:
        if os.path.exists(pkg_json_path):
            with open(pkg_json_path, 'r', encoding='utf-8') as f:
                pkg_data = _json.load(f)
        else:
            pkg_data = {
                "name": re.sub(r'[^\w\-]', '_', os.path.basename(user_folder))[:40],
                "version": "1.0.0",
                "description": "Auto-generated by Astroneth Hosting",
                "dependencies": {}
            }
        deps = pkg_data.setdefault('dependencies', {})
        for pkg in requires:
            if pkg not in deps:
                deps[pkg] = "*"
        with open(pkg_json_path, 'w', encoding='utf-8') as f:
            _json.dump(pkg_data, f, indent=2)
        logger.info(f"package.json written for user {user_id} in {user_folder}: {list(requires)}")
    except Exception as e:
        logger.warning(f"Could not write package.json for user {user_id}: {e}")

    # Only attempt to install packages that are not already resolvable
    to_install = []
    for pkg in requires:
        check = subprocess.run(
            ['node', '-e', f'require("{pkg}")'],
            capture_output=True, cwd=user_folder, env=get_clean_env()
        )
        if check.returncode != 0:
            to_install.append(pkg)

    if not to_install:
        return

    bot.reply_to(message_obj,
        f"📦 *Auto-installing npm packages:* `{', '.join(to_install)}`...",
        parse_mode='Markdown')
    try:
        result = subprocess.run(
            ['npm', 'install'] + to_install,
            capture_output=True, text=True, check=False,
            cwd=user_folder, encoding='utf-8', errors='ignore', env=get_clean_env()
        )
        if result.returncode == 0:
            bot.reply_to(message_obj,
                f"✅ Auto-installed npm: `{', '.join(to_install)}`",
                parse_mode='Markdown')
        else:
            err = (result.stderr or result.stdout)[:1000]
            bot.reply_to(message_obj,
                f"⚠️ Some npm packages may not have installed:\n```\n{err}\n```",
                parse_mode='Markdown')
    except FileNotFoundError:
        bot.reply_to(message_obj,
            "❌ `npm` not found. Install Node.js on the server.", parse_mode='Markdown')
    except Exception as e:
        logger.error(f"auto_install_js_requires error for {user_id}: {e}")


def manual_install_module_init(message):
    """Entry point for the 📦 Manual Install feature."""
    user_id = message.from_user.id
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot."); return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot is locked by admin. Try again later."); return
    msg = bot.reply_to(message,
        "📦 *Manual Module Installer*\n"
        "──────────────────────\n\n"
        "Enter the name of the module to install:\n\n"
        "🐍 *Python:* `requests`, `pillow`, `numpy`…\n"
        "🟨 *Node.js:* `npm:express`, `npm:axios`…\n\n"
        "Type /cancel to abort.",
        parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_manual_install_module)

def process_manual_install_module(message):
    """Process the module name sent by user and run installation."""
    user_id = message.from_user.id
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned."); return
    if message.text and message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Installation cancelled."); return
    module_name = (message.text or '').strip()
    if not module_name:
        bot.reply_to(message, "⚠️ Please send a valid module name."); return
    if module_name.lower().startswith('npm:'):
        module_name = module_name[4:].strip()
        user_folder = get_user_folder(user_id)
        attempt_install_npm(module_name, user_folder, message, manual_request=True)
    else:
        attempt_install_pip(module_name, message, manual_request=True)

def _logic_manual_install(message):
    """Logic handler for 📦 Manual Install button."""
    manual_install_module_init(message)

# ============================================================
# --- Database Operations ---
# ============================================================
DB_LOCK = threading.Lock()

def save_user_file(user_id, project_name, main_file, file_type='py'):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('INSERT OR REPLACE INTO user_files (user_id, project_name, main_file, file_type) VALUES (?, ?, ?, ?)',
                      (user_id, project_name, main_file, file_type))
            conn.commit()
            if user_id not in user_files: user_files[user_id] = []
            user_files[user_id] = [(pn, mf, ft) for pn, mf, ft in user_files[user_id] if pn != project_name]
            user_files[user_id].append((project_name, main_file, file_type))
        except Exception as e: logger.error(f"❌ Error saving file for {user_id}: {e}")
        finally: conn.close()

def remove_user_file_db(user_id, project_name):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM user_files WHERE user_id = ? AND project_name = ?', (user_id, project_name))
            conn.commit()
            if user_id in user_files:
                user_files[user_id] = [f for f in user_files[user_id] if f[0] != project_name]
                if not user_files[user_id]: del user_files[user_id]
        except Exception as e: logger.error(f"❌ Error removing file for {user_id}: {e}")
        finally: conn.close()

def update_main_file_db(user_id, project_name, new_main_file):
    """Update the main file for an existing project."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('UPDATE user_files SET main_file = ? WHERE user_id = ? AND project_name = ?',
                      (new_main_file, user_id, project_name))
            conn.commit()
            if user_id in user_files:
                user_files[user_id] = [
                    (pn, new_main_file if pn == project_name else mf, ft)
                    for pn, mf, ft in user_files[user_id]
                ]
            return True
        except Exception as e:
            logger.error(f"❌ Error updating main file for {user_id}/{project_name}: {e}")
            return False
        finally:
            conn.close()

def add_active_user(user_id):
    active_users.add(user_id)
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            join_date = datetime.now().isoformat()
            c.execute('INSERT OR REPLACE INTO active_users (user_id, join_date, last_seen) VALUES (?, ?, ?)',
                      (user_id, join_date, join_date))
            conn.commit()
        except Exception as e: logger.error(f"❌ Error adding active user {user_id}: {e}")
        finally: conn.close()

def save_subscription(user_id, expiry):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            expiry_str = expiry.isoformat()
            c.execute('INSERT OR REPLACE INTO subscriptions (user_id, expiry) VALUES (?, ?)', (user_id, expiry_str))
            conn.commit()
            user_subscriptions[user_id] = {'expiry': expiry}
        except Exception as e: logger.error(f"❌ Error saving sub for {user_id}: {e}")
        finally: conn.close()

def remove_subscription_db(user_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM subscriptions WHERE user_id = ?', (user_id,))
            conn.commit()
            if user_id in user_subscriptions: del user_subscriptions[user_id]
        except Exception as e: logger.error(f"❌ Error removing sub for {user_id}: {e}")
        finally: conn.close()

def add_admin_db(admin_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (admin_id,))
            conn.commit()
            admin_ids.add(admin_id)
        except Exception as e: logger.error(f"❌ Error adding admin {admin_id}: {e}")
        finally: conn.close()
    return True

def remove_admin_db(admin_id):
    if admin_id == OWNER_ID:
        logger.warning("Attempted to remove OWNER_ID from admins.")
        return False
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        removed = False
        try:
            c.execute('SELECT 1 FROM admins WHERE user_id = ?', (admin_id,))
            if c.fetchone():
                c.execute('DELETE FROM admins WHERE user_id = ?', (admin_id,))
                conn.commit()
                removed = c.rowcount > 0
                if removed: admin_ids.discard(admin_id)
            else:
                admin_ids.discard(admin_id)
            return removed
        except Exception as e: logger.error(f"❌ Error removing admin {admin_id}: {e}"); return False
        finally: conn.close()

def ban_user_db(user_id, reason, banned_by):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            ban_date = datetime.now().isoformat()
            c.execute('INSERT OR REPLACE INTO banned_users (user_id, reason, banned_by, ban_date) VALUES (?, ?, ?, ?)',
                      (user_id, reason, banned_by, ban_date))
            conn.commit()
            banned_users.add(user_id)
            logger.info(f"Banned user {user_id} by {banned_by}. Reason: {reason}")
            return True
        except Exception as e: logger.error(f"❌ Error banning user {user_id}: {e}"); return False
        finally: conn.close()

def unban_user_db(user_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM banned_users WHERE user_id = ?', (user_id,))
            conn.commit()
            banned_users.discard(user_id)
            logger.info(f"Unbanned user {user_id}")
            return True
        except Exception as e: logger.error(f"❌ Error unbanning user {user_id}: {e}"); return False
        finally: conn.close()

def set_user_limit_db(user_id, file_limit, set_by):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            set_date = datetime.now().isoformat()
            c.execute('INSERT OR REPLACE INTO user_limits (user_id, file_limit, set_by, set_date) VALUES (?, ?, ?, ?)',
                      (user_id, file_limit, set_by, set_date))
            conn.commit()
            user_limits[user_id] = file_limit
            return True
        except Exception as e: logger.error(f"❌ Error setting limit for {user_id}: {e}"); return False
        finally: conn.close()

def remove_user_limit_db(user_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM user_limits WHERE user_id = ?', (user_id,))
            conn.commit()
            user_limits.pop(user_id, None)
            return True
        except Exception as e: logger.error(f"❌ Error removing limit for {user_id}: {e}"); return False
        finally: conn.close()

# ============================================================
# --- Pending Files DB Helpers ---
# ============================================================
def save_pending_script_db(user_id, project_name, entry):
    """Persist a pending script entry to DB so it survives restarts."""
    import json as _json
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            conn.execute(
                '''INSERT OR REPLACE INTO pending_scripts
                   (user_id, project_name, file_path, file_type, is_safe, security_msg, chat_id, main_file, queued_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (user_id, project_name, entry['path'], entry['type'],
                 1 if entry.get('is_safe') else 0, entry.get('security_msg', ''),
                 entry.get('chat_id', 0), entry.get('main_file', project_name),
                 datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            logger.error(f"❌ Error saving pending script for {user_id}/{project_name}: {e}")
        finally:
            conn.close()

def remove_pending_script_db(user_id, project_name):
    """Remove a pending script entry from DB after approval/rejection."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            conn.execute('DELETE FROM pending_scripts WHERE user_id = ? AND project_name = ?',
                         (user_id, project_name))
            conn.commit()
        except Exception as e:
            logger.error(f"❌ Error removing pending script for {user_id}/{project_name}: {e}")
        finally:
            conn.close()

def save_pending_zip_db(user_id, project_name, entry):
    """
    Persist a pending zip entry to DB.
    Saves the raw zip bytes to PENDING_ZIPS_DIR so they survive restarts.
    """
    import json as _json
    zip_filename = f"{user_id}_{project_name}.zip"
    zip_disk_path = os.path.join(PENDING_ZIPS_DIR, zip_filename)
    try:
        with open(zip_disk_path, 'wb') as f:
            f.write(entry['content'])
    except Exception as e:
        logger.error(f"❌ Could not save pending zip to disk for {user_id}/{project_name}: {e}")
        return
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            conn.execute(
                '''INSERT OR REPLACE INTO pending_zips
                   (user_id, project_name, zip_path, file_name_zip, main_file, patterns, queued_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (user_id, project_name, zip_disk_path,
                 entry.get('file_name_zip', f"{project_name}.zip"),
                 entry.get('main_file'), _json.dumps(entry.get('patterns', [])),
                 datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            logger.error(f"❌ Error saving pending zip for {user_id}/{project_name}: {e}")
        finally:
            conn.close()

def remove_pending_zip_db(user_id, project_name):
    """Remove a pending zip entry from DB and delete the saved zip file."""
    zip_filename = f"{user_id}_{project_name}.zip"
    zip_disk_path = os.path.join(PENDING_ZIPS_DIR, zip_filename)
    try:
        if os.path.exists(zip_disk_path):
            os.remove(zip_disk_path)
    except Exception as e:
        logger.warning(f"Could not delete pending zip file {zip_disk_path}: {e}")
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            conn.execute('DELETE FROM pending_zips WHERE user_id = ? AND project_name = ?',
                         (user_id, project_name))
            conn.commit()
        except Exception as e:
            logger.error(f"❌ Error removing pending zip for {user_id}/{project_name}: {e}")
        finally:
            conn.close()
def create_main_menu_inline(user_id):
    B = make_colored_button
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(B('📤 Upload File', callback_data='upload', style='success'),
               B('📂 Check Files', callback_data='check_files', style='primary'))
    markup.row(B('🛒 Plans', callback_data='plans', style='success'),
               B('💰 Deposit', callback_data='deposit', style='primary'))
    markup.row(B('👤 My Info', callback_data='my_info', style='primary'),
               B('🎧 Support', callback_data='support', style='success'))
    if user_id in admin_ids:
        markup.row(B('👑 Admin Panel', callback_data='admin_panel', style='danger'))
    return markup

REPLY_BUTTON_STYLES = {
    "📤 Upload File": "success", "📂 Check Files": "primary", "🛒 Plans": "success",
    "💰 Deposit": "primary", "👤 My Info": "primary", "🎧 Support": "success", "🎁 Refer": "success", "👑 Admin Panel": "danger",
}

def make_reply_button(text):
    """Reply-keyboard button; the color style is applied only if the installed library/Telegram supports it."""
    style = REPLY_BUTTON_STYLES.get(text)
    if style:
        try:
            return types.KeyboardButton(text, style=style)
        except TypeError:
            pass
    return types.KeyboardButton(text)

def create_reply_keyboard_main_menu(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    layout = ADMIN_COMMAND_BUTTONS_LAYOUT_USER_SPEC if user_id in admin_ids else COMMAND_BUTTONS_LAYOUT_USER_SPEC
    for row_buttons_text in layout:
        markup.add(*[make_reply_button(t) for t in row_buttons_text])
    return markup

def create_control_buttons(script_owner_id, project_name, is_running=True, back_callback='check_files'):
    markup = types.InlineKeyboardMarkup(row_width=2)
    if is_running:
        markup.row(
            make_colored_button("🔴 Stop", callback_data=f'stop_{script_owner_id}_{project_name}'),
            make_colored_button("🔄 Restart", callback_data=f'restart_{script_owner_id}_{project_name}')
        )
        markup.row(
            make_colored_button("🗑️ Delete", callback_data=f'delete_{script_owner_id}_{project_name}'),
            make_colored_button("📜 Logs", callback_data=f'logs_{script_owner_id}_{project_name}')
        )
    else:
        markup.row(
            make_colored_button("🟢 Start", callback_data=f'start_{script_owner_id}_{project_name}'),
            make_colored_button("🗑️ Delete", callback_data=f'delete_{script_owner_id}_{project_name}')
        )
        markup.row(
            make_colored_button("📜 View Logs", callback_data=f'logs_{script_owner_id}_{project_name}')
        )
    markup.row(
        make_colored_button("✏️ Change Main File", callback_data=f'changemain_{script_owner_id}_{project_name}')
    )
    back_label = "🔙 Back to Projects" if back_callback == 'check_files' else "🔙 Back to User's Projects"
    markup.add(make_colored_button(back_label, callback_data=back_callback))
    return markup

def _extract_back_callback(call):
    """Read the back button's callback_data from the current message's inline keyboard.
    This preserves the entry-point context (Check Files vs User Management) through
    all subsequent actions (start, stop, restart) without any extra state.
    Falls back to 'check_files' if the keyboard cannot be read.
    """
    try:
        keyboard = call.message.reply_markup
        if keyboard:
            for row in keyboard.keyboard:
                for btn in row:
                    if btn.callback_data and btn.callback_data.startswith('admin_user_files_'):
                        return btn.callback_data
    except Exception:
        pass
    return 'check_files'

def create_admins_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        make_colored_button('➕ Add Admin', callback_data='add_admin', style='success'),
        make_colored_button('➖ Remove Admin', callback_data='remove_admin', style='danger')
    )
    markup.row(make_colored_button('📋 List Admins', callback_data='list_admins', style='primary'))
    markup.row(make_colored_button('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    return markup

def create_subscription_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        make_colored_button('➕ Add Subscription', callback_data='add_subscription'),
        make_colored_button('➖ Remove Subscription', callback_data='remove_subscription')
    )
    markup.row(make_colored_button('🔍 Check Subscription', callback_data='check_subscription'))
    markup.row(make_colored_button('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    return markup

def create_user_management_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        make_colored_button('🚫 Ban User', callback_data='ban_user'),
        make_colored_button('✅ Unban User', callback_data='unban_user')
    )
    markup.row(
        make_colored_button('👤 User Info', callback_data='user_info'),
        make_colored_button('👥 All Users', callback_data='all_users')
    )
    markup.row(
        make_colored_button('🔧 Set User Limit', callback_data='set_user_limit'),
        make_colored_button('🗑️ Remove User Limit', callback_data='remove_user_limit')
    )
    markup.row(make_colored_button('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    return markup

# ============================================================
# --- Package Installation ---
# ============================================================
# TELEGRAM_MODULES, attempt_install_pip, attempt_install_npm are defined
# above in the Manual Module Installation System section.


# ============================================================
# --- Script Running ---
# ============================================================
def run_script(script_path, script_owner_id, user_folder, project_name, message_obj_for_reply, attempt=1, skip_deps_install=False):
    if not has_active_plan(script_owner_id):
        try: bot.reply_to(message_obj_for_reply, "🔒 প্ল্যান নেই বা মেয়াদ শেষ — বট চালানো যাবে না। 🛒 Plans থেকে প্ল্যান কিনুন।")
        except Exception: pass
        return
    max_attempts = 2
    if attempt > max_attempts:
        bot.reply_to(message_obj_for_reply, f"❌ Failed to run project `{project_name}` after {max_attempts} attempts.", parse_mode='Markdown')
        return
    script_key = f"{script_owner_id}_{project_name}"
    logger.info(f"Attempt {attempt} to run: {script_path} (Key: {script_key})")
    try:
        if not os.path.exists(script_path):
            bot.reply_to(message_obj_for_reply, f"❌ Script for `{project_name}` not found!", parse_mode='Markdown')
            remove_user_file_db(script_owner_id, project_name)
            return
        if attempt == 1:
            # Install requirements.txt if present and not already handled by caller
            if not skip_deps_install:
                if not install_requirements_if_present(user_folder, script_owner_id, message_obj_for_reply):
                    return  # Abort if deps failed to install

        log_file_path = os.path.join(user_folder, f"{project_name}.log")
        log_file = None
        try:
            log_file = open(log_file_path, 'w', encoding='utf-8', errors='ignore')
        except Exception as e:
            bot.reply_to(message_obj_for_reply, f"❌ Failed to open log file: {e}")
            return
        try:
            startupinfo = None; creationflags = 0
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
            process = subprocess.Popen(
                [sys.executable, script_path], cwd=user_folder,
                stdout=log_file, stderr=log_file, stdin=subprocess.PIPE,
                startupinfo=startupinfo, creationflags=creationflags,
                encoding='utf-8', errors='ignore',
                env=get_clean_env()
            )
            bot_scripts[script_key] = {
                'process': process, 'log_file': log_file, 'project_name': project_name,
                'chat_id': message_obj_for_reply.chat.id, 'script_owner_id': script_owner_id,
                'start_time': datetime.now(), 'user_folder': user_folder,
                'type': 'py', 'script_key': script_key
            }
            time.sleep(6)   # a crashing bot dies within a few seconds - report the real reason
            if process.poll() is not None:
                try: log_file.close()
                except Exception: pass
                bot_scripts.pop(script_key, None)
                try:
                    with open(log_file_path, 'r', encoding='utf-8', errors='ignore') as _lf:
                        _err = _lf.read()[-1500:]
                except Exception:
                    _err = ''
                _m = re.search(r"ModuleNotFoundError: No module named '(.+?)'", _err)
                if _m and attempt < max_attempts:
                    _mod = _m.group(1).strip().strip("'\"")
                    if not _mod.startswith('.') and not _mod.startswith('/') and attempt_install_pip(_mod, message_obj_for_reply):
                        bot.reply_to(message_obj_for_reply, f"🔄 Package installed. Retrying `{project_name}`...", parse_mode='Markdown')
                        threading.Thread(target=run_script, args=(script_path, script_owner_id, user_folder, project_name, message_obj_for_reply, attempt + 1, True)).start()
                        return
                bot.reply_to(message_obj_for_reply, f"❌ {project_name} চালু হয়েই বন্ধ হয়ে গেছে (exit code {process.returncode}):\n\n{_err or 'no output'}")
                return
            bot.reply_to(message_obj_for_reply, f"✅ Project `{project_name}` started! (PID: {process.pid})", parse_mode='Markdown')
        except Exception as e:
            if log_file and not log_file.closed: log_file.close()
            bot.reply_to(message_obj_for_reply, f"❌ Error starting `{project_name}`: {md_escape(e)}", parse_mode='Markdown')
            if script_key in bot_scripts: del bot_scripts[script_key]
    except Exception as e:
        bot.reply_to(message_obj_for_reply, f"❌ Unexpected error running `{project_name}`: {md_escape(e)}", parse_mode='Markdown')
        if script_key in bot_scripts:
            kill_process_tree(bot_scripts[script_key])
            del bot_scripts[script_key]

def run_js_script(script_path, script_owner_id, user_folder, project_name, message_obj_for_reply, attempt=1, skip_deps_install=False):
    if not has_active_plan(script_owner_id):
        try: bot.reply_to(message_obj_for_reply, "🔒 প্ল্যান নেই বা মেয়াদ শেষ — বট চালানো যাবে না। 🛒 Plans থেকে প্ল্যান কিনুন।")
        except Exception: pass
        return
    max_attempts = 2
    if attempt > max_attempts:
        bot.reply_to(message_obj_for_reply, f"❌ Failed to run `{project_name}` after {max_attempts} attempts.", parse_mode='Markdown')
        return
    script_key = f"{script_owner_id}_{project_name}"
    logger.info(f"Attempt {attempt} to run JS: {script_path} (Key: {script_key})")
    try:
        if not os.path.exists(script_path):
            bot.reply_to(message_obj_for_reply, f"❌ Script `{project_name}` not found!", parse_mode='Markdown')
            remove_user_file_db(script_owner_id, project_name)
            return
        if attempt == 1:
            # Install package.json deps if present and not already handled by caller
            if not skip_deps_install:
                if not install_package_json_if_present(user_folder, script_owner_id, message_obj_for_reply):
                    return  # Abort if deps failed to install

        log_file_path = os.path.join(user_folder, f"{project_name}.log")
        log_file = None
        try:
            log_file = open(log_file_path, 'w', encoding='utf-8', errors='ignore')
        except Exception as e:
            bot.reply_to(message_obj_for_reply, f"❌ Failed to open log file: {e}")
            return
        try:
            startupinfo = None; creationflags = 0
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
            process = subprocess.Popen(
                ['node', script_path], cwd=user_folder,
                stdout=log_file, stderr=log_file, stdin=subprocess.PIPE,
                startupinfo=startupinfo, creationflags=creationflags,
                encoding='utf-8', errors='ignore',
                env=get_clean_env()
            )
            bot_scripts[script_key] = {
                'process': process, 'log_file': log_file, 'project_name': project_name,
                'chat_id': message_obj_for_reply.chat.id, 'script_owner_id': script_owner_id,
                'start_time': datetime.now(), 'user_folder': user_folder,
                'type': 'js', 'script_key': script_key
            }
            time.sleep(6)   # a crashing bot dies within a few seconds - report the real reason
            if process.poll() is not None:
                try: log_file.close()
                except Exception: pass
                bot_scripts.pop(script_key, None)
                try:
                    with open(log_file_path, 'r', encoding='utf-8', errors='ignore') as _lf:
                        _err = _lf.read()[-1500:]
                except Exception:
                    _err = ''
                _m = re.search(r"Cannot find module '(.+?)'", _err)
                if _m and attempt < max_attempts:
                    _mod = _m.group(1).strip().strip("'\"")
                    if not _mod.startswith('.') and not _mod.startswith('/') and attempt_install_npm(_mod, user_folder, message_obj_for_reply):
                        bot.reply_to(message_obj_for_reply, f"🔄 Package installed. Retrying `{project_name}`...", parse_mode='Markdown')
                        threading.Thread(target=run_js_script, args=(script_path, script_owner_id, user_folder, project_name, message_obj_for_reply, attempt + 1, True)).start()
                        return
                bot.reply_to(message_obj_for_reply, f"❌ {project_name} চালু হয়েই বন্ধ হয়ে গেছে (exit code {process.returncode}):\n\n{_err or 'no output'}")
                return
            bot.reply_to(message_obj_for_reply, f"✅ JS project `{project_name}` started! (PID: {process.pid})", parse_mode='Markdown')
        except FileNotFoundError:
            if log_file and not log_file.closed: log_file.close()
            bot.reply_to(message_obj_for_reply, "❌ `node` not found for long run.", parse_mode='Markdown')
            if script_key in bot_scripts: del bot_scripts[script_key]
        except Exception as e:
            if log_file and not log_file.closed: log_file.close()
            bot.reply_to(message_obj_for_reply, f"❌ Error starting `{project_name}`: {md_escape(e)}", parse_mode='Markdown')
            if script_key in bot_scripts: del bot_scripts[script_key]
    except Exception as e:
        bot.reply_to(message_obj_for_reply, f"❌ Unexpected error running `{project_name}`: {md_escape(e)}", parse_mode='Markdown')
        if script_key in bot_scripts:
            kill_process_tree(bot_scripts[script_key])
            del bot_scripts[script_key]

# ============================================================
# --- File Handling ---
# ============================================================
def process_zip_file(file_content, file_name_zip, user_id, user_folder, message, project_name=None, main_file_override=None):
    """Extract and run a pre-approved ZIP. Called after admin approval — no security scan."""
    temp_dir = None
    try:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_run_")
        zip_path = os.path.join(temp_dir, file_name_zip)
        with open(zip_path, 'wb') as f: f.write(file_content)

        # Safe extraction
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for member in zip_ref.infolist():
                member_path = os.path.abspath(os.path.join(temp_dir, member.filename))
                if not member_path.startswith(os.path.abspath(temp_dir)):
                    raise zipfile.BadZipFile(f"Unsafe path: {member.filename}")
            zip_ref.extractall(temp_dir)

        _top = [f for f in os.listdir(temp_dir) if f != file_name_zip and f != '__MACOSX']
        if len(_top) == 1 and os.path.isdir(os.path.join(temp_dir, _top[0])):
            root_dir = os.path.join(temp_dir, _top[0])   # zip had one wrapper folder
        else:
            root_dir = temp_dir
        extracted_items = [f for f in os.listdir(root_dir) if f != file_name_zip and f != '__MACOSX']
        py_files = [f for f in extracted_items if f.endswith('.py')]
        js_files = [f for f in extracted_items if f.endswith('.js')]
        req_file = 'requirements.txt' if 'requirements.txt' in extracted_items else None
        pkg_json = 'package.json' if 'package.json' in extracted_items else None

        if req_file:
            req_path = os.path.join(root_dir, req_file)
            bot.send_message(user_id, f"🔄 Installing Python deps from `{req_file}`...", parse_mode='Markdown')
            try:
                subprocess.run([sys.executable, '-m', 'pip', 'install', '-r', req_path],
                               capture_output=True, text=True, check=True, encoding='utf-8',
                               env=get_clean_env())
                bot.send_message(user_id, f"✅ Python deps from `{req_file}` installed.", parse_mode='Markdown')
            except subprocess.CalledProcessError as e:
                bot.send_message(user_id, f"❌ Failed to install Python deps.\n```\n{(e.stderr or e.stdout)[:2000]}\n```", parse_mode='Markdown'); return
            except Exception as e:
                bot.send_message(user_id, f"❌ Error installing Python deps: {e}"); return

        if pkg_json:
            bot.send_message(user_id, f"🔄 Installing Node deps from `{pkg_json}`...", parse_mode='Markdown')
            try:
                subprocess.run(['npm', 'install'], capture_output=True, text=True,
                               check=True, cwd=root_dir, encoding='utf-8',
                               env=get_clean_env())
                bot.send_message(user_id, f"✅ Node deps from `{pkg_json}` installed.", parse_mode='Markdown')
            except FileNotFoundError:
                bot.send_message(user_id, "❌ `npm` not found.", parse_mode='Markdown'); return
            except subprocess.CalledProcessError as e:
                bot.send_message(user_id, f"❌ Failed Node deps.\n```\n{(e.stderr or e.stdout)[:2000]}\n```", parse_mode='Markdown'); return
            except Exception as e:
                bot.send_message(user_id, f"❌ Error installing Node deps: {e}"); return

        # Determine main script
        if main_file_override:
            main_script_name = main_file_override
            file_type = 'py' if main_script_name.endswith('.py') else 'js'
        else:
            main_script_name = None; file_type = None
            preferred_py = ['main.py', 'bot.py', 'app.py']
            preferred_js = ['index.js', 'main.js', 'bot.js', 'app.js']
            for p in preferred_py:
                if p in py_files: main_script_name = p; file_type = 'py'; break
            if not main_script_name:
                for p in preferred_js:
                    if p in js_files: main_script_name = p; file_type = 'js'; break
            if not main_script_name:
                if py_files: main_script_name = py_files[0]; file_type = 'py'
                elif js_files: main_script_name = js_files[0]; file_type = 'js'
        if not main_script_name:
            bot.send_message(user_id, "❌ No `.py` or `.js` script found in archive!", parse_mode='Markdown'); return

        # Use project_name as folder, fallback to zip stem
        if not project_name:
            project_name = os.path.splitext(file_name_zip)[0]
        project_folder = get_user_folder(user_id, project_name)

        for item_name in extracted_items:
            src = os.path.join(root_dir, item_name)
            dst = os.path.join(project_folder, item_name)
            if os.path.isdir(dst): shutil.rmtree(dst)
            elif os.path.exists(dst): os.remove(dst)
            shutil.move(src, dst)

        save_user_file(user_id, project_name, main_script_name, file_type)
        main_script_path = os.path.join(project_folder, main_script_name)
        bot.send_message(user_id, f"✅ Project `{project_name}` extracted. Starting `{main_script_name}`...", parse_mode='Markdown')
        if file_type == 'py':
            threading.Thread(target=run_script, args=(main_script_path, user_id, project_folder, project_name, message)).start()
        elif file_type == 'js':
            threading.Thread(target=run_js_script, args=(main_script_path, user_id, project_folder, project_name, message)).start()

    except zipfile.BadZipFile as e:
        bot.send_message(user_id, f"❌ Invalid/corrupted ZIP: {e}")
    except Exception as e:
        logger.error(f"❌ Error processing approved zip for {user_id}: {e}", exc_info=True)
        bot.send_message(user_id, f"❌ Error processing zip: {str(e)}")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            try: shutil.rmtree(temp_dir)
            except Exception: pass


def handle_js_file(file_path, script_owner_id, user_folder, file_name, message, project_name=None):
    if not project_name:
        project_name = os.path.splitext(file_name)[0]
    try:
        save_user_file(script_owner_id, project_name, file_name, 'js')
        # Single-file project: no package.json, so scan require() calls and auto-install
        auto_install_js_requires(file_path, user_folder, script_owner_id, message)
        # skip_deps_install=True because we just handled it above
        threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, project_name, message, 1, True)).start()
    except Exception as e:
        bot.reply_to(message, f"❌ Error processing JS file: {e}")

def handle_py_file(file_path, script_owner_id, user_folder, file_name, message, project_name=None):
    if not project_name:
        project_name = os.path.splitext(file_name)[0]
    try:
        save_user_file(script_owner_id, project_name, file_name, 'py')
        # Single-file project: no requirements.txt, so scan imports and auto-install
        auto_install_py_imports(file_path, user_folder, script_owner_id, message)
        # skip_deps_install=True because we just handled it above
        threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, project_name, message, 1, True)).start()
    except Exception as e:
        bot.reply_to(message, f"❌ Error processing Python file: {e}")

# ============================================================
# --- Logic Functions ---
# ============================================================
def _logic_send_welcome(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    user_name = message.from_user.first_name
    user_username = message.from_user.username
    photo_file_id = None

    if is_user_banned(user_id):
        bot.send_message(chat_id, "🚫 You are banned from using this bot.")
        return

    if not check_force_join(message):
        return

    if bot_locked and user_id not in admin_ids:
        bot.send_message(chat_id, "🔒 *Bot Temporarily Locked*\n\nThe admin has disabled the bot. Please try again later.", parse_mode='Markdown')
        return

    # Re-register users who exist in DB (have files) but not in active_users in memory
    # This happens when the bot is restarted without persistent state in memory
    if user_id not in active_users:
        add_active_user(user_id)
        # Only notify owner about brand-new users (not re-registrations)
        if user_id not in user_files:
            user_bio = "No bio"
            photo_file_id = None
            try: user_bio = bot.get_chat(user_id).bio or "No bio"
            except Exception: pass
            try:
                photos = bot.get_user_profile_photos(user_id, limit=1)
                if photos.photos: photo_file_id = photos.photos[0][-1].file_id
            except Exception: pass
            try:
                def _md_escape(text):
                    for ch in ['\\', '_', '*', '`', '[']:
                        text = text.replace(ch, '\\' + ch)
                    return text
                safe_name = _md_escape(str(user_name))
                safe_username = _md_escape(str(user_username)) if user_username else 'N/A'
                safe_bio = _md_escape(str(user_bio))
                notif = (
                    f"🎉 *New User Joined!*\n"
                    f"──────────────────────\n\n"
                    f"👤 *Name:* {safe_name}\n"
                    f"✳️ *Username:* @{safe_username}\n"
                    f"🆔 *ID:* `{user_id}`\n"
                    f"📝 *Bio:* {safe_bio}\n"
                    f"──────────────────────")
                bot.send_message(OWNER_ID, notif, parse_mode='Markdown')
                if photo_file_id: bot.send_photo(OWNER_ID, photo_file_id, caption=f"New user {user_id}")
            except Exception as e: logger.error(f"Failed to notify owner: {e}")

    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
    expiry_info = ""
    if user_id == OWNER_ID: user_status = "👑 Owner"
    elif user_id in admin_ids: user_status = "🛡️ Admin"
    elif user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            user_status = "⭐ Premium"
            days_left = (expiry_date - datetime.now()).days
            expiry_info = f"\n⏳ Subscription expires in: *{days_left} days*"
        else:
            user_status = "🆓 Free User"
            remove_subscription_db(user_id)
    else: user_status = "🆓 Free User"

    user_status, expiry_info = get_rank_info(user_id)
    welcome_msg = (
        f"╔═════════════════════╗\n"
        f"      🚀 *Astroneth Hosting*\n"
        f"╚═════════════════════╝\n"
        f"👋 Hey *{user_name}*, welcome back!\n\n"
        f"──────────────────────\n"
        f"🆔 *ID:* `{user_id}`\n"
        f"✳️ *Username:* `@{user_username or 'Not set'}`\n"
        f"🏖️ *Rank:* {user_status}{expiry_info}\n"
        f"📁 *Projects:* `{current_files}` / `{limit_str}`\n"
        f"──────────────────────\n\n"
        f"⚡ *What can I do for you?*\n"
        f"› Upload `.py` / `.js` scripts or `.zip` archives\n"
        f"› Run & manage your bots 24/7\n"
        f"› Auto-install missing packages\n\n"
        f"👇 *Tap a button below to get started!*"
    )
    main_reply_markup = create_reply_keyboard_main_menu(user_id)
    try:
        if photo_file_id:
            bot.send_photo(chat_id, photo_file_id, caption=welcome_msg,
                           reply_markup=main_reply_markup, parse_mode='Markdown')
        else:
            bot.send_message(chat_id, welcome_msg, reply_markup=main_reply_markup, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error sending welcome to {user_id}: {e}")
        try: bot.send_message(chat_id, welcome_msg, reply_markup=main_reply_markup, parse_mode='Markdown')
        except Exception as fe: logger.error(f"Fallback send_message failed: {fe}")

def _logic_updates_channel(message):
    bot.reply_to(
        message,
        "📣 *Stay in the loop!*\n\n"
        "Get notified about:\n"
        "› 🆕 New features & updates\n"
        "› 🐛 Bug fixes & patches\n"
        "› 📢 Important announcements\n\n"
        "👇 Hit the button to join now!",
        parse_mode='Markdown',
        reply_markup=types.InlineKeyboardMarkup().add(
            make_colored_button("🚀 Join Updates Channel", url=f'https://t.me/{UPDATES_CHANNEL.replace("@", "")}')
        )
    )

def _logic_upload_file(message):
    user_id = message.from_user.id
    if is_user_banned(user_id):
        bot.reply_to(message, "🚫 You are banned from using this bot.")
        return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "🔒 *Bot Temporarily Locked*\n\nFile uploads are disabled. Please try again later.", parse_mode='Markdown')
        return
    if not has_active_plan(user_id):
        send_no_plan(message.chat.id)
        return
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.reply_to(message, f"⚠️ আপনার প্যাকেজের ফাইল লিমিট শেষ (`{current_files}/{limit_str}`)। পুরোনো ফাইল ডিলিট করুন অথবা বড় প্যাকেজ কিনুন।", parse_mode='Markdown')
        return
    bot.reply_to(message,
        "📤 *Upload Your Project*\n\n"
        "Send one of the following:\n"
        "🐍 `.py` — Python script\n"
        "🟨 `.js` — Node.js script\n"
        "🗜️ `.zip` — Full project archive\n\n"
        "💡 _All projects support_ `requirements.txt` _&_ `package.json` _— deps auto-reinstall on restart._",
        parse_mode='Markdown')

def _logic_check_files(message):
    user_id = message.from_user.id
    user_files_list = user_files.get(user_id, [])
    if not user_files_list:
        bot.reply_to(message, "📂 *Your Projects*\n\n_You have no projects yet._\n\nUse 📤 *Upload File* to add your first script!", parse_mode='Markdown')
        return
    markup = types.InlineKeyboardMarkup(row_width=1)
    for project_name, main_file, file_type in sorted(user_files_list):
        is_running = is_bot_running(user_id, project_name)
        status_icon = "🟢" if is_running else "🔴"
        markup.add(make_colored_button(f"{status_icon} {project_name}", callback_data=f'file_{user_id}_{project_name}'))
    bot.reply_to(message, "📂 *Your projects:*\nTap to manage.", reply_markup=markup, parse_mode='Markdown')

def _logic_bot_speed(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    start_time_ping = time.time()
    wait_msg = bot.reply_to(message, "🏃 Testing speed...")
    try:
        bot.send_chat_action(chat_id, 'typing')
        response_time = round((time.time() - start_time_ping) * 1000, 2)
        status = "🔓 Unlocked" if not bot_locked else "🔒 Locked"
        if user_id == OWNER_ID: user_level = "👑 Owner"
        elif user_id in admin_ids: user_level = "🛡️ Admin"
        elif user_id in user_subscriptions and user_subscriptions[user_id].get('expiry', datetime.min) > datetime.now():
            user_level = "⭐ Premium"
        else: user_level = "🆓 Free User"
        rating = "✅ Excellent" if response_time < 300 else ("⚠️ Moderate" if response_time < 800 else "🔴 Slow")
        speed_msg = (
            f"⚡ *Bot Speed & Status*\n"
            f"──────────────────────\n\n"
            f"🏓 *API Response:* `{response_time} ms` {rating}\n"
            f"🚦 *Bot Status:* {status}\n"
            f"🏖️ *Your Rank:* {user_level}\n"
            f"──────────────────────")
        bot.edit_message_text(speed_msg, chat_id, wait_msg.message_id, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error during speed test: {e}")
        bot.edit_message_text("❌ Error during speed test.", chat_id, wait_msg.message_id)

def _logic_contact_owner(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(make_colored_button('💬 Chat with Owner', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}'))
    bot.reply_to(message,
        "📞 *Contact the Owner*\n\n"
        "Have a question, issue, or suggestion?\n"
        "The owner is ready to help you! 👇",
        reply_markup=markup, parse_mode='Markdown')

def _logic_my_info(message):
    user_id = message.from_user.id
    user_name = message.from_user.first_name or "User"
    user_username = message.from_user.username
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
    expiry_info = ""
    if user_id == OWNER_ID:
        user_status = "👑 Owner"
    elif user_id in admin_ids:
        user_status = "🛡️ Admin"
    elif user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            user_status = "⭐ Premium"
            days_left = (expiry_date - datetime.now()).days
            hours_left = int(((expiry_date - datetime.now()).seconds) / 3600)
            expiry_info = f"\n⏳ *Subscription Expiry:* {expiry_date.strftime('%Y-%m-%d %H:%M')} UTC\n📅 *Days Remaining:* `{days_left}d {hours_left}h`"
        else:
            user_status = "🆓 Free User"
            remove_subscription_db(user_id)
    else:
        user_status = "🆓 Free User"
    user_status, expiry_info = get_rank_info(user_id, detailed=True)
    running_count = sum(
        1 for sk in list(bot_scripts.keys())
        if sk.startswith(f"{user_id}_") and is_bot_running(user_id, sk.split('_', 1)[1])
    )
    is_banned = "🚫 Yes" if is_user_banned(user_id) else "✅ No"
    info_msg = (
        f"👤 *My Profile*\n"
        f"──────────────────────\n\n"
        f"🆔 *User ID:* `{user_id}`\n"
        f"📛 *Name:* {user_name}\n"
        f"✳️ *Username:* `@{user_username or 'Not set'}`\n"
        f"🏖️ *Rank:* {user_status}{expiry_info}\n"
        f"🚫 *Banned:* {is_banned}\n\n"
        f"──────────────────────\n"
        f"📁 *Projects:* `{current_files} / {limit_str}`\n"
        f"🟢 *Running Scripts:* `{running_count}`\n"
        f"──────────────────────"
    )
    markup = types.InlineKeyboardMarkup()
    markup.add(make_colored_button("🔙 Back to Main", callback_data='back_to_main'))
    bot.reply_to(message, info_msg, reply_markup=markup, parse_mode='Markdown')

def _logic_subscriptions_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "💳 *Subscription Management*", reply_markup=create_subscription_menu(), parse_mode='Markdown')

def _format_uptime(seconds: float) -> str:
    """Formats a duration in seconds to  Xd Xh Xm Xs."""
    total = int(seconds)
    d, rem  = divmod(total, 86400)
    h, rem  = divmod(rem,   3600)
    m, s    = divmod(rem,   60)
    parts = []
    if d: parts.append(f"{d}d")
    if h: parts.append(f"{h}h")
    if m: parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)

def _logic_statistics(message):
    user_id = message.from_user.id
    total_users = len(active_users)
    total_files = sum(len(f) for f in user_files.values())
    running_count = 0
    user_running = 0
    for sk, si in list(bot_scripts.items()):
        owner_id_str = sk.split('_', 1)[0]
        if is_bot_running(int(owner_id_str), si['project_name']):
            running_count += 1
            if int(owner_id_str) == user_id: user_running += 1

    uptime_str = _format_uptime(time.time() - BOT_START_TIME)

    stats_msg = (
        f"📊 *Bot Statistics*\n"
        f"──────────────────────\n\n"
        f"👥 *Total Users:* `{total_users}`\n"
        f"🚫 *Banned Users:* `{len(banned_users)}`\n\n"
        f"📂 *Total Projects:* `{total_files}`\n"
        f"🟢 *Running Bots:* `{running_count}`\n"
        f"🤖 *Your Running Bots:* `{user_running}`\n\n"
        f"⏱️ *Uptime:* `{uptime_str}`\n"
        f"🔒 *Status:* {'🔴 Locked' if bot_locked else '🟢 Unlocked'}\n"
        f"──────────────────────")
    try:
        bot.reply_to(message, stats_msg, parse_mode='Markdown')
    except Exception:
        # Strip Markdown and retry as plain text on connection/parse errors
        plain = stats_msg.replace('*', '').replace('`', '').replace('_', '')
        try: bot.reply_to(message, plain)
        except Exception as e: logger.error(f"Stats send failed: {e}")

def _logic_broadcast_init(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    msg = bot.reply_to(message, "📢 Send message to broadcast to all active users.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_broadcast_message)

def _logic_toggle_lock_bot(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    global bot_locked
    bot_locked = not bot_locked
    status = "locked 🔒" if bot_locked else "unlocked 🔓"
    logger.warning(f"Bot {status} by Admin {message.from_user.id}")
    bot.reply_to(message, f"Bot has been *{status}*.", parse_mode='Markdown',
                 reply_markup=create_reply_keyboard_main_menu(message.from_user.id))

def _logic_admin_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.send_message(message.chat.id, admin_panel_text(), reply_markup=create_admin_panel(), parse_mode='Markdown')

def _logic_run_all_scripts(message_or_call):
    if isinstance(message_or_call, telebot.types.Message):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.chat.id
        reply_func = lambda text, **kw: bot.reply_to(message_or_call, text, **kw)
        admin_msg_obj = message_or_call
    elif isinstance(message_or_call, telebot.types.CallbackQuery):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.message.chat.id
        bot.answer_callback_query(message_or_call.id)
        reply_func = lambda text, **kw: bot.send_message(admin_chat_id, text, **kw)
        admin_msg_obj = message_or_call.message
    else: return

    if admin_user_id not in admin_ids:
        reply_func("⚠️ Admin permissions required.")
        return

    reply_func("⏳ Starting all user scripts... (installing deps where needed)")
    started_count = 0; skipped_files = 0

    def _start_one(target_user_id, project_name, main_file, file_type, user_folder, file_path):
        """Run in a thread: install deps then start the project."""
        try:
            if file_type == 'py':
                if not install_requirements_if_present(user_folder, target_user_id, admin_msg_obj):
                    return
                run_script(file_path, target_user_id, user_folder, project_name, admin_msg_obj,
                           attempt=1, skip_deps_install=True)
            elif file_type == 'js':
                if not install_package_json_if_present(user_folder, target_user_id, admin_msg_obj):
                    return
                run_js_script(file_path, target_user_id, user_folder, project_name, admin_msg_obj,
                              attempt=1, skip_deps_install=True)
        except Exception as e:
            logger.error(f"Error starting {project_name} for {target_user_id}: {e}")

    all_user_files_snapshot = dict(user_files)
    for target_user_id, files_for_user in all_user_files_snapshot.items():
        if not files_for_user: continue
        if not has_active_plan(target_user_id):
            skipped_files += len(files_for_user); continue
        for project_name, main_file, file_type in files_for_user:
            if not is_bot_running(target_user_id, project_name):
                user_folder = get_user_folder(target_user_id, project_name)
                file_path = os.path.join(user_folder, main_file)
                if os.path.exists(file_path):
                    try:
                        threading.Thread(
                            target=_start_one,
                            args=(target_user_id, project_name, main_file, file_type, user_folder, file_path)
                        ).start()
                        started_count += 1
                        time.sleep(0.5)
                    except Exception as e:
                        skipped_files += 1
                        logger.error(f"Error starting {project_name} for {target_user_id}: {e}")
                else:
                    skipped_files += 1

    reply_func(f"✅ Run All Scripts Complete!\n▶️ Started: `{started_count}`\n⚠️ Skipped: `{skipped_files}`", parse_mode='Markdown')

def _logic_user_management(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "👥 *User Management*\nSelect an action:", reply_markup=create_user_management_menu(), parse_mode='Markdown')

def _logic_pending_files(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    _show_pending_files(message.chat.id, message_id=None)

def _logic_view_user_files(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    msg = bot.reply_to(message, "🔍 Enter the User ID to view their files:\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_view_user_files_id)

def process_view_user_files_id(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized.")
        return
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Cancelled.")
        return
    try:
        target_user_id = int(message.text.strip())
        if target_user_id <= 0: raise ValueError("ID must be positive")
        _show_user_files_admin(message, target_user_id)
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Must be a number.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {e}")

def _show_user_files_admin(message_or_call, target_user_id):
    """Show files of any user to admin (send as new message)."""
    chat_id = message_or_call.chat.id if hasattr(message_or_call, 'chat') else message_or_call.message.chat.id
    files_list = user_files.get(target_user_id, [])
    if not files_list:
        bot.send_message(chat_id, f"📂 User `{target_user_id}` has no projects.", parse_mode='Markdown')
        return
    markup = types.InlineKeyboardMarkup(row_width=1)
    for project_name, main_file, file_type in sorted(files_list):
        is_running = is_bot_running(target_user_id, project_name)
        status_icon = "🟢" if is_running else "🔴"
        btn_text = f"{status_icon} {project_name}"
        markup.add(make_colored_button(btn_text, callback_data=f'umfile_{target_user_id}_{project_name}'))
    bot.send_message(chat_id, f"📂 *Projects for User* `{target_user_id}`:\nTap to manage.", reply_markup=markup, parse_mode='Markdown')

# ============================================================
# --- Broadcast ---
# ============================================================
def process_broadcast_message(message):
    user_id = message.from_user.id
    if user_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text and message.text.lower() == '/cancel': bot.reply_to(message, "❌ Broadcast cancelled."); return
    broadcast_content = message.text
    if not broadcast_content and not (message.photo or message.video or message.document):
        bot.reply_to(message, "⚠️ Cannot broadcast empty message. Or /cancel.")
        msg = bot.send_message(message.chat.id, "📢 Send broadcast message or /cancel.")
        bot.register_next_step_handler(msg, process_broadcast_message)
        return
    target_count = len(active_users)
    markup = types.InlineKeyboardMarkup()
    markup.row(make_colored_button("✅ Confirm & Send", callback_data=f"confirm_broadcast_{message.message_id}"),
               make_colored_button("❌ Cancel", callback_data="cancel_broadcast"))
    preview_text = broadcast_content[:1000].strip() if broadcast_content else "(Media message)"
    bot.reply_to(message, f"⚠️ *Confirm Broadcast*\n\n```\n{preview_text}\n```\nTo *{target_count}* users. Sure?",
                 reply_markup=markup, parse_mode='Markdown')

def handle_confirm_broadcast(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    if user_id not in admin_ids: bot.answer_callback_query(call.id, "⚠️ Admin only.", show_alert=True); return
    try:
        original_message = call.message.reply_to_message
        if not original_message: raise ValueError("Could not retrieve original message.")
        broadcast_text = None; broadcast_photo_id = None; broadcast_video_id = None
        if original_message.text: broadcast_text = original_message.text
        elif original_message.photo: broadcast_photo_id = original_message.photo[-1].file_id
        elif original_message.video: broadcast_video_id = original_message.video.file_id
        else: raise ValueError("No supported content for broadcast.")
        bot.answer_callback_query(call.id, "🚀 Starting broadcast...")
        bot.edit_message_text(f"📢 Broadcasting to {len(active_users)} users...", chat_id, call.message.message_id)
        threading.Thread(target=execute_broadcast,
                         args=(broadcast_text, broadcast_photo_id, broadcast_video_id,
                               original_message.caption if (broadcast_photo_id or broadcast_video_id) else None,
                               chat_id)).start()
    except ValueError as ve:
        bot.edit_message_text(f"❌ Broadcast error: {ve}", chat_id, call.message.message_id)
    except Exception as e:
        logger.error(f"Error in handle_confirm_broadcast: {e}", exc_info=True)
        bot.edit_message_text("❌ Unexpected error during broadcast.", chat_id, call.message.message_id)

def handle_cancel_broadcast(call):
    bot.answer_callback_query(call.id, "❌ Broadcast cancelled.")
    bot.delete_message(call.message.chat.id, call.message.message_id)
    if call.message.reply_to_message:
        try: bot.delete_message(call.message.chat.id, call.message.reply_to_message.message_id)
        except Exception: pass

def execute_broadcast(broadcast_text, photo_id, video_id, caption, admin_chat_id):
    sent_count = 0; failed_count = 0; blocked_count = 0
    start_time = time.time()
    users_to_broadcast = list(active_users)
    total = len(users_to_broadcast)
    batch_size = 25; delay_batches = 1.5
    for i, uid in enumerate(users_to_broadcast):
        try:
            if broadcast_text: bot.send_message(uid, broadcast_text, parse_mode='Markdown')
            elif photo_id: bot.send_photo(uid, photo_id, caption=caption, parse_mode='Markdown' if caption else None)
            elif video_id: bot.send_video(uid, video_id, caption=caption, parse_mode='Markdown' if caption else None)
            sent_count += 1
        except telebot.apihelper.ApiTelegramException as e:
            err = str(e).lower()
            if any(s in err for s in ["bot was blocked", "user is deactivated", "chat not found"]): blocked_count += 1
            elif "flood control" in err or "too many requests" in err:
                retry_after = 5
                match = re.search(r"retry after (\d+)", err)
                if match: retry_after = int(match.group(1)) + 1
                time.sleep(retry_after)
                try:
                    if broadcast_text: bot.send_message(uid, broadcast_text, parse_mode='Markdown')
                    elif photo_id: bot.send_photo(uid, photo_id, caption=caption)
                    sent_count += 1
                except Exception: failed_count += 1
            else: failed_count += 1
        except Exception: failed_count += 1
        if (i + 1) % batch_size == 0 and i < total - 1: time.sleep(delay_batches)
        elif i % 5 == 0: time.sleep(0.2)
    duration = round(time.time() - start_time, 2)
    result = (f"📢 *Broadcast Complete!*\n\n✅ Sent: `{sent_count}`\n❌ Failed: `{failed_count}`\n"
              f"🚫 Blocked/Inactive: `{blocked_count}`\n👥 Targets: `{total}`\n⏱️ Duration: `{duration}s`")
    try: bot.send_message(admin_chat_id, result, parse_mode='Markdown')
    except Exception as e: logger.error(f"Failed to send broadcast result: {e}")

# ============================================================
# --- Command Handlers ---
# ============================================================
@bot.message_handler(commands=['start'])
def command_send_welcome(message):
    _ref_capture_start(message)
    _logic_send_welcome(message)

@bot.message_handler(commands=['help'])
def command_help(message): _logic_help(message)

@bot.message_handler(commands=['status'])
def command_show_status(message): _logic_statistics(message)

@bot.message_handler(commands=['ping'])
def ping(message):
    start_ping_time = time.time()
    msg = bot.reply_to(message, "Pong!")
    latency = round((time.time() - start_ping_time) * 1000, 2)
    bot.edit_message_text(f"🏓 Pong! Latency: `{latency} ms`", message.chat.id, msg.message_id, parse_mode='Markdown')

def _logic_help(message):
    help_msg = (
        "       📖 Help & Guide\n"
        "──────────────────────\n"
        "🤖 *Astroneth Hosting* runs your Telegram bots 24/7 — just upload and go!\n\n"
        "──────────────────────\n"
        "⚡ *Quick Commands*\n\n"
        "📤 `/uploadfile` — Upload a script\n"
        "📂 `/checkfiles` — Manage your bots\n"
        "📦 `/manualinstall` — Install a package\n"
        "👤 `/myinfo` — Your profile & usage\n"
        "🏓 `/ping` — Check response speed\n\n"
        "──────────────────────\n"
        "📁 *Supported Formats*\n\n"
        "🐍 `.py` — Python scripts\n"
        "🟨 `.js` — Node.js scripts\n"
        "📦 `.zip` — Full projects with multiple files"
    )
    bot.reply_to(message, help_msg, parse_mode='Markdown')

def _logic_channel_add(message, override_user_id=None):
    """Admin-only: manage mandatory join channels."""
    check_id = override_user_id if override_user_id is not None else message.from_user.id
    if check_id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    markup = types.InlineKeyboardMarkup(row_width=1)
    if force_join_channels:
        for e in force_join_channels:
            markup.add(make_colored_button(
                f"🔴 Remove {e['title']}",
                callback_data=f"remove_force_join_{e['channel']}"))
    markup.add(make_colored_button("➕ Add Channel", callback_data="set_force_join"))
    if force_join_channels:
        ch_list = '\n'.join(f"  {i+1}. *{e['title']}*" for i, e in enumerate(force_join_channels))
        status = (
            f"🔒 *Access restricted — {len(force_join_channels)} channel(s) active.*\n"
            f"Users must join all channels before using this bot.\n\n"
            f"──────────────────────\n"
            f"📋 *Required Channels:*\n{ch_list}\n\n"
            f"──────────────────────\n"
            f"👇 Manage channels below:"
        )
    else:
        status = (
            "🔕 *No channels active.*\n"
            "Users can access the bot freely.\n\n"
            "──────────────────────\n"
            "👇 Add a channel to restrict access:"
        )
    bot.reply_to(
        message,
        f"   📢 Force Join Channels\n"
        f"──────────────────────\n"
        f"{status}",
        parse_mode='Markdown',
        reply_markup=markup
    )

# ============================================================
# --- 💰 Wallet • 📦 Plans • 💳 Deposit System + 👑 Admin Panel ---
# ============================================================
CURRENCY = '৳'
MIN_DEPOSIT = 10
MAX_DEPOSIT = 100000
PAYMENT_EMOJI = {'bkash': '🩷', 'nagad': '🟠', 'rocket': '🟣', 'upay': '🟡'}
_BN_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')


# ---------- small helpers ----------
def _db(sql, params=(), fetch=None, write=False):
    """Tiny SQLite helper. fetch: 'one' | 'all' | None. write=True commits and returns lastrowid."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute(sql, params)
            if write:
                conn.commit()
                return c.lastrowid
            if fetch == 'one':
                return c.fetchone()
            if fetch == 'all':
                return c.fetchall()
            return None
        finally:
            conn.close()


def _mdv1(text):
    """Escape the few characters that break Telegram legacy Markdown."""
    t = str(text)
    for ch in ('\\', '_', '*', '`', '['):
        t = t.replace(ch, '\\' + ch)
    return t


def _code(text):
    """Make text safe inside a `code span`."""
    return str(text).replace('`', "'")


def _norm_num(text):
    return str(text or '').strip().translate(_BN_DIGITS).replace(',', '')


def _parse_dt(s):
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def fmt_money(x):
    x = float(x or 0)
    if x == int(x):
        return f"{CURRENCY}{int(x):,}"
    return f"{CURRENCY}{x:,.2f}"


def fmt_storage(mb):
    if not mb:
        return "Unlimited"
    if mb >= 1024:
        return f"{mb / 1024:g} GB"
    return f"{mb} MB"


def parse_storage_mb(text):
    """'1GB' -> 1024, '512mb' -> 512, '0' / 'unlimited' -> 0 (unlimited). Invalid -> None."""
    t = _norm_num(text).lower().replace(' ', '')
    if t in ('0', 'unlimited', 'আনলিমিটেড'):
        return 0
    m = re.fullmatch(r'(\d+(?:\.\d+)?)(gb|g|mb|m)', t)
    if not m:
        return None
    val = float(m.group(1))
    mb = int(val * 1024) if m.group(2).startswith('g') else int(val)
    return mb if mb > 0 else None


def get_dir_size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def _show(chat_id, text, markup=None, message_id=None):
    """Edit the given message if possible, otherwise (photo message / error) delete it and send a fresh one."""
    if message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
            return
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" in str(e):
                return
        except Exception:
            pass
        try:
            bot.delete_message(chat_id, message_id)
        except Exception:
            pass
    bot.send_message(chat_id, text, reply_markup=markup, parse_mode='Markdown')


def _answer(call, text=None, alert=False):
    try:
        bot.answer_callback_query(call.id, text, show_alert=alert)
    except Exception:
        pass


def _tail_int(data):
    return int(data.rsplit('_', 1)[1])


def _confirm_markup(yes_cb, no_cb, yes_label='✅ Yes, Confirm', no_label='❌ Cancel'):
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(make_colored_button(yes_label, callback_data=yes_cb, style='success'),
          make_colored_button(no_label, callback_data=no_cb, style='danger'))
    return m


def _flow_abort(message):
    """True if the person typed /cancel, another command, or tapped a menu button in the middle of a step-by-step flow."""
    t = (message.text or '').strip()
    if not t:
        return False
    low = t.lower()
    if low == '/cancel' or t in BUTTON_TEXT_TO_LOGIC or (low.startswith('/') and low != '/skip'):
        try:
            bot.send_message(message.chat.id, "❌ বাতিল করা হয়েছে।")
        except Exception:
            pass
        if t in BUTTON_TEXT_TO_LOGIC:
            try:
                handle_button_text(message)
            except Exception as e:
                logger.error(f"Flow abort dispatch error: {e}")
        return True
    return False


# ---------- wallet ----------
def get_balance(user_id):
    row = _db('SELECT balance FROM wallets WHERE user_id = ?', (user_id,), 'one')
    return float(row[0]) if row and row[0] is not None else 0.0


def adjust_balance(user_id, delta):
    """Add (or subtract) money. Returns the new balance, or None if it would go below zero."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute('INSERT OR IGNORE INTO wallets (user_id, balance) VALUES (?, 0)', (user_id,))
            c.execute('UPDATE wallets SET balance = balance + ? WHERE user_id = ? AND balance + ? >= 0',
                      (delta, user_id, delta))
            ok = c.rowcount > 0
            conn.commit()
            c.execute('SELECT balance FROM wallets WHERE user_id = ?', (user_id,))
            bal = float(c.fetchone()[0])
            return bal if ok else None
        finally:
            conn.close()


# ---------- plans (per user) ----------
def get_user_plan(user_id):
    row = _db('SELECT plan_id, plan_name, expiry, max_projects, storage_mb FROM user_plans WHERE user_id = ?',
              (user_id,), 'one')
    if not row:
        return None
    exp = _parse_dt(row[2])
    if not exp:
        return None
    return {'plan_id': row[0], 'plan_name': row[1], 'expiry': exp,
            'max_projects': row[3], 'storage_mb': row[4]}


def get_active_plan(user_id):
    plan = get_user_plan(user_id)
    if plan and plan['expiry'] > datetime.now():
        return plan
    return None


def has_active_plan(user_id):
    """Admins/owner are always allowed. Members need a purchased plan (or a manual subscription from the admin)."""
    if user_id in admin_ids:
        return True
    if get_active_plan(user_id):
        return True
    sub = user_subscriptions.get(user_id)
    return bool(sub and sub['expiry'] > datetime.now())


def get_user_storage_limit_mb(user_id):
    """None = unlimited."""
    if user_id in admin_ids:
        return None
    plan = get_active_plan(user_id)
    if plan:
        return plan['storage_mb'] or None
    return None


def get_rank_info(user_id, detailed=False):
    """Returns (status_text, extra_lines) used by welcome / my-info screens."""
    if user_id == OWNER_ID:
        return "👑 Owner", ""
    if user_id in admin_ids:
        return "🛡️ Admin", ""
    now = datetime.now()
    status, info = "🆓 No Plan", ""
    plan = get_active_plan(user_id)
    sub = user_subscriptions.get(user_id)
    if plan:
        left = plan['expiry'] - now
        status = f"⭐ {_mdv1(plan['plan_name'])}"
        if detailed:
            info = (f"\n⏳ *Plan Expiry:* {plan['expiry']:%Y-%m-%d %H:%M}"
                    f"\n📅 *Days Remaining:* `{left.days}d {left.seconds // 3600}h`")
        else:
            info = f"\n⏳ Plan expires in: *{left.days} days*"
    elif sub and sub['expiry'] > now:
        left = sub['expiry'] - now
        status = "⭐ Premium"
        if detailed:
            info = (f"\n⏳ *Subscription Expiry:* {sub['expiry']:%Y-%m-%d %H:%M}"
                    f"\n📅 *Days Remaining:* `{left.days}d {left.seconds // 3600}h`")
        else:
            info = f"\n⏳ Subscription expires in: *{left.days} days*"
    info += f"\n💰 *Balance:* {fmt_money(get_balance(user_id))}"
    return status, info


NO_PLAN_TEXT = ("🔒 *প্ল্যান প্রয়োজন*\n\n"
                "বট আপলোড ও রান করার জন্য আপনার একটি সক্রিয় প্ল্যান লাগবে।\n"
                "💰 আগে ডিপোজিট করুন, তারপর 🛒 প্ল্যান কিনুন।")


def _no_plan_markup():
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(make_colored_button('🛒 Buy Plan', callback_data='plans', style='success'),
          make_colored_button('💰 Deposit', callback_data='deposit', style='primary'))
    return m


def send_no_plan(chat_id):
    bot.send_message(chat_id, NO_PLAN_TEXT, parse_mode='Markdown', reply_markup=_no_plan_markup())


# ---------- purchase ----------
def purchase_plan(user_id, plan_id):
    """Atomic: check balance -> deduct -> activate plan. Returns a dict with 'status'."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute('SELECT id, name, price, days, max_projects, storage_mb, active FROM plans WHERE id = ?', (plan_id,))
            plan = c.fetchone()
            if not plan or not plan[6]:
                return {'status': 'unavailable'}
            _pid, name, price, days, max_projects, storage_mb, _active = plan
            c.execute('INSERT OR IGNORE INTO wallets (user_id, balance) VALUES (?, 0)', (user_id,))
            c.execute('UPDATE wallets SET balance = balance - ? WHERE user_id = ? AND balance >= ?',
                      (price, user_id, price))
            if c.rowcount == 0:
                c.execute('SELECT balance FROM wallets WHERE user_id = ?', (user_id,))
                return {'status': 'insufficient', 'balance': float(c.fetchone()[0]), 'price': price}
            now = datetime.now()
            start = now
            c.execute('SELECT plan_id, expiry FROM user_plans WHERE user_id = ?', (user_id,))
            cur = c.fetchone()
            if cur and cur[0] == plan_id:
                old_exp = _parse_dt(cur[1])
                if old_exp and old_exp > now:
                    start = old_exp          # same plan again -> extend
            new_exp = start + timedelta(days=days)
            c.execute('INSERT OR REPLACE INTO user_plans (user_id, plan_id, plan_name, expiry, max_projects, storage_mb, notified) '
                      'VALUES (?, ?, ?, ?, ?, ?, 0)',
                      (user_id, plan_id, name, new_exp.isoformat(), max_projects, storage_mb))
            c.execute('INSERT INTO plan_purchases (user_id, plan_name, price, days, created_at) VALUES (?, ?, ?, ?, ?)',
                      (user_id, name, price, days, now.isoformat()))
            c.execute('SELECT balance FROM wallets WHERE user_id = ?', (user_id,))
            new_bal = float(c.fetchone()[0])
            conn.commit()
            return {'status': 'ok', 'expiry': new_exp, 'balance': new_bal, 'name': name, 'price': price,
                    'max_projects': max_projects, 'storage_mb': storage_mb}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _plan_text(name, price, days, max_projects, storage_mb):
    return (f"📦 *{_mdv1(name)}*\n"
            f"━━━━━━━━━━━━━━━\n"
            f"💵 মূল্য: *{fmt_money(price)}*\n"
            f"⏳ মেয়াদ: *{days} দিন*\n"
            f"📁 প্রজেক্ট লিমিট: *{max_projects}*\n"
            f"💾 স্টোরেজ: *{fmt_storage(storage_mb)}*\n"
            f"━━━━━━━━━━━━━━━")


# ============================================================
# --- 🛒 Member: Plans ---
# ============================================================
def show_plans(chat_id, user_id, message_id=None):
    plans = _db('SELECT id, name, price, days, max_projects, storage_mb FROM plans WHERE active = 1 '
                'ORDER BY price ASC, id ASC', fetch='all') or []
    lines = ["🛒 *হোস্টিং প্ল্যান*", "━━━━━━━━━━━━━━━"]
    if user_id in admin_ids:
        lines.append("👑 অ্যাডমিন হিসেবে আপনার হোস্টিং *আনলিমিটেড*।")
    else:
        lines.append(f"💰 ব্যালেন্স: *{fmt_money(get_balance(user_id))}*")
        cur = get_active_plan(user_id)
        if cur:
            left = cur['expiry'] - datetime.now()
            lines.append(f"✅ সক্রিয় প্ল্যান: *{_mdv1(cur['plan_name'])}* ({left.days} দিন বাকি)")
        else:
            lines.append("⚠️ আপনার কোনো সক্রিয় প্ল্যান নেই — বট রান করতে প্ল্যান কিনুন।")
    markup = types.InlineKeyboardMarkup(row_width=1)
    if plans:
        lines.append("\n👇 একটি প্ল্যান বেছে নিন:")
        for i, (pid, name, price, days, _mp, _st) in enumerate(plans):
            markup.add(make_colored_button(f"📦 {name} • {fmt_money(price)} • {days} দিন",
                                           callback_data=f'plan_view_{pid}',
                                           style='success' if i % 2 == 0 else 'primary'))
    else:
        lines.append("\n😕 এখন কোনো প্ল্যান নেই। পরে আবার দেখুন।")
    markup.row(make_colored_button('💰 Deposit', callback_data='deposit', style='primary'),
               make_colored_button('🔙 Back', callback_data='back_to_main', style='danger'))
    _show(chat_id, "\n".join(lines), markup, message_id)


def show_plan_detail(chat_id, user_id, plan_id, message_id=None):
    row = _db('SELECT id, name, price, days, max_projects, storage_mb, photo_id, active FROM plans WHERE id = ?',
              (plan_id,), 'one')
    if not row or not row[7]:
        _show(chat_id, "⚠️ প্ল্যানটি আর পাওয়া যাচ্ছে না।", None, message_id)
        return
    pid, name, price, days, mp, st, photo_id, _a = row
    text = _plan_text(name, price, days, mp, st)
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(make_colored_button('🛒 Buy Now', callback_data=f'plan_buy_{pid}', style='success'))
    markup.row(make_colored_button('🔙 Back to Plans', callback_data='plans', style='danger'))
    if photo_id:
        if message_id:
            try: bot.delete_message(chat_id, message_id)
            except Exception: pass
        try:
            bot.send_photo(chat_id, photo_id, caption=text, reply_markup=markup, parse_mode='Markdown')
            return
        except Exception as e:
            logger.error(f"Plan photo send failed: {e}")
        bot.send_message(chat_id, text, reply_markup=markup, parse_mode='Markdown')
        return
    _show(chat_id, text, markup, message_id)


def show_plan_buy_confirm(chat_id, user_id, plan_id, message_id=None):
    row = _db('SELECT id, name, price, days, max_projects, storage_mb, active FROM plans WHERE id = ?',
              (plan_id,), 'one')
    if not row or not row[6]:
        _show(chat_id, "⚠️ প্ল্যানটি আর পাওয়া যাচ্ছে না।", None, message_id)
        return
    pid, name, price, days, mp, st, _a = row
    bal = get_balance(user_id)
    text = _plan_text(name, price, days, mp, st) + f"\n💰 আপনার ব্যালেন্স: *{fmt_money(bal)}*"
    cur = get_active_plan(user_id)
    if cur and cur['plan_id'] == pid:
        text += f"\n🔁 এটি আপনার চলমান প্ল্যান — কিনলে *{days} দিন* বাড়বে।"
    elif cur:
        text += (f"\n⚠️ আপনার চলমান প্ল্যান *{_mdv1(cur['plan_name'])}* বাতিল হয়ে এই প্ল্যান এখনই চালু হবে "
                 f"(বাকি দিন যোগ হবে না)।")
    if bal < price:
        text += f"\n\n❌ ব্যালেন্স কম! আরও *{fmt_money(price - bal)}* লাগবে।"
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.row(make_colored_button('💰 Deposit', callback_data='deposit', style='success'),
                   make_colored_button('🔙 Back', callback_data='plans', style='danger'))
    else:
        text += "\n\n✅ কেনার জন্য নিশ্চিত করুন:"
        markup = _confirm_markup(f'plan_pay_{pid}', 'plans', '✅ Confirm Purchase', '❌ Cancel')
    if message_id:
        try: bot.delete_message(chat_id, message_id)   # also removes plan photo message if any
        except Exception: pass
        message_id = None
    _show(chat_id, text, markup, message_id)


def do_plan_purchase(call, plan_id):
    uid = call.from_user.id
    chat_id = call.message.chat.id
    mid = call.message.message_id
    res = purchase_plan(uid, plan_id)
    if res['status'] == 'unavailable':
        _answer(call, "⚠️ প্ল্যানটি পাওয়া যাচ্ছে না।", True)
        show_plans(chat_id, uid, mid)
        return
    if res['status'] == 'insufficient':
        _answer(call, "❌ ব্যালেন্স কম!", True)
        show_plan_buy_confirm(chat_id, uid, plan_id, mid)
        return
    _answer(call, "✅ প্ল্যান কেনা সফল!")
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(make_colored_button('📤 Upload File', callback_data='upload', style='success'),
               make_colored_button('📂 Check Files', callback_data='check_files', style='primary'))
    text = (f"🎉 *প্ল্যান কেনা সফল!*\n━━━━━━━━━━━━━━━\n"
            f"📦 প্ল্যান: *{_mdv1(res['name'])}*\n"
            f"💵 খরচ: *{fmt_money(res['price'])}*\n"
            f"📁 প্রজেক্ট লিমিট: *{res['max_projects']}*\n"
            f"💾 স্টোরেজ: *{fmt_storage(res['storage_mb'])}*\n"
            f"⏳ মেয়াদ শেষ: *{res['expiry']:%Y-%m-%d %H:%M}*\n"
            f"💰 বাকি ব্যালেন্স: *{fmt_money(res['balance'])}*\n"
            f"━━━━━━━━━━━━━━━\n🚀 এখন বট আপলোড করে রান করতে পারবেন!")
    _show(chat_id, text, markup, mid)
    try:
        bot.send_message(OWNER_ID,
                         f"🛒 *Plan Purchased*\n👤 `{uid}` ({_mdv1(call.from_user.first_name or '')})\n"
                         f"📦 {_mdv1(res['name'])} — {fmt_money(res['price'])}", parse_mode='Markdown')
    except Exception:
        pass


# ============================================================
# --- 💰 Member: Deposit ---
# ============================================================
def _method_emoji(name):
    low = str(name).lower()
    for key, em in PAYMENT_EMOJI.items():
        if key in low:
            return em
    return '💸'


def _mpe(emoji_id, name):
    """premium emoji of a payment method for message text (falls back to the default look-alike)"""
    return "{{pe:%s}}" % emoji_id if emoji_id else _method_emoji(name)


def _method_limits(lo, hi):
    """per-method min / max deposit (falls back to the global defaults)"""
    return (int(lo) if lo else MIN_DEPOSIT), (int(hi) if hi else MAX_DEPOSIT)


def show_deposit_methods(chat_id, user_id, message_id=None):
    methods = _db('SELECT id, name, emoji_id FROM payment_methods WHERE active = 1 ORDER BY id', fetch='all') or []
    text = (f"💰 *ডিপোজিট*\n━━━━━━━━━━━━━━━\n"
            f"💼 বর্তমান ব্যালেন্স: *{fmt_money(get_balance(user_id))}*\n\n")
    markup = types.InlineKeyboardMarkup(row_width=2)
    if methods:
        text += "👇 পেমেন্ট মেথড বেছে নিন:"
        btns = [(make_colored_button(n, callback_data=f'dep_m_{mid_}', icon_custom_emoji_id=eid,
                                     style='success' if i % 2 == 0 else 'primary') if eid else
                 make_colored_button(f"{_method_emoji(n)} {n}", callback_data=f'dep_m_{mid_}',
                                     style='success' if i % 2 == 0 else 'primary'))
                for i, (mid_, n, eid) in enumerate(methods)]
        markup.add(*btns)
    else:
        text += "😕 এখন কোনো পেমেন্ট মেথড চালু নেই। অ্যাডমিনের সাথে যোগাযোগ করুন।"
    markup.row(make_colored_button('📜 My Deposits', callback_data='dep_hist', style='primary'),
               make_colored_button('🛒 Plans', callback_data='plans', style='success'))
    markup.row(make_colored_button('🔙 Back', callback_data='back_to_main', style='danger'))
    _show(chat_id, text, markup, message_id)


def show_deposit_history(chat_id, user_id, message_id=None):
    rows = _db('SELECT id, method_name, amount, status, reason, created_at FROM deposits WHERE user_id = ? '
               'ORDER BY id DESC LIMIT 8', (user_id,), 'all') or []
    icons = {'pending': '⏳', 'approved': '✅', 'rejected': '❌'}
    text = "📜 *আপনার সাম্প্রতিক ডিপোজিট*\n━━━━━━━━━━━━━━━\n"
    if not rows:
        text += "\nএখনো কোনো ডিপোজিট করেননি।"
    for did, mname, amt, status, reason, created in rows:
        line = f"{icons.get(status, '•')} #{did} • {_mdv1(mname)} • *{fmt_money(amt)}* • {str(created)[:10]}"
        if status == 'rejected' and reason:
            line += f"\n   ↳ কারণ: {_mdv1(reason)}"
        text += line + "\n"
    markup = types.InlineKeyboardMarkup()
    markup.row(make_colored_button('🔙 Back', callback_data='deposit', style='danger'))
    _show(chat_id, text, markup, message_id)


def deposit_ask_amount(call, method_id):
    row = _db('SELECT id, name, active, min_amount, max_amount, emoji_id FROM payment_methods WHERE id = ?', (method_id,), 'one')
    if not row or not row[2]:
        _answer(call, "⚠️ এই মেথডটি এখন চালু নেই।", True)
        return
    _answer(call)
    lo, hi = _method_limits(row[3], row[4])
    msg = bot.send_message(
        call.message.chat.id,
        f"{_mpe(row[5], row[1])} *{_mdv1(row[1])}* দিয়ে কত টাকা ডিপোজিট করতে চান?\n\n"
        f"✍️ শুধু সংখ্যা লিখুন\n⬇️ সর্বনিম্ন: *{fmt_money(lo)}*\n⬆️ সর্বোচ্চ: *{fmt_money(hi)}*\n/cancel দিলে বাতিল হবে।",
        parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_deposit_amount, method_id)


def process_deposit_amount(message, method_id):
    if _flow_abort(message):
        return
    row = _db('SELECT id, name, number, note, active, min_amount, max_amount, emoji_id FROM payment_methods WHERE id = ?', (method_id,), 'one')
    if not row or not row[4]:
        bot.reply_to(message, "⚠️ এই মেথডটি এখন চালু নেই।")
        return
    lo, hi = _method_limits(row[5], row[6])
    txt = _norm_num(message.text)
    if not txt.isdigit() or not (lo <= int(txt) <= hi):
        msg = bot.reply_to(message, f"⚠️ সঠিক সংখ্যা লিখুন (সর্বনিম্ন {fmt_money(lo)} – সর্বোচ্চ {fmt_money(hi)}) অথবা /cancel।")
        bot.register_next_step_handler(msg, process_deposit_amount, method_id)
        return
    amount = int(txt)
    _mid, name, number, note, _a = row[:5]
    text = (f"{_mpe(row[7], name)} *{_mdv1(name)} পেমেন্ট*\n━━━━━━━━━━━━━━━\n"
            f"💵 পরিমাণ: *{fmt_money(amount)}*\n"
            f"📲 নাম্বার: `{_code(number)}`\n")
    if note:
        text += f"📝 {_mdv1(note)}\n"
    text += ("━━━━━━━━━━━━━━━\n"
             f"👉 উপরের নাম্বারে ঠিক *{fmt_money(amount)}* পাঠান।\n"
             "টাকা পাঠানোর পর নিচের *✅ আমি টাকা পাঠিয়েছি* বাটনে চাপ দিন।")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(make_colored_button('✅ আমি টাকা পাঠিয়েছি', callback_data=f'dep_sent_{method_id}_{amount}', style='success'),
               make_colored_button('❌ Cancel', callback_data='deposit', style='danger'))
    bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=markup)


def deposit_ask_trx(call, method_id, amount):
    _answer(call)
    msg = bot.send_message(
        call.message.chat.id,
        "🧾 এবার আপনার পেমেন্টের *Transaction ID (TrxID)* লিখে পাঠান।\n\n/cancel দিলে বাতিল হবে।",
        parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_deposit_trx, method_id, amount)


def process_deposit_trx(message, method_id, amount):
    if _flow_abort(message):
        return
    uid = message.from_user.id
    trx = (message.text or '').strip()
    if len(trx) < 4 or len(trx) > 80:
        msg = bot.reply_to(message, "⚠️ সঠিক TrxID লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, process_deposit_trx, method_id, amount)
        return
    row = _db('SELECT name, number, active FROM payment_methods WHERE id = ?', (method_id,), 'one')
    if not row or not row[2]:
        bot.reply_to(message, "⚠️ এই মেথডটি এখন চালু নেই।")
        return
    dup = _db("SELECT 1 FROM deposits WHERE lower(trx_id) = lower(?) AND status != 'rejected'", (trx,), 'one')
    if dup:
        bot.reply_to(message, "⚠️ এই TrxID আগেই জমা দেওয়া হয়েছে।")
        return
    pend = _db("SELECT COUNT(*) FROM deposits WHERE user_id = ? AND status = 'pending'", (uid,), 'one')[0]
    if pend >= 3:
        bot.reply_to(message, "⚠️ আপনার ৩টি ডিপোজিট রিকোয়েস্ট এখনো পেন্ডিং। অ্যাডমিনের অ্যাপ্রুভের জন্য অপেক্ষা করুন।")
        return
    dep_id = _db('INSERT INTO deposits (user_id, method_name, method_number, amount, trx_id, status, created_at) '
                 "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                 (uid, row[0], row[1], amount, trx, datetime.now().isoformat()), write=True)
    markup = types.InlineKeyboardMarkup()
    markup.row(make_colored_button('📜 My Deposits', callback_data='dep_hist', style='primary'))
    bot.reply_to(message,
                 f"⏳ *ডিপোজিট রিকোয়েস্ট পাঠানো হয়েছে!*\n\n🆔 Request: `#{dep_id}`\n"
                 f"💵 পরিমাণ: *{fmt_money(amount)}*\n\n"
                 "অ্যাডমিন চেক করে অ্যাপ্রুভ করলেই ব্যালেন্সে টাকা যোগ হয়ে যাবে।",
                 parse_mode='Markdown', reply_markup=markup)
    _notify_admins_deposit(dep_id)


# ============================================================
# --- 🧾 Admin: Deposit approvals ---
# ============================================================
def _deposit_card(dep_id):
    row = _db('SELECT id, user_id, method_name, method_number, amount, trx_id, status, created_at FROM deposits WHERE id = ?',
              (dep_id,), 'one')
    if not row:
        return None, None
    did, uid, mname, mnum, amt, trx, status, created = row
    text = (f"🧾 *Deposit Request #{did}*\n━━━━━━━━━━━━━━━\n"
            f"👤 User: `{uid}`\n"
            f"💳 Method: *{_mdv1(mname)}* (`{_code(mnum)}`)\n"
            f"💵 Amount: *{fmt_money(amt)}*\n"
            f"🧾 TrxID: `{_code(trx)}`\n"
            f"🕒 {str(created)[:16].replace('T', ' ')}\n"
            f"━━━━━━━━━━━━━━━")
    markup = None
    if status == 'pending':
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.row(make_colored_button('✅ Approve', callback_data=f'dep_ok_{did}', style='success'),
                   make_colored_button('❌ Reject', callback_data=f'dep_no_{did}', style='danger'))
    else:
        text += f"\nStatus: *{status}*"
    return text, markup


def _notify_admins_deposit(dep_id):
    text, markup = _deposit_card(dep_id)
    if not text:
        return
    for aid in set(admin_ids):
        try:
            bot.send_message(aid, "🔔 *নতুন ডিপোজিট রিকোয়েস্ট*\n\n" + text, parse_mode='Markdown', reply_markup=markup)
        except Exception as e:
            logger.warning(f"Could not notify admin {aid} about deposit: {e}")


def decide_deposit(dep_id, admin_id, approve, reason=None):
    """Atomic approve/reject. Returns ('ok'|'done'|'missing', row)."""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute('SELECT user_id, amount, status, method_name, trx_id FROM deposits WHERE id = ?', (dep_id,))
            row = c.fetchone()
            if not row:
                return 'missing', None
            if row[2] != 'pending':
                return 'done', row
            now = datetime.now().isoformat()
            if approve:
                c.execute("UPDATE deposits SET status = 'approved', decided_by = ?, decided_at = ? WHERE id = ?",
                          (admin_id, now, dep_id))
                c.execute('INSERT OR IGNORE INTO wallets (user_id, balance) VALUES (?, 0)', (row[0],))
                c.execute('UPDATE wallets SET balance = balance + ? WHERE user_id = ?', (row[1], row[0]))
            else:
                c.execute("UPDATE deposits SET status = 'rejected', reason = ?, decided_by = ?, decided_at = ? WHERE id = ?",
                          (reason, admin_id, now, dep_id))
            conn.commit()
            return 'ok', row
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _finish_deposit_message(chat_id, message_id, original_text, suffix):
    try:
        bot.edit_message_text((original_text or '') + "\n\n" + suffix, chat_id, message_id)
    except Exception:
        pass


def approve_deposit_callback(call, dep_id):
    state, row = decide_deposit(dep_id, call.from_user.id, True)
    if state == 'missing':
        _answer(call, "⚠️ রিকোয়েস্ট পাওয়া যায়নি।", True); return
    if state == 'done':
        _answer(call, f"ℹ️ এটি আগেই {row[2]} করা হয়েছে।", True)
        _finish_deposit_message(call.message.chat.id, call.message.message_id, call.message.text, f"ℹ️ Already {row[2]}")
        return
    _answer(call, "✅ Approved")
    uid, amount = row[0], row[1]
    _finish_deposit_message(call.message.chat.id, call.message.message_id, call.message.text,
                            f"✅ Approved by {call.from_user.id}")
    try:
        markup = types.InlineKeyboardMarkup()
        markup.row(make_colored_button('🛒 Buy Plan', callback_data='plans', style='success'))
        bot.send_message(uid,
                         f"✅ *ডিপোজিট অ্যাপ্রুভ হয়েছে!*\n\n💵 যোগ হয়েছে: *{fmt_money(amount)}*\n"
                         f"💰 নতুন ব্যালেন্স: *{fmt_money(get_balance(uid))}*",
                         parse_mode='Markdown', reply_markup=markup)
    except Exception as e:
        logger.warning(f"Could not notify user {uid} of approval: {e}")


def reject_deposit_callback(call, dep_id):
    row = _db('SELECT status FROM deposits WHERE id = ?', (dep_id,), 'one')
    if not row:
        _answer(call, "⚠️ রিকোয়েস্ট পাওয়া যায়নি।", True); return
    if row[0] != 'pending':
        _answer(call, f"ℹ️ এটি আগেই {row[0]} করা হয়েছে।", True)
        _finish_deposit_message(call.message.chat.id, call.message.message_id, call.message.text, f"ℹ️ Already {row[0]}")
        return
    _answer(call)
    msg = bot.send_message(call.message.chat.id,
                           f"✍️ Deposit #{dep_id} রিজেক্টের *কারণ* লিখুন।\n(কারণ ছাড়া রিজেক্ট করতে /skip, বাতিল করতে /cancel)",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_reject_reason, dep_id, call.message.chat.id,
                                   call.message.message_id, call.message.text)


def process_reject_reason(message, dep_id, orig_chat_id, orig_msg_id, orig_text):
    if message.from_user.id not in admin_ids:
        return
    if _flow_abort(message):
        return
    t = (message.text or '').strip()
    reason = None if t.lower() == '/skip' else t[:300]
    state, row = decide_deposit(dep_id, message.from_user.id, False, reason)
    if state != 'ok':
        bot.reply_to(message, "ℹ️ এটি আগেই প্রসেস করা হয়েছে।" if state == 'done' else "⚠️ রিকোয়েস্ট পাওয়া যায়নি।")
        return
    bot.reply_to(message, f"❌ Deposit #{dep_id} rejected.")
    _finish_deposit_message(orig_chat_id, orig_msg_id, orig_text, f"❌ Rejected by {message.from_user.id}")
    try:
        txt = f"❌ *ডিপোজিট রিজেক্ট হয়েছে*\n\n🆔 Request: `#{dep_id}`\n💵 পরিমাণ: *{fmt_money(row[1])}*"
        if reason:
            txt += f"\n📝 কারণ: {_mdv1(reason)}"
        txt += "\n\nসমস্যা থাকলে 🎧 Support-এ যোগাযোগ করুন।"
        bot.send_message(row[0], txt, parse_mode='Markdown')
    except Exception as e:
        logger.warning(f"Could not notify user {row[0]} of rejection: {e}")


def show_pending_deposits(call):
    rows = _db("SELECT id FROM deposits WHERE status = 'pending' ORDER BY id LIMIT 15", fetch='all') or []
    _answer(call)
    if not rows:
        bot.send_message(call.message.chat.id, "✅ কোনো পেন্ডিং ডিপোজিট নেই।")
        return
    bot.send_message(call.message.chat.id, f"🧾 *Pending Deposits:* {len(rows)}", parse_mode='Markdown')
    for (did,) in rows:
        text, markup = _deposit_card(did)
        if text:
            bot.send_message(call.message.chat.id, text, parse_mode='Markdown', reply_markup=markup)


# ============================================================
# --- 💳 Admin: Payment methods ---
# ============================================================
def create_deposit_control_menu():
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(B('➕ Add Method', callback_data='pm_add', style='success'),
          B('📋 Method List', callback_data='pm_list', style='primary'))
    m.row(B('🧾 Pending Deposits', callback_data='dep_pending', style='primary'),
          B('💰 Add Balance', callback_data='bal_add', style='success'))
    m.row(B('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    return m


def pm_add_start(call):
    _answer(call)
    msg = bot.send_message(call.message.chat.id,
                           "💳 *নতুন পেমেন্ট মেথড* — ধাপ ১/৪\n\nমেথডের নাম লিখুন (যেমন: bKash, Nagad)\n/cancel দিলে বাতিল।",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, _pm_name)


def _pm_name(message):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    name = (message.text or '').strip()[:30]
    if not name:
        msg = bot.reply_to(message, "⚠️ নাম লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, _pm_name); return
    msg = bot.reply_to(message, "📲 ধাপ ২/৪ — নাম্বার / অ্যাকাউন্ট লিখুন (যেমন: 01XXXXXXXXX)")
    bot.register_next_step_handler(msg, _pm_number, name)


def _pm_number(message, name):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    number = (message.text or '').strip()[:60]
    if not number:
        msg = bot.reply_to(message, "⚠️ নাম্বার লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, _pm_number, name); return
    msg = bot.reply_to(message, "📝 ধাপ ৩/৪ — নোট লিখুন (যেমন: Personal — Send Money) অথবা /skip")
    bot.register_next_step_handler(msg, _pm_note, name, number)


def _pm_note(message, name, number):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    t = (message.text or '').strip()
    note = None if t.lower() == '/skip' else t[:120]
    msg = bot.reply_to(message, "🎨 ধাপ ৪/৪ — এই মেথডের জন্য একটা *প্রিমিয়াম ইমোজি* পাঠান (শুধু ইমোজিটা), অথবা /skip", parse_mode='Markdown')
    bot.register_next_step_handler(msg, _pm_emoji, name, number, note)


def _pm_emoji(message, name, number, note):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    eid = None
    if (message.text or '').strip().lower() != '/skip':
        eid = _emo_extract_id(message)
        ok = bool(eid)
        if ok:
            try: ok = bool(bot.get_custom_emoji_stickers([eid]))
            except telebot.apihelper.ApiTelegramException: ok = False
            except Exception: ok = True
        if not ok:
            msg = bot.reply_to(message, "⚠️ প্রিমিয়াম ইমোজি পাওয়া যায়নি। শুধু একটা প্রিমিয়াম ইমোজি পাঠান অথবা /skip।")
            bot.register_next_step_handler(msg, _pm_emoji, name, number, note); return
    _db('INSERT INTO payment_methods (name, number, note, active, created_at, emoji_id) VALUES (?, ?, ?, 1, ?, ?)',
        (name, number, note, datetime.now().isoformat(), eid), write=True)
    bot.reply_to(message, f"✅ *{_mdv1(name)}* যোগ হয়েছে!\n(সর্বনিম্ন/সর্বোচ্চ ডিপোজিট ও এডিট মেথড লিস্টের ভেতর থেকে করতে পারবেন)",
                 parse_mode='Markdown', reply_markup=create_deposit_control_menu())


def pm_show_list(chat_id, message_id=None):
    rows = _db('SELECT id, name, number, active FROM payment_methods ORDER BY id', fetch='all') or []
    markup = types.InlineKeyboardMarkup(row_width=1)
    for i, (pid, name, number, active) in enumerate(rows):
        markup.add(make_colored_button(f"{'🟢' if active else '⚪'} {name} — {number}", callback_data=f'pm_view_{pid}',
                                       style='success' if active else 'primary'))
    markup.row(make_colored_button('🔙 Back', callback_data='deposit_control', style='danger'))
    text = "📋 *Payment Methods*\n\nটাচ করে এডিট/ডিলিট করুন:" if rows else "📋 *Payment Methods*\n\nএখনো কোনো মেথড নেই।"
    _show(chat_id, text, markup, message_id)


def pm_show_detail(chat_id, pm_id, message_id=None):
    row = _db('SELECT id, name, number, note, active, min_amount, max_amount, emoji_id FROM payment_methods WHERE id = ?', (pm_id,), 'one')
    if not row:
        pm_show_list(chat_id, message_id); return
    pid, name, number, note, active, lo_, hi_, eid = row
    lo, hi = _method_limits(lo_, hi_)
    text = (f"{_mpe(eid, name)} *{_mdv1(name)}*\n━━━━━━━━━━━━━━━\n📲 `{_code(number)}`\n"
            f"📝 {_mdv1(note) if note else '—'}\n"
            f"⬇️ সর্বনিম্ন ডিপোজিট: *{fmt_money(lo)}*{'' if lo_ else ' (ডিফল্ট)'}\n"
            f"⬆️ সর্বোচ্চ ডিপোজিট: *{fmt_money(hi)}*{'' if hi_ else ' (ডিফল্ট)'}\n"
            f"🎨 প্রিমিয়াম ইমোজি: {'সেট করা আছে' if eid else 'নেই (ডিফল্ট)'}\n"
            f"Status: {'🟢 ON' if active else '⚪ OFF'}")
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(B('✏️ Number', callback_data=f'pme_num_{pid}', style='primary'),
          B('✏️ Name', callback_data=f'pme_name_{pid}', style='primary'))
    m.row(B('📝 Note', callback_data=f'pme_note_{pid}', style='primary'),
          B('🎨 Premium Emoji', callback_data=f'pme_emo_{pid}', style='primary'))
    m.row(B('⬇️ Minimum', callback_data=f'pme_min_{pid}', style='success'),
          B('⬆️ Maximum', callback_data=f'pme_max_{pid}', style='success'))
    m.row(B('⚪ Turn OFF' if active else '🟢 Turn ON', callback_data=f'pm_toggle_{pid}', style='primary'),
          B('🗑️ Delete', callback_data=f'pm_del_{pid}', style='danger'))
    m.row(B('🔙 Back', callback_data='pm_list', style='danger'))
    _show(chat_id, text, m, message_id)


_PME_PROMPTS = {
    'num': "📲 নতুন নাম্বার / অ্যাকাউন্ট লিখুন (যেমন: 01XXXXXXXXX)",
    'name': "✏️ নতুন নাম লিখুন (যেমন: bKash)",
    'note': "📝 নতুন নোট লিখুন, অথবা /skip দিলে নোট মুছে যাবে",
    'emo': "🎨 নতুন *প্রিমিয়াম ইমোজি* পাঠান (শুধু ইমোজিটা), অথবা /skip দিলে ডিফল্ট ইমোজি ফিরে আসবে",
    'min': "⬇️ *সর্বনিম্ন* ডিপোজিট কত টাকা? (সংখ্যা লিখুন), অথবা /skip দিলে ডিফল্ট",
    'max': "⬆️ *সর্বোচ্চ* ডিপোজিট কত টাকা? (সংখ্যা লিখুন), অথবা /skip দিলে ডিফল্ট",
}


def _handle_pm_edit_callbacks(call, data):
    if not data.startswith('pme_'):
        return False
    if call.from_user.id not in admin_ids:
        _answer(call, "⚠️ Admin permissions required.", True); return True
    _, field, pid = data.split('_', 2)
    if field not in _PME_PROMPTS or not pid.isdigit():
        return True
    _answer(call)
    msg = bot.send_message(call.message.chat.id, _PME_PROMPTS[field] + "\n/cancel দিলে বাতিল।", parse_mode='Markdown')
    bot.register_next_step_handler(msg, _pme_receive, field, int(pid))
    return True


def _pme_receive(message, field, pid):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    row = _db('SELECT min_amount, max_amount FROM payment_methods WHERE id = ?', (pid,), 'one')
    if not row:
        bot.reply_to(message, "⚠️ মেথডটি পাওয়া যায়নি।"); return
    t = (message.text or '').strip()
    skip = t.lower() == '/skip'
    col, val, err = None, None, None
    if field in ('num', 'name'):
        col, val = ('number' if field == 'num' else 'name'), t[:60 if field == 'num' else 30]
        if not val or skip: err = "⚠️ কিছু লিখুন অথবা /cancel।"
    elif field == 'note':
        col, val = 'note', (None if skip else t[:120])
        if not skip and not val: err = "⚠️ নোট লিখুন অথবা /skip।"
    elif field == 'emo':
        col = 'emoji_id'
        if skip: val = None
        else:
            val = _emo_extract_id(message)
            ok = bool(val)
            if ok:
                try: ok = bool(bot.get_custom_emoji_stickers([val]))
                except telebot.apihelper.ApiTelegramException: ok = False
                except Exception: ok = True
            if not ok: err = "⚠️ প্রিমিয়াম ইমোজি পাওয়া যায়নি। শুধু একটা প্রিমিয়াম ইমোজি পাঠান অথবা /skip।"
    else:   # min / max
        col = 'min_amount' if field == 'min' else 'max_amount'
        if skip: val = None
        else:
            n = _norm_num(t)
            if not n.isdigit() or int(n) < 1 or int(n) > 10_000_000:
                err = "⚠️ সঠিক সংখ্যা লিখুন অথবা /skip।"
            else:
                val = int(n)
                lo, hi = _method_limits(val if field == 'min' else row[0], val if field == 'max' else row[1])
                if lo > hi: err = f"⚠️ সর্বনিম্ন ({fmt_money(lo)}) সর্বোচ্চের ({fmt_money(hi)}) চেয়ে বেশি হতে পারে না। আবার লিখুন অথবা /skip।"
    if err:
        msg = bot.reply_to(message, err)
        bot.register_next_step_handler(msg, _pme_receive, field, pid); return
    _db(f'UPDATE payment_methods SET {col} = ? WHERE id = ?', (val, pid), write=True)
    bot.reply_to(message, "✅ সেভ হয়েছে!")
    pm_show_detail(message.chat.id, pid)


def bal_add_start(call):
    _answer(call)
    msg = bot.send_message(call.message.chat.id,
                           "💰 *ব্যালেন্স যোগ/কাটা*\n\nফরম্যাট: `UserID টাকা`\nযোগ: `12345678 100`\nকাটা: `12345678 -50`\n/cancel দিলে বাতিল।",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_bal_add)


def process_bal_add(message):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    try:
        parts = _norm_num(message.text).split()
        if len(parts) != 2: raise ValueError
        target, delta = int(parts[0]), float(parts[1])
        if target <= 0 or delta == 0: raise ValueError
    except ValueError:
        msg = bot.reply_to(message, "⚠️ ফরম্যাট ভুল। উদাহরণ: `12345678 100` অথবা /cancel।", parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_bal_add); return
    new_bal = adjust_balance(target, delta)
    if new_bal is None:
        bot.reply_to(message, "⚠️ ব্যালেন্স এত কম যে কাটা যাচ্ছে না।"); return
    bot.reply_to(message, f"✅ `{target}` এর নতুন ব্যালেন্স: *{fmt_money(new_bal)}*", parse_mode='Markdown')
    try:
        word = "যোগ" if delta > 0 else "কাটা"
        bot.send_message(target, f"💰 অ্যাডমিন আপনার ব্যালেন্স থেকে *{fmt_money(abs(delta))}* {word} করেছেন।\n"
                                 f"নতুন ব্যালেন্স: *{fmt_money(new_bal)}*", parse_mode='Markdown')
    except Exception:
        pass


# ============================================================
# --- 📦 Admin: Plan control ---
# ============================================================
def create_plan_control_menu():
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(B('➕ Add Plan', callback_data='ap_add', style='success'),
          B('📋 Plan List', callback_data='ap_list', style='primary'))
    m.row(B('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    return m


def ap_add_start(call):
    _answer(call)
    msg = bot.send_message(call.message.chat.id,
                           "📦 *নতুন প্ল্যান* — ধাপ ১/৬\n\nপ্ল্যানের নাম লিখুন (যেমন: Starter)\n/cancel দিলে বাতিল।",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, _pw_name)


def _pw_name(message):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    name = (message.text or '').strip()[:40]
    if not name:
        msg = bot.reply_to(message, "⚠️ নাম লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, _pw_name); return
    msg = bot.reply_to(message, "💾 ধাপ ২/৬ — স্টোরেজ লিখুন\nউদাহরণ: `1GB`, `512MB` (আনলিমিটেড হলে `0`)", parse_mode='Markdown')
    bot.register_next_step_handler(msg, _pw_storage, {'name': name})


def _pw_storage(message, data):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    mb = parse_storage_mb(message.text)
    if mb is None:
        msg = bot.reply_to(message, "⚠️ ভুল ফরম্যাট। উদাহরণ: `1GB`, `512MB`, `0` অথবা /cancel।", parse_mode='Markdown')
        bot.register_next_step_handler(msg, _pw_storage, data); return
    data['storage_mb'] = mb
    msg = bot.reply_to(message, "📁 ধাপ ৩/৬ — সর্বোচ্চ কয়টি প্রজেক্ট (বট) চালাতে পারবে? (সংখ্যা)")
    bot.register_next_step_handler(msg, _pw_projects, data)


def _pw_projects(message, data):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    t = _norm_num(message.text)
    if not t.isdigit() or not (1 <= int(t) <= 1000):
        msg = bot.reply_to(message, "⚠️ ১ – ১০০০ এর মধ্যে সংখ্যা লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, _pw_projects, data); return
    data['max_projects'] = int(t)
    msg = bot.reply_to(message, "⏳ ধাপ ৪/৬ — মেয়াদ কত দিন? (সংখ্যা, যেমন: 30)")
    bot.register_next_step_handler(msg, _pw_days, data)


def _pw_days(message, data):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    t = _norm_num(message.text)
    if not t.isdigit() or not (1 <= int(t) <= 3650):
        msg = bot.reply_to(message, "⚠️ ১ – ৩৬৫০ এর মধ্যে সংখ্যা লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, _pw_days, data); return
    data['days'] = int(t)
    msg = bot.reply_to(message, f"💵 ধাপ ৫/৬ — প্ল্যানের দাম (রেট) কত টাকা? ({CURRENCY})")
    bot.register_next_step_handler(msg, _pw_price, data)


def _pw_price(message, data):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    try:
        price = float(_norm_num(message.text))
        if price < 0 or price > 10000000: raise ValueError
    except ValueError:
        msg = bot.reply_to(message, "⚠️ সঠিক দাম লিখুন (যেমন: 100) অথবা /cancel।")
        bot.register_next_step_handler(msg, _pw_price, data); return
    data['price'] = price
    msg = bot.reply_to(message, "🖼️ ধাপ ৬/৬ — প্ল্যানের ছবি পাঠান (Photo) অথবা স্কিপ করতে /skip")
    bot.register_next_step_handler(msg, _pw_photo, data)


def _pw_photo(message, data):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    photo_id = None
    if message.content_type == 'photo' and message.photo:
        photo_id = message.photo[-1].file_id
    elif (message.text or '').strip().lower() != '/skip':
        msg = bot.reply_to(message, "⚠️ ছবি পাঠান অথবা /skip লিখুন।")
        bot.register_next_step_handler(msg, _pw_photo, data); return
    plan_id = _db('INSERT INTO plans (name, price, days, max_projects, storage_mb, photo_id, active, created_at) '
                  'VALUES (?, ?, ?, ?, ?, ?, 1, ?)',
                  (data['name'], data['price'], data['days'], data['max_projects'], data['storage_mb'],
                   photo_id, datetime.now().isoformat()), write=True)
    bot.reply_to(message, "✅ *প্ল্যান তৈরি হয়েছে!*\n\n" +
                 _plan_text(data['name'], data['price'], data['days'], data['max_projects'], data['storage_mb']) +
                 f"\n🖼️ ছবি: {'আছে' if photo_id else 'নেই'}",
                 parse_mode='Markdown', reply_markup=create_plan_control_menu())


def ap_show_list(chat_id, message_id=None):
    rows = _db('SELECT id, name, price, days, active FROM plans ORDER BY id', fetch='all') or []
    markup = types.InlineKeyboardMarkup(row_width=1)
    for pid, name, price, days, active in rows:
        markup.add(make_colored_button(f"{'🟢' if active else '⚪'} {name} • {fmt_money(price)} • {days}d",
                                       callback_data=f'ap_view_{pid}', style='success' if active else 'primary'))
    markup.row(make_colored_button('🔙 Back', callback_data='plan_control', style='danger'))
    text = "📋 *Plan List*\n\nটাচ করে এডিট/ডিলিট করুন:" if rows else "📋 *Plan List*\n\nএখনো কোনো প্ল্যান নেই।"
    _show(chat_id, text, markup, message_id)


def ap_show_detail(chat_id, plan_id, message_id=None):
    row = _db('SELECT id, name, price, days, max_projects, storage_mb, photo_id, active FROM plans WHERE id = ?',
              (plan_id,), 'one')
    if not row:
        ap_show_list(chat_id, message_id); return
    pid, name, price, days, mp, st, photo_id, active = row
    text = (_plan_text(name, price, days, mp, st) +
            f"\n🖼️ ছবি: {'আছে' if photo_id else 'নেই'}\nStatus: {'🟢 Visible' if active else '⚪ Hidden'}")
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(make_colored_button('⚪ Hide' if active else '🟢 Show', callback_data=f'ap_toggle_{pid}', style='primary'),
          make_colored_button('🗑️ Delete', callback_data=f'ap_del_{pid}', style='danger'))
    m.row(make_colored_button('🔙 Back', callback_data='ap_list', style='danger'))
    _show(chat_id, text, m, message_id)


# ============================================================
# --- 👑 Admin Panel ---
# ============================================================
def admin_panel_text():
    pend = _db("SELECT COUNT(*) FROM deposits WHERE status = 'pending'", fetch='one')[0]
    plans_n = _db('SELECT COUNT(*) FROM plans WHERE active = 1', fetch='one')[0]
    return (f"👑 *Admin Panel*\n━━━━━━━━━━━━━━━\n"
            f"👥 Users: `{len(active_users)}`\n"
            f"🧾 Pending deposits: `{pend}`\n"
            f"📦 Active plans: `{plans_n}`\n"
            f"🔐 Bot: {'🔒 Locked' if bot_locked else '🟢 Open'}\n"
            f"⚡ Auto Hosting: {'🟢 ON' if auto_host_enabled else '🔴 OFF (Approve লাগবে)'}\n"
            f"━━━━━━━━━━━━━━━\n👇 একটি অপশন বেছে নিন")


def create_admin_panel():
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(B('📢 Force Join', callback_data='channel_add', style='primary'),
          B('📣 Broadcast', callback_data='broadcast', style='success'))
    m.row(B('📦 Plan Control', callback_data='plan_control', style='success'),
          B('👥 User Control', callback_data='user_management', style='primary'))
    m.row(B('💳 Deposit Control', callback_data='deposit_control', style='success'),
          B('🧾 Pending Deposits', callback_data='dep_pending', style='primary'))
    m.row(B('📤 Upload File', callback_data='upload', style='success'),
          B('📂 Check Files', callback_data='check_files', style='primary'))
    m.row(B('📋 Pending Files', callback_data='pending_files', style='primary'),
          B('🟢 Run All Scripts', callback_data='run_all_scripts', style='success'))
    m.row(B('💎 Subscriptions', callback_data='subscription', style='primary'),
          B('🛡️ Admins', callback_data='admins_menu', style='primary'))
    m.row(B('📊 Statistics', callback_data='stats', style='primary'),
          B('⚡ Bot Speed', callback_data='speed', style='success'))
    m.row(B('🔓 Unlock Bot' if bot_locked else '🔒 Lock Bot',
            callback_data='unlock_bot' if bot_locked else 'lock_bot',
            style='success' if bot_locked else 'danger'),
          B('📦 Manual Install', callback_data='manual_install', style='primary'))
    m.row(B('⚡ Auto Hosting: ' + ('ON ✅' if auto_host_enabled else 'OFF ❌'), callback_data='toggle_autohost', style='success' if auto_host_enabled else 'danger'))
    m.row(B('🎁 Refer System', callback_data='ref_admin', style='success'),
          B('🎨 Emoji Settings', callback_data='emo_admin', style='primary'))
    m.row(B('📁 Hosting Limit', callback_data='limit_admin', style='success'))
    m.row(B('🔙 Back to Main Menu', callback_data='back_to_main', style='danger'))
    return m


def show_limit_admin(chat_id, message_id=None):
    B = make_colored_button
    free_n = _limit_setting('free_user_limit', FREE_USER_LIMIT)
    prem_n = _limit_setting('premium_user_limit', SUBSCRIBED_USER_LIMIT)
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(B('➖ Free', callback_data='limit_free_dec', style='danger'),
          B('➕ Free', callback_data='limit_free_inc', style='success'))
    m.row(B('➖ Premium', callback_data='limit_prem_dec', style='danger'),
          B('➕ Premium', callback_data='limit_prem_inc', style='success'))
    m.row(B('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    _show(chat_id,
          "📁 *Hosting Limit*\n━━━━━━━━━━━━━━━\n"
          f"🆓 Free user: *{free_n}* টা bot\n"
          f"💎 Premium user: *{prem_n}* টা bot\n"
          "👑 Owner/Admin: Unlimited\n━━━━━━━━━━━━━━━\n"
          "➖ / ➕ চেপে limit কমান বা বাড়ান। 0 দিলে ওই user-রা hosting করতে পারবে না।",
          m, message_id)


# ============================================================
# --- 🎧 Support ---
# ============================================================
def show_support(chat_id, message_id=None):
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(B('💬 Chat with Owner', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}', style='success'),
          B('📢 Updates Channel', url=f'https://t.me/{UPDATES_CHANNEL.replace("@", "")}', style='primary'),
          B('📦 Manual Install', callback_data='manual_install', style='primary'),
          B('🔙 Back', callback_data='back_to_main', style='danger'))
    _show(chat_id,
          "🎧 *Support*\n━━━━━━━━━━━━━━━\n"
          "কোনো সমস্যা, প্রশ্ন বা পেমেন্ট নিয়ে সাহায্য লাগলে ওনারের সাথে যোগাযোগ করুন।\n\n"
          "📢 আপডেট ও নোটিশের জন্য আমাদের চ্যানেলে জয়েন থাকুন।",
          m, message_id)


# ============================================================
# --- Button / command entry points ---
# ============================================================
def _logic_plans(message):
    show_plans(message.chat.id, message.from_user.id)

def _logic_deposit(message):
    show_deposit_methods(message.chat.id, message.from_user.id)

def _logic_support(message):
    show_support(message.chat.id)

def _cmd_guard(message):
    if is_user_banned(message.from_user.id):
        bot.reply_to(message, "🚫 You are banned from using this bot.")
        return False
    return check_force_join(message)

@bot.message_handler(commands=['plans'])
def cmd_plans(message):
    if _cmd_guard(message): _logic_plans(message)

@bot.message_handler(commands=['deposit'])
def cmd_deposit(message):
    if _cmd_guard(message): _logic_deposit(message)

@bot.message_handler(commands=['support'])
def cmd_support(message):
    if _cmd_guard(message): _logic_support(message)


# ============================================================
# --- Callback router for everything above ---
# ============================================================
_ADMIN_EXACT = {'admins_menu', 'plan_control', 'deposit_control', 'ap_add', 'ap_list', 'pm_add', 'pm_list',
                'dep_pending', 'bal_add', 'limit_admin', 'limit_free_inc', 'limit_free_dec',
                'limit_prem_inc', 'limit_prem_dec'}
_ADMIN_PREFIX = ('ap_view_', 'ap_toggle_', 'ap_del_', 'ap_delok_', 'pm_view_', 'pm_toggle_', 'pm_del_',
                 'pm_delok_', 'dep_ok_', 'dep_no_')
_MEMBER_EXACT = {'plans', 'deposit', 'dep_hist', 'support'}
_MEMBER_PREFIX = ('plan_view_', 'plan_buy_', 'plan_pay_', 'dep_m_', 'dep_sent_')


def _handle_new_callbacks(call, data):
    """Returns True when the callback was handled here."""
    uid = call.from_user.id
    chat_id = call.message.chat.id
    mid = call.message.message_id

    if _handle_ref_callbacks(call, data) or _handle_emoji_callbacks(call, data) or _handle_pm_edit_callbacks(call, data) or _handle_button_emoji_callbacks(call, data):
        return True

    # ---------- member ----------
    if data in _MEMBER_EXACT or data.startswith(_MEMBER_PREFIX):
        if data == 'plans':
            _answer(call); show_plans(chat_id, uid, mid)
        elif data.startswith('plan_view_'):
            _answer(call); show_plan_detail(chat_id, uid, _tail_int(data), mid)
        elif data.startswith('plan_buy_'):
            _answer(call); show_plan_buy_confirm(chat_id, uid, _tail_int(data), mid)
        elif data.startswith('plan_pay_'):
            do_plan_purchase(call, _tail_int(data))
        elif data == 'deposit':
            _answer(call); show_deposit_methods(chat_id, uid, mid)
        elif data == 'dep_hist':
            _answer(call); show_deposit_history(chat_id, uid, mid)
        elif data.startswith('dep_m_'):
            deposit_ask_amount(call, _tail_int(data))
        elif data.startswith('dep_sent_'):
            _, _, m_id, amt = data.split('_')
            deposit_ask_trx(call, int(m_id), int(amt))
        elif data == 'support':
            _answer(call); show_support(chat_id, mid)
        return True

    # ---------- admin ----------
    if data in _ADMIN_EXACT or data.startswith(_ADMIN_PREFIX):
        if uid not in admin_ids:
            _answer(call, "⚠️ Admin permissions required.", True)
            return True
        if data == 'admins_menu':
            _answer(call); _show(chat_id, "🛡️ *Admins*\nManage admins.", create_admins_menu(), mid)
        elif data == 'plan_control':
            _answer(call); _show(chat_id, "📦 *Plan Control*\nপ্ল্যান তৈরি ও ম্যানেজ করুন।", create_plan_control_menu(), mid)
        elif data == 'deposit_control':
            _answer(call); _show(chat_id, "💳 *Deposit Control*\nপেমেন্ট মেথড, ডিপোজিট ও ব্যালেন্স।", create_deposit_control_menu(), mid)
        elif data == 'ap_add':
            ap_add_start(call)
        elif data == 'ap_list':
            _answer(call); ap_show_list(chat_id, mid)
        elif data.startswith('ap_view_'):
            _answer(call); ap_show_detail(chat_id, _tail_int(data), mid)
        elif data.startswith('ap_toggle_'):
            pid = _tail_int(data)
            _db('UPDATE plans SET active = 1 - active WHERE id = ?', (pid,), write=True)
            _answer(call, "✅ Updated"); ap_show_detail(chat_id, pid, mid)
        elif data.startswith('ap_delok_'):
            _db('DELETE FROM plans WHERE id = ?', (_tail_int(data),), write=True)
            _answer(call, "🗑️ Deleted"); ap_show_list(chat_id, mid)
        elif data.startswith('ap_del_'):
            pid = _tail_int(data); _answer(call)
            _show(chat_id, "🗑️ *এই প্ল্যানটি ডিলিট করবেন?*\n(যারা আগে কিনেছে তাদের চলমান প্ল্যান ঠিকই চলবে)",
                  _confirm_markup(f'ap_delok_{pid}', f'ap_view_{pid}', '🗑️ Yes, Delete', '❌ Cancel'), mid)
        elif data == 'pm_add':
            pm_add_start(call)
        elif data == 'pm_list':
            _answer(call); pm_show_list(chat_id, mid)
        elif data.startswith('pm_view_'):
            _answer(call); pm_show_detail(chat_id, _tail_int(data), mid)
        elif data.startswith('pm_toggle_'):
            pid = _tail_int(data)
            _db('UPDATE payment_methods SET active = 1 - active WHERE id = ?', (pid,), write=True)
            _answer(call, "✅ Updated"); pm_show_detail(chat_id, pid, mid)
        elif data.startswith('pm_delok_'):
            _db('DELETE FROM payment_methods WHERE id = ?', (_tail_int(data),), write=True)
            _answer(call, "🗑️ Deleted"); pm_show_list(chat_id, mid)
        elif data.startswith('pm_del_'):
            pid = _tail_int(data); _answer(call)
            _show(chat_id, "🗑️ *এই পেমেন্ট মেথডটি ডিলিট করবেন?*",
                  _confirm_markup(f'pm_delok_{pid}', f'pm_view_{pid}', '🗑️ Yes, Delete', '❌ Cancel'), mid)
        elif data == 'dep_pending':
            show_pending_deposits(call)
        elif data.startswith('dep_ok_'):
            approve_deposit_callback(call, _tail_int(data))
        elif data.startswith('dep_no_'):
            reject_deposit_callback(call, _tail_int(data))
        elif data == 'bal_add':
            bal_add_start(call)
        elif data == 'limit_admin':
            _answer(call); show_limit_admin(chat_id, mid)
        elif data in ('limit_free_inc', 'limit_free_dec', 'limit_prem_inc', 'limit_prem_dec'):
            _key = 'free_user_limit' if 'free' in data else 'premium_user_limit'
            _def = FREE_USER_LIMIT if 'free' in data else SUBSCRIBED_USER_LIMIT
            _cur = _limit_setting(_key, _def)
            _new = max(0, _cur + (1 if data.endswith('_inc') else -1))
            _db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (_key, str(_new)), write=True)
            _answer(call, f"✅ Limit: {_new}")
            show_limit_admin(chat_id, mid)
        return True

    return False


# ============================================================
# --- 🎁 REFER SYSTEM ---
# Admin controls (Admin Panel -> Refer System):
#   * reward per ACTIVE referral (fixed amount)
#   * commission % of every approved deposit of the referred friend
#   * how many plans the friend must buy to become ACTIVE (0 = active immediately)
#   * on / off
# ============================================================
_REF_DEFAULTS = {'ref_enabled': '1', 'ref_reward': '0', 'ref_percent': '0', 'ref_plans': '0', 'ref_need_deposit': '1'}


def _ref_get(key):
    row = _db('SELECT value FROM settings WHERE key = ?', (key,), 'one')
    return row[0] if row and row[0] is not None else _REF_DEFAULTS[key]


def _ref_set(key, value):
    _db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (key, str(value)), write=True)


def _ref_cfg():
    try: reward = max(0.0, float(_ref_get('ref_reward')))
    except Exception: reward = 0.0
    try: percent = min(100.0, max(0.0, float(_ref_get('ref_percent'))))
    except Exception: percent = 0.0
    try: plans = max(0, int(float(_ref_get('ref_plans'))))
    except Exception: plans = 1
    return {'enabled': _ref_get('ref_enabled') == '1', 'reward': reward, 'percent': percent, 'plans': plans,
            'need_deposit': _ref_get('ref_need_deposit') == '1'}


def _ref_need_text(cfg):
    parts = []
    if cfg['need_deposit']: parts.append("বন্ধু ডিপোজিট করলে")
    if cfg['plans'] > 0: parts.append(f"বন্ধু {cfg['plans']}টি প্ল্যান কিনলে")
    return " এবং ".join(parts) + " রেফার অ্যাক্টিভ হবে" if parts else "বন্ধু জয়েন করলেই রেফার অ্যাক্টিভ হবে"


def _ref_exec(sql, params=()):
    """write + return rowcount"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute(sql, params)
            conn.commit()
            return c.rowcount
        finally:
            conn.close()


def init_referral_db():
    _db('''CREATE TABLE IF NOT EXISTS referrals
           (referred_id INTEGER PRIMARY KEY, referrer_id INTEGER, created_at TEXT,
            active INTEGER DEFAULT 0, activated_at TEXT, plans_bought INTEGER DEFAULT 0,
            reward_paid REAL DEFAULT 0, commission_total REAL DEFAULT 0)''', write=True)
    _db('CREATE INDEX IF NOT EXISTS idx_referrals_referrer ON referrals (referrer_id)', write=True)


_REF_BOT_USERNAME = {}


def _ref_link(user_id):
    if 'u' not in _REF_BOT_USERNAME:
        try: _REF_BOT_USERNAME['u'] = bot.get_me().username
        except Exception: return None
    return f"https://t.me/{_REF_BOT_USERNAME['u']}?start=ref_{user_id}"


def _ref_notify(user_id, text):
    try: bot.send_message(user_id, text, parse_mode='Markdown')
    except Exception as e: logger.warning(f"Referral notify failed for {user_id}: {e}")


# ---------- capture /start ref_<id> ----------
def _ref_capture_start(message):
    try:
        parts = (message.text or '').split(maxsplit=1)
        if len(parts) < 2 or not parts[1].startswith('ref_'): return
        referrer = int(parts[1][4:].strip())
        uid = message.from_user.id
        cfg = _ref_cfg()
        if not cfg['enabled'] or referrer == uid: return
        if uid in active_users or uid in user_files: return                 # not a new user
        if _db('SELECT 1 FROM referrals WHERE referred_id = ?', (uid,), 'one'): return
        if _db('SELECT 1 FROM wallets WHERE user_id = ? AND balance > 0', (uid,), 'one'): return
        if not (referrer in active_users or referrer in user_files or
                _db('SELECT 1 FROM wallets WHERE user_id = ?', (referrer,), 'one')): return
        _db('INSERT OR IGNORE INTO referrals (referred_id, referrer_id, created_at) VALUES (?, ?, ?)',
            (uid, referrer, datetime.now().isoformat()), write=True)
        name = _mdv1(message.from_user.first_name or 'User')
        _ref_try_activate(uid)
        if not _db('SELECT active FROM referrals WHERE referred_id = ?', (uid,), 'one')[0]:
            _ref_notify(referrer, f"🎁 *নতুন রেফার!*\n👤 {name} আপনার লিংকে জয়েন করেছে।\n"
                                  f"⏳ {_ref_need_text(cfg)} ও আপনি *{fmt_money(cfg['reward'])}* পাবেন।")
    except Exception as e:
        logger.error(f"Referral capture error: {e}")


# ---------- activation / payouts ----------
def _ref_try_activate(referred_id):
    cfg = _ref_cfg()
    row = _db('SELECT referrer_id, active, plans_bought, deposited FROM referrals WHERE referred_id = ?', (referred_id,), 'one')
    if not row or row[1] or not cfg['enabled'] or row[2] < cfg['plans']: return
    if cfg['need_deposit'] and not row[3]: return
    if not _ref_exec("UPDATE referrals SET active = 1, activated_at = ?, reward_paid = ? WHERE referred_id = ? AND active = 0",
                     (datetime.now().isoformat(), cfg['reward'], referred_id)): return
    if cfg['reward'] > 0:
        adjust_balance(row[0], cfg['reward'])
    _ref_notify(row[0], f"✅ *রেফার অ্যাক্টিভ!*\n🆔 `{referred_id}` অ্যাক্টিভ রেফার হয়েছে।\n"
                        f"💰 রিওয়ার্ড: *{fmt_money(cfg['reward'])}*  ➕ ব্যালেন্সে যোগ হয়েছে।")


def _ref_activate_pending():
    """after the admin lowers the required plans: activate everyone who now qualifies"""
    for (rid,) in (_db('SELECT referred_id FROM referrals WHERE active = 0', fetch='all') or []):
        _ref_try_activate(rid)


def _ref_on_plan_purchase(user_id):
    if _ref_exec('UPDATE referrals SET plans_bought = plans_bought + 1 WHERE referred_id = ?', (user_id,)):
        _ref_try_activate(user_id)


def _ref_on_deposit(user_id, amount):
    cfg = _ref_cfg()
    row = _db('SELECT referrer_id FROM referrals WHERE referred_id = ?', (user_id,), 'one')
    if not row or not cfg['enabled']: return
    _ref_exec('UPDATE referrals SET deposited = 1 WHERE referred_id = ?', (user_id,))
    _ref_try_activate(user_id)
    if cfg['percent'] <= 0: return
    bonus = round(float(amount) * cfg['percent'] / 100.0, 2)
    if bonus <= 0: return
    adjust_balance(row[0], bonus)
    _ref_exec('UPDATE referrals SET commission_total = commission_total + ? WHERE referred_id = ?', (bonus, user_id))
    _ref_notify(row[0], f"💸 *রেফার কমিশন!*\n🆔 `{user_id}` *{fmt_money(amount)}* ডিপোজিট করেছে।\n"
                        f"💰 আপনি পেলেন *{fmt_money(bonus)}* ({cfg['percent']:g}%)।")


# hook into plan purchase + deposit approval (originals stay untouched)
_purchase_plan_original = purchase_plan
def purchase_plan(user_id, plan_id):
    res = _purchase_plan_original(user_id, plan_id)
    try:
        if isinstance(res, dict) and res.get('status') == 'ok':
            _ref_on_plan_purchase(user_id)
    except Exception as e:
        logger.error(f"Referral plan hook error: {e}")
    return res

_decide_deposit_original = decide_deposit
def decide_deposit(dep_id, admin_id, approve, reason=None):
    res = _decide_deposit_original(dep_id, admin_id, approve, reason)
    try:
        if approve and res and res[0] == 'ok' and res[1]:
            _ref_on_deposit(res[1][0], res[1][1])
    except Exception as e:
        logger.error(f"Referral deposit hook error: {e}")
    return res


# ---------- member screen ----------
def show_refer(chat_id, user_id, message_id=None):
    cfg = _ref_cfg()
    B = make_colored_button
    if not cfg['enabled']:
        m = types.InlineKeyboardMarkup(); m.add(B('🔙 Back', callback_data='back_to_main', style='danger'))
        _show(chat_id, "🎁 *Refer & Earn*\n━━━━━━━━━━━━━━━\nরেফার সিস্টেম এখন বন্ধ আছে।", m, message_id); return
    link = _ref_link(user_id) or "(লিংক তৈরি করা যায়নি, একটু পরে চেষ্টা করুন)"
    tot, act, rew, com = _db('SELECT COUNT(*), COALESCE(SUM(active),0), COALESCE(SUM(reward_paid),0), '
                             'COALESCE(SUM(commission_total),0) FROM referrals WHERE referrer_id = ?', (user_id,), 'one')
    need = _ref_need_text(cfg)
    text = (f"🎁 *Refer & Earn*\n━━━━━━━━━━━━━━━\n"
            f"💰 প্রতি অ্যাক্টিভ রেফারে: *{fmt_money(cfg['reward'])}*\n"
            f"💸 বন্ধুর প্রতি ডিপোজিটে: *{cfg['percent']:g}%* কমিশন\n"
            f"✅ শর্ত: {need}\n\n"
            f"🔗 *আপনার রেফার লিংক:*\n`{link}`\n\n"
            f"📊 *আপনার রেফার*\n"
            f"👥 মোট: *{tot}*  ✅ অ্যাক্টিভ: *{act}*  ⏳ পেন্ডিং: *{tot - act}*\n"
            f"💰 রিওয়ার্ড: *{fmt_money(rew)}*  💸 কমিশন: *{fmt_money(com)}*\n"
            f"💼 মোট আয়: *{fmt_money(rew + com)}*")
    m = types.InlineKeyboardMarkup(row_width=1)
    if _ref_link(user_id):
        m.add(B('🔗 Share Link', url=f"https://t.me/share/url?url={link}", style='success'))
    m.add(B('📋 My Referrals', callback_data='ref_list', style='primary'),
          B('🔙 Back', callback_data='back_to_main', style='danger'))
    _show(chat_id, text, m, message_id)


def show_my_referrals(chat_id, user_id, message_id=None):
    rows = _db('SELECT referred_id, active, plans_bought, reward_paid, commission_total, deposited FROM referrals '
               'WHERE referrer_id = ? ORDER BY created_at DESC LIMIT 20', (user_id,), 'all') or []
    cfg = _ref_cfg()
    lines = ["📋 *My Referrals* (সর্বশেষ ২০)\n━━━━━━━━━━━━━━━"]
    for rid, active, pb, rw, cm, dp in rows:
        wait = []
        if cfg['need_deposit'] and not dp: wait.append("ডিপোজিট বাকি")
        if pb < cfg['plans']: wait.append(f"প্ল্যান {pb}/{cfg['plans']}")
        st = "✅ Active" if active else "⏳ Pending" + (f" ({', '.join(wait)})" if wait else "")
        lines.append(f"🆔 `{rid}` — {st} — 💰 {fmt_money(rw + cm)}")
    if not rows: lines.append("এখনো কেউ আপনার লিংকে জয়েন করেনি।")
    m = types.InlineKeyboardMarkup(); m.add(make_colored_button('🔙 Back', callback_data='refer', style='danger'))
    _show(chat_id, "\n".join(lines), m, message_id)


def _logic_refer(message):
    show_refer(message.chat.id, message.from_user.id)

@bot.message_handler(commands=['refer'])
def cmd_refer(message):
    if _cmd_guard(message): _logic_refer(message)


# ---------- admin screen ----------
def create_ref_admin_menu():
    cfg = _ref_cfg(); B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(B(f"💰 Reward per Refer: {fmt_money(cfg['reward'])}", callback_data='ref_set_reward', style='primary'),
          B(f"💸 Deposit Commission: {cfg['percent']:g}%", callback_data='ref_set_percent', style='primary'),
          B('🟢 Deposit needed to be Active: ON' if cfg['need_deposit'] else '🔴 Deposit needed to be Active: OFF',
            callback_data='ref_toggle_dep', style='success' if cfg['need_deposit'] else 'danger'),
          B(f"🛒 Plans needed to be Active: {cfg['plans']}", callback_data='ref_set_plans', style='primary'),
          B('🔴 Turn OFF Refer System' if cfg['enabled'] else '🟢 Turn ON Refer System', callback_data='ref_toggle',
            style='danger' if cfg['enabled'] else 'success'),
          B('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    return m


def show_ref_admin(chat_id, message_id=None):
    cfg = _ref_cfg()
    tot, act, rew, com = _db('SELECT COUNT(*), COALESCE(SUM(active),0), COALESCE(SUM(reward_paid),0), '
                             'COALESCE(SUM(commission_total),0) FROM referrals', fetch='one')
    plans_txt = f"{cfg['plans']}টি প্ল্যান" if cfg['plans'] else "০ (লাগবে না)"
    _show(chat_id,
          f"🎁 *Refer System* — {'🟢 ON' if cfg['enabled'] else '🔴 OFF'}\n━━━━━━━━━━━━━━━\n"
          f"💰 প্রতি অ্যাক্টিভ রেফারে রিওয়ার্ড: *{fmt_money(cfg['reward'])}*\n"
          f"💸 বন্ধুর প্রতি ডিপোজিটে কমিশন: *{cfg['percent']:g}%*\n"
          f"💳 অ্যাক্টিভ হতে ডিপোজিট লাগবে: *{'হ্যাঁ' if cfg['need_deposit'] else 'না'}*\n"
          f"🛒 অ্যাক্টিভ হতে প্ল্যান কিনতে হবে: *{plans_txt}*\n"
          f"✅ ফলাফল: {_ref_need_text(cfg)}\n\n"
          f"📊 মোট রেফার: *{tot}*  ✅ অ্যাক্টিভ: *{act}*\n"
          f"💰 রিওয়ার্ড দেওয়া হয়েছে: *{fmt_money(rew)}*\n"
          f"💸 কমিশন দেওয়া হয়েছে: *{fmt_money(com)}*\n\n"
          f"নিচের বাটনে চাপ দিয়ে পরিবর্তন করুন।", create_ref_admin_menu(), message_id)


_REF_PROMPTS = {
    'ref_set_reward': ("💰 প্রতি অ্যাক্টিভ রেফারে কত টাকা দিবেন? (সংখ্যা লিখুন, যেমন 5)", 'ref_reward'),
    'ref_set_percent': ("💸 বন্ধুর প্রতি ডিপোজিটের কত শতাংশ রেফারার পাবে? (0–100, যেমন 5)", 'ref_percent'),
    'ref_set_plans': ("🛒 রেফার অ্যাক্টিভ হতে বন্ধুকে কয়টি প্ল্যান কিনতে হবে? (0 = জয়েন করলেই অ্যাক্টিভ, 1, 2 ...)", 'ref_plans'),
}


def _ref_ask(call, data):
    _answer(call)
    msg = bot.send_message(call.message.chat.id, _REF_PROMPTS[data][0] + "\n/cancel দিলে বাতিল।")
    bot.register_next_step_handler(msg, _ref_receive, data)


def _ref_receive(message, data):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    key = _REF_PROMPTS[data][1]
    try:
        val = float(_norm_num(message.text))
        if val < 0: raise ValueError
        if key == 'ref_percent' and val > 100: raise ValueError
        if key == 'ref_plans':
            if val != int(val) or val > 50: raise ValueError
            val = int(val)
    except Exception:
        msg = bot.reply_to(message, "⚠️ সঠিক সংখ্যা লিখুন অথবা /cancel।")
        bot.register_next_step_handler(msg, _ref_receive, data); return
    _ref_set(key, val)
    if key == 'ref_plans': _ref_activate_pending()
    bot.reply_to(message, "✅ সেভ হয়েছে!")
    show_ref_admin(message.chat.id)


_REF_ADMIN_EXACT = {'ref_admin', 'ref_toggle', 'ref_toggle_dep', 'ref_set_reward', 'ref_set_percent', 'ref_set_plans'}


def _handle_ref_callbacks(call, data):
    chat_id, mid, uid = call.message.chat.id, call.message.message_id, call.from_user.id
    if data in ('refer', 'ref_list'):
        _answer(call)
        (show_refer if data == 'refer' else show_my_referrals)(chat_id, uid, mid)
        return True
    if data in _REF_ADMIN_EXACT:
        if uid not in admin_ids:
            _answer(call, "⚠️ Admin permissions required.", True); return True
        if data == 'ref_admin':
            _answer(call); show_ref_admin(chat_id, mid)
        elif data == 'ref_toggle_dep':
            _ref_set('ref_need_deposit', '0' if _ref_cfg()['need_deposit'] else '1')
            _ref_activate_pending()
            _answer(call, "✅ Updated"); show_ref_admin(chat_id, mid)
        elif data == 'ref_toggle':
            _ref_set('ref_enabled', '0' if _ref_cfg()['enabled'] else '1')
            _answer(call, "✅ Updated"); show_ref_admin(chat_id, mid)
        else:
            _ref_ask(call, data)
        return True
    return False



# ============================================================
# --- 🎨 EMOJI SETTINGS (Admin Panel -> Emoji Settings) ---
# Change any premium emoji used in buttons and messages without touching the code.
# ============================================================
import json as _json

_PE_USED = []        # [(emoji_char, times_used_in_code)] shown in the admin list
_EMO_PAGE = 10


def _pe_build_used():
    try:
        with open(__file__, encoding='utf8') as fh:
            src = fh.read()
        src = src[src.index('# ===== END PREMIUM EMOJI LAYER'):]       # ignore the emoji table itself
        counts = {}
        for mt in _PE_RE.finditer(src):
            k = _pe_norm(mt.group(1))
            counts[k] = counts.get(k, 0) + 1
        used = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    except Exception:
        used = [(k, 0) for k in sorted(PREMIUM_EMOJI)]
    _PE_USED[:] = used


def _pe_load_overrides():
    """called at startup: apply the emoji IDs the admin changed earlier"""
    _pe_build_used()
    try:
        row = _db("SELECT value FROM settings WHERE key = 'emoji_overrides'", fetch='one')
        for ch, eid in (_json.loads(row[0]) if row and row[0] else {}).items():
            if ch in PREMIUM_EMOJI and str(eid).isdigit():
                PREMIUM_EMOJI[ch] = str(eid)
    except Exception as e:
        logger.error(f"Could not load emoji overrides: {e}")


def _pe_save_overrides():
    diff = {k: v for k, v in PREMIUM_EMOJI.items() if _PE_DEFAULTS.get(k) != v}
    _db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('emoji_overrides', _json.dumps(diff)), write=True)


def _emo_chr(i):
    return _PE_USED[i][0] if 0 <= i < len(_PE_USED) else None


def show_emoji_hub(chat_id, message_id=None):
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(B('🔘 Button Emojis (one by one)', callback_data='ebt_p_0', style='success'),
          B('🎨 All Emojis (change everywhere)', callback_data='emo_all', style='primary'),
          B('🔙 Back to Admin Panel', callback_data='admin_panel', style='danger'))
    _show(chat_id, "🎨 *Emoji Settings*\n━━━━━━━━━━━━━━━\n"
                   "🔘 *Button Emojis* — প্রতিটা বাটনের প্রিমিয়াম ইমোজি আলাদা আলাদা করে বদলানো, যোগ করা বা মুছে ফেলা।\n"
                   "🎨 *All Emojis* — একটা ইমোজি বদলালে বটের সব বাটন ও মেসেজে একসাথে বদলাবে।", m, message_id)


def show_emoji_list(chat_id, page=0, message_id=None):
    if not _PE_USED: _pe_build_used()
    pages = max(1, (len(_PE_USED) + _EMO_PAGE - 1) // _EMO_PAGE)
    page = max(0, min(page, pages - 1))
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=2)
    chunk = _PE_USED[page * _EMO_PAGE:(page + 1) * _EMO_PAGE]
    btns = []
    for off, (ch, n) in enumerate(chunk):
        changed = PREMIUM_EMOJI.get(ch) != _PE_DEFAULTS.get(ch)
        btns.append(B(f"{ch} Used {n}x{' • changed' if changed else ''}",
                      callback_data=f'emo_e_{page * _EMO_PAGE + off}', style='success' if changed else 'primary'))
    m.add(*btns)
    nav = []
    if page > 0: nav.append(B('⬅️ Prev', callback_data=f'emo_p_{page - 1}', style='primary'))
    if page < pages - 1: nav.append(B('Next ➡️', callback_data=f'emo_p_{page + 1}', style='primary'))
    if nav: m.row(*nav)
    m.row(B('🔄 Reset ALL to default', callback_data='emo_rstall', style='danger'))
    m.row(B('🔙 Back', callback_data='emo_admin', style='danger'))
    _show(chat_id, f"🎨 *Emoji Settings*  ({page + 1}/{pages})\n━━━━━━━━━━━━━━━\n"
                   "যে ইমোজিটা বদলাতে চান তার বাটনে চাপ দিন। বদলালে বটের *সব বাটন ও মেসেজে* ওই ইমোজি বদলে যাবে।\n"
                   "🟢 সবুজ = আপনি বদলেছেন।", m, message_id)


def show_emoji_edit(chat_id, idx, message_id=None):
    ch = _emo_chr(idx)
    if ch is None:
        show_emoji_list(chat_id, 0, message_id); return
    B = make_colored_button
    cur, dfl = PREMIUM_EMOJI.get(ch), _PE_DEFAULTS.get(ch)
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(B('✏️ Change this emoji', callback_data=f'emo_c_{idx}', style='success'),
          B('🔄 Reset to default', callback_data=f'emo_r_{idx}', style='danger'),
          B('🔙 Back', callback_data=f'emo_p_{idx // _EMO_PAGE}', style='primary'))
    _show(chat_id, f"🎨 *Emoji:* {ch}\n━━━━━━━━━━━━━━━\n🆔 এখনকার ID: `{cur}`\n"
                   f"📌 ডিফল্ট ID: `{dfl}`{'' if cur != dfl else '  (বদলানো হয়নি)'}", m, message_id)


def _emo_extract_id(message):
    for e in (getattr(message, 'entities', None) or []):
        if getattr(e, 'type', '') == 'custom_emoji' and getattr(e, 'custom_emoji_id', None):
            return str(e.custom_emoji_id)
    st = getattr(message, 'sticker', None)
    if st is not None and getattr(st, 'custom_emoji_id', None):
        return str(st.custom_emoji_id)
    t = _norm_num(getattr(message, 'text', None) or '')
    return t if t.isdigit() and 10 <= len(t) <= 25 else None


def _emo_receive(message, idx):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    ch = _emo_chr(idx)
    eid = _emo_extract_id(message)
    if ch is None: return
    ok = bool(eid)
    if ok:
        try:
            ok = bool(bot.get_custom_emoji_stickers([eid]))
        except telebot.apihelper.ApiTelegramException:
            ok = False
        except Exception:
            ok = True          # network hiccup: trust the ID
    if not ok:
        msg = bot.reply_to(message, "⚠️ প্রিমিয়াম ইমোজি পাওয়া যায়নি। শুধু একটা প্রিমিয়াম ইমোজি পাঠান (বা সঠিক ID লিখুন) অথবা /cancel।")
        bot.register_next_step_handler(msg, _emo_receive, idx); return
    PREMIUM_EMOJI[ch] = eid
    _pe_save_overrides()
    bot.reply_to(message, "✅ ইমোজি বদলানো হয়েছে! নতুন মেসেজ ও বাটনে এটাই দেখাবে।\n"
                          "(আগের পাঠানো মেনুতে পুরোনোটা থাকবে, /start দিলে নতুন কিবোর্ড আসবে।)")
    show_emoji_edit(message.chat.id, idx)


def _handle_emoji_callbacks(call, data):
    if not data.startswith('emo_') and data != 'emo_admin':
        return False
    chat_id, mid, uid = call.message.chat.id, call.message.message_id, call.from_user.id
    if uid not in admin_ids:
        _answer(call, "⚠️ Admin permissions required.", True); return True
    if data == 'emo_admin':
        _answer(call); show_emoji_hub(chat_id, mid)
    elif data == 'emo_all':
        _answer(call); show_emoji_list(chat_id, 0, mid)
    elif data.startswith('emo_p_'):
        _answer(call); show_emoji_list(chat_id, _tail_int(data), mid)
    elif data.startswith('emo_e_'):
        _answer(call); show_emoji_edit(chat_id, _tail_int(data), mid)
    elif data.startswith('emo_c_'):
        _answer(call)
        idx = _tail_int(data)
        msg = bot.send_message(chat_id, f"🎨 {_emo_chr(idx)} এর জায়গায় যে *প্রিমিয়াম ইমোজি* বসাতে চান সেটা পাঠান "
                                        "(শুধু ইমোজিটা), অথবা ইমোজির ID লিখুন।\n/cancel দিলে বাতিল।", parse_mode='Markdown')
        bot.register_next_step_handler(msg, _emo_receive, idx)
    elif data.startswith('emo_r_'):
        idx = _tail_int(data); ch = _emo_chr(idx)
        if ch: PREMIUM_EMOJI[ch] = _PE_DEFAULTS[ch]; _pe_save_overrides()
        _answer(call, "✅ ডিফল্টে ফিরেছে"); show_emoji_edit(chat_id, idx, mid)
    elif data == 'emo_rstall':
        _answer(call)
        _show(chat_id, "🔄 *সব ইমোজি ডিফল্টে ফিরিয়ে দিবেন?*", _confirm_markup('emo_rstallok', 'emo_admin', '🔄 Yes, Reset', '❌ Cancel'), mid)
    elif data == 'emo_rstallok':
        PREMIUM_EMOJI.update(_PE_DEFAULTS); _pe_save_overrides()
        _answer(call, "✅ সব ডিফল্টে ফিরেছে"); show_emoji_list(chat_id, 0, mid)
    return True



# ============================================================
# --- 🔘 PER-BUTTON EMOJIS (Admin Panel -> Emoji Settings -> Button Emojis) ---
# Change / add / delete the premium emoji of ONE button at a time.
# ============================================================
import ast as _ast

_BTN_LIST = []        # [(label, default_emoji_char_or_None)] - every fixed button label found in the code
_BTN_PAGE = 8


def _btn_scan():
    """collect every fixed button label from the source (buttons, reply keyboard layout, button map)"""
    found = {}

    def add(txt):
        if not isinstance(txt, str) or '{' in txt: return
        m = _PE_LEAD_RE.match(txt)
        label = txt[m.end():].strip() if m else txt.strip()
        if not label or len(label) > 40 or label.startswith('/'): return
        if label not in found or (m and not found[label]):
            found[label] = _pe_norm(m.group(1)) if m else found.get(label)

    def simple(node):
        # only literal labels (also both sides of  'A' if x else 'B')
        if isinstance(node, _ast.Constant): add(node.value)
        elif isinstance(node, _ast.IfExp): simple(node.body); simple(node.orelse)

    def consts(node):
        if isinstance(node, _ast.JoinedStr): return
        for c in _ast.walk(node):
            if isinstance(c, _ast.Constant) and isinstance(c.value, str): add(c.value)

    try:
        with open(__file__, encoding='utf8') as fh:
            tree = _ast.parse(fh.read())
    except Exception as e:
        logger.error(f"Button scan failed: {e}"); return
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, _ast.Name) else getattr(fn, 'attr', '')
            if name in ('B', 'make_colored_button', 'make_reply_button', 'InlineKeyboardButton', 'KeyboardButton'):
                if node.args: simple(node.args[0])
                for kw in node.keywords:
                    if kw.arg == 'text': simple(kw.value)
        elif isinstance(node, _ast.Assign):
            names = {t.id for t in node.targets if isinstance(t, _ast.Name)}
            if names & {'COMMAND_BUTTONS_LAYOUT_USER_SPEC', 'BUTTON_TEXT_TO_LOGIC', 'REPLY_BUTTON_STYLES'}:
                v = node.value
                if isinstance(v, _ast.Dict):
                    for k in v.keys: consts(k)
                else:
                    consts(v)
    _BTN_LIST[:] = sorted(found.items(), key=lambda kv: kv[0].lower())


def _btn_load():
    _btn_scan()
    try:
        row = _db("SELECT value FROM settings WHERE key = 'button_emoji_overrides'", fetch='one')
        _BTN_OVERRIDES.clear()
        _BTN_OVERRIDES.update({k: str(v) for k, v in (_json.loads(row[0]) if row and row[0] else {}).items()})
    except Exception as e:
        logger.error(f"Could not load button emoji overrides: {e}")


def _btn_save():
    _db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('button_emoji_overrides', _json.dumps(_BTN_OVERRIDES)), write=True)


def _btn_effective(label, default_char):
    """-> (emoji_id or None, state) state: 'default' | 'changed' | 'removed' | 'added'"""
    ov = _BTN_OVERRIDES.get(label)
    if ov == 'off': return None, 'removed'
    if ov: return ov, ('changed' if default_char else 'added')
    return (_pe_id(default_char) if default_char else None), 'default'


def show_button_list(chat_id, page=0, message_id=None):
    pages = max(1, (len(_BTN_LIST) + _BTN_PAGE - 1) // _BTN_PAGE)
    page = max(0, min(page, pages - 1))
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=1)
    for off, (label, ch) in enumerate(_BTN_LIST[page * _BTN_PAGE:(page + 1) * _BTN_PAGE]):
        eid, state = _btn_effective(label, ch)
        tag = {'default': '', 'changed': ' • changed', 'removed': ' • no emoji', 'added': ' • added'}[state]
        kw = {'icon_custom_emoji_id': eid} if eid else {}
        m.add(B(label + tag, callback_data=f'ebt_e_{page * _BTN_PAGE + off}',
                style='success' if state != 'default' else 'primary', **kw))
    nav = []
    if page > 0: nav.append(B('⬅️ Prev', callback_data=f'ebt_p_{page - 1}', style='primary'))
    if page < pages - 1: nav.append(B('Next ➡️', callback_data=f'ebt_p_{page + 1}', style='primary'))
    if nav: m.row(*nav)
    m.row(B('🔄 Reset ALL buttons', callback_data='ebt_rstall', style='danger'))
    m.row(B('🔙 Back', callback_data='emo_admin', style='danger'))
    _show(chat_id, f"🔘 *Button Emojis*  ({page + 1}/{pages})\n━━━━━━━━━━━━━━━\n"
                   "যে বাটনের ইমোজি বদলাতে, যোগ করতে বা মুছতে চান তাতে চাপ দিন। শুধু ওই একটা বাটনই বদলাবে।\n"
                   "🟢 সবুজ = আপনি বদলেছেন।", m, message_id)


def show_button_edit(chat_id, idx, message_id=None):
    if not (0 <= idx < len(_BTN_LIST)):
        show_button_list(chat_id, 0, message_id); return
    label, ch = _BTN_LIST[idx]
    eid, state = _btn_effective(label, ch)
    B = make_colored_button
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(B('✏️ Change emoji' if eid else '➕ Add emoji', callback_data=f'ebt_c_{idx}', style='success'))
    if eid:
        m.add(B('🗑️ Delete emoji', callback_data=f'ebt_d_{idx}', style='danger'))
    if state != 'default':
        m.add(B('🔄 Reset to default', callback_data=f'ebt_r_{idx}', style='primary'))
    m.add(B('🔙 Back', callback_data=f'ebt_p_{idx // _BTN_PAGE}', style='primary'))
    shown = f"{ch} " if (ch and eid and not _BTN_OVERRIDES.get(label)) else ""
    _show(chat_id, f"🔘 *Button:* {_mdv1(label)}\n━━━━━━━━━━━━━━━\n"
                   f"🎨 এখনকার ইমোজি: {('`' + eid + '`') if eid else 'নেই'}\n"
                   f"📌 ডিফল্ট: {ch if ch else 'নেই'}", m, message_id)


def _btn_receive(message, idx):
    if message.from_user.id not in admin_ids: return
    if _flow_abort(message): return
    if not (0 <= idx < len(_BTN_LIST)): return
    eid = _emo_extract_id(message)
    ok = bool(eid)
    if ok:
        try: ok = bool(bot.get_custom_emoji_stickers([eid]))
        except telebot.apihelper.ApiTelegramException: ok = False
        except Exception: ok = True
    if not ok:
        msg = bot.reply_to(message, "⚠️ প্রিমিয়াম ইমোজি পাওয়া যায়নি। শুধু একটা প্রিমিয়াম ইমোজি পাঠান (বা সঠিক ID লিখুন) অথবা /cancel।")
        bot.register_next_step_handler(msg, _btn_receive, idx); return
    _BTN_OVERRIDES[_BTN_LIST[idx][0]] = eid
    _btn_save()
    bot.reply_to(message, "✅ বাটনের ইমোজি সেভ হয়েছে! নতুন কিবোর্ডে দেখাতে /start দিন।")
    show_button_edit(message.chat.id, idx)


def _handle_button_emoji_callbacks(call, data):
    if not data.startswith('ebt_'):
        return False
    chat_id, mid, uid = call.message.chat.id, call.message.message_id, call.from_user.id
    if uid not in admin_ids:
        _answer(call, "⚠️ Admin permissions required.", True); return True
    if data.startswith('ebt_p_'):
        _answer(call); show_button_list(chat_id, _tail_int(data), mid)
    elif data.startswith('ebt_e_'):
        _answer(call); show_button_edit(chat_id, _tail_int(data), mid)
    elif data.startswith('ebt_c_'):
        _answer(call); idx = _tail_int(data)
        msg = bot.send_message(chat_id, f"🔘 *{_mdv1(_BTN_LIST[idx][0])}* বাটনের জন্য নতুন *প্রিমিয়াম ইমোজি* পাঠান "
                                        "(শুধু ইমোজিটা), অথবা ইমোজির ID লিখুন।\n/cancel দিলে বাতিল।", parse_mode='Markdown')
        bot.register_next_step_handler(msg, _btn_receive, idx)
    elif data.startswith('ebt_d_'):
        idx = _tail_int(data)
        _BTN_OVERRIDES[_BTN_LIST[idx][0]] = 'off'; _btn_save()
        _answer(call, "🗑️ ইমোজি মুছে ফেলা হয়েছে"); show_button_edit(chat_id, idx, mid)
    elif data.startswith('ebt_r_'):
        idx = _tail_int(data)
        _BTN_OVERRIDES.pop(_BTN_LIST[idx][0], None); _btn_save()
        _answer(call, "✅ ডিফল্টে ফিরেছে"); show_button_edit(chat_id, idx, mid)
    elif data == 'ebt_rstall':
        _answer(call)
        _show(chat_id, "🔄 *সব বাটনের ইমোজি ডিফল্টে ফিরিয়ে দিবেন?*",
              _confirm_markup('ebt_rstallok', 'ebt_p_0', '🔄 Yes, Reset', '❌ Cancel'), mid)
    elif data == 'ebt_rstallok':
        _BTN_OVERRIDES.clear(); _btn_save()
        _answer(call, "✅ সব ডিফল্টে ফিরেছে"); show_button_list(chat_id, 0, mid)
    return True



# ============================================================
# --- ⏰ Plan expiry watcher (stops bots when a plan ends) ---
# ============================================================
def plan_expiry_watcher():
    while True:
        try:
            now = datetime.now()
            # 1) stop running bots of members who no longer have a plan
            stopped_users = set()
            for key in list(bot_scripts.keys()):
                try:
                    owner = int(key.split('_', 1)[0])
                except ValueError:
                    continue
                if not has_active_plan(owner):
                    info = bot_scripts.get(key)
                    if info:
                        try: kill_process_tree(info)
                        except Exception as e: logger.error(f"Expiry kill error {key}: {e}")
                    bot_scripts.pop(key, None)
                    stopped_users.add(owner)
            # 2) tell members whose plan just expired
            rows = _db('SELECT user_id, plan_name, expiry FROM user_plans WHERE notified = 0', fetch='all') or []
            for uid, pname, exp in rows:
                exp_dt = _parse_dt(exp)
                if exp_dt and exp_dt <= now:
                    _db('UPDATE user_plans SET notified = 1 WHERE user_id = ?', (uid,), write=True)
                    stopped_users.add(uid)
            for uid in stopped_users:
                if has_active_plan(uid):
                    continue
                try:
                    bot.send_message(uid,
                                     "⏰ *আপনার প্ল্যানের মেয়াদ শেষ!*\n\nআপনার বটগুলো বন্ধ করে দেওয়া হয়েছে।\n"
                                     "আবার চালু করতে নতুন প্ল্যান কিনুন 👇",
                                     parse_mode='Markdown', reply_markup=_no_plan_markup())
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"plan_expiry_watcher error: {e}", exc_info=True)
        time.sleep(60)


BUTTON_TEXT_TO_LOGIC = {
    "📢 Updates Channel": _logic_updates_channel,
    "📤 Upload File": _logic_upload_file,
    "📂 Check Files": _logic_check_files,
    "⚡ Bot Speed": _logic_bot_speed,
    "📞 Contact Owner": _logic_contact_owner,
    "📊 Statistics": _logic_statistics,
    "💳 Subscriptions": _logic_subscriptions_panel,
    "📢 Broadcast": _logic_broadcast_init,
    "🔒 Lock Bot": _logic_toggle_lock_bot,
    "🔓 Unlock Bot": _logic_toggle_lock_bot,
    "🟢 Run All Code": _logic_run_all_scripts,
    "👑 Admin Panel": _logic_admin_panel,
    "👥 User Management": _logic_user_management,
    "📋 Pending Files": _logic_pending_files,
    "📦 Manual Install": _logic_manual_install,
    "🛠️ Manual Install": _logic_manual_install,
    "👤 My Info": _logic_my_info,
    "📢 Channel Add": _logic_channel_add,
    "🛒 Plans": _logic_plans,
    "💰 Deposit": _logic_deposit,
    "🎧 Support": _logic_support,
    "🎁 Refer": _logic_refer,
}

def setup_command_menu():
    """Register the bot's slash-command menu with Telegram.

    • Regular users see a concise set of everyday commands.
    • Each admin/owner gets an extended menu that includes all
      admin-only commands, set via per-chat scope so it never
      leaks to normal users.
    """
    # ------------------------------------------------------------------
    # Commands shown to every user (default scope)
    # ------------------------------------------------------------------
    user_commands = [
        types.BotCommand('start',          '🏠 Start / show main menu'),
        types.BotCommand('help',           '❓ Show help & main menu'),
        types.BotCommand('uploadfile',     '📤 Upload a .py / .js / .zip file'),
        types.BotCommand('checkfiles',     '📂 List & manage your files'),
        types.BotCommand('statistics',     '📊 View bot statistics'),
        types.BotCommand('botspeed',       '⚡ Test bot response speed'),
        types.BotCommand('updateschannel', '📢 Join the updates channel'),
        types.BotCommand('contactowner',   '📞 Contact the bot owner'),
        types.BotCommand('ping',           '🏓 Ping the bot'),
        types.BotCommand('manualinstall',  '📦 Install a Python / Node.js module'),
        types.BotCommand('myinfo',         '👤 View your profile, status & file usage'),
        types.BotCommand('plans',          '🛒 Buy a hosting plan'),
        types.BotCommand('deposit',        '💰 Add balance (bKash / Nagad ...)'),
        types.BotCommand('support',        '🎧 Support & updates'),
        types.BotCommand('refer',          '🎁 Refer friends & earn'),
    ]

    # ------------------------------------------------------------------
    # Extra commands shown only to admins/owner (per-chat scope)
    # ------------------------------------------------------------------
    admin_extra_commands = [
        types.BotCommand('subscriptions',   '💳 Manage user subscriptions'),
        types.BotCommand('broadcast',       '📢 Broadcast a message to all users'),
        types.BotCommand('lockbot',         '🔒 Toggle bot lock on/off'),
        types.BotCommand('runallcode',  '🟢 Start all uploaded scripts'),
        types.BotCommand('adminpanel',      '👑 Open the admin panel'),
        types.BotCommand('usermanagement',  '👥 Ban / unban / inspect users'),
        types.BotCommand('channeladd',      '📢 Set / remove mandatory join channel'),
    ]

    try:
        # Set default scope for all users
        bot.set_my_commands(user_commands, scope=types.BotCommandScopeDefault())
        logger.info("✅ Command menu set for all users.")
    except Exception as e:
        logger.error(f"❌ Failed to set default command menu: {e}")

    # Set extended menu for each admin individually
    for admin_id in admin_ids:
        try:
            bot.set_my_commands(
                user_commands + admin_extra_commands,
                scope=types.BotCommandScopeChat(chat_id=admin_id)
            )
            logger.info(f"✅ Extended command menu set for admin {admin_id}.")
        except Exception as e:
            logger.error(f"❌ Failed to set admin command menu for {admin_id}: {e}")


@bot.message_handler(func=lambda message: message.text in BUTTON_TEXT_TO_LOGIC)
def handle_button_text(message):
    if is_user_banned(message.from_user.id):
        bot.reply_to(message, "🚫 You are banned from using this bot.")
        return
    # Allow these buttons without force-join check
    _no_join_check = {"📢 Updates Channel", "📞 Contact Owner", "📢 Channel Add"}
    if message.text not in _no_join_check and not check_force_join(message):
        return
    logic_func = BUTTON_TEXT_TO_LOGIC.get(message.text)
    if logic_func: logic_func(message)

@bot.message_handler(commands=['updateschannel'])
def cmd_updates_channel(message): _logic_updates_channel(message)
@bot.message_handler(commands=['uploadfile'])
def cmd_upload_file(message): _logic_upload_file(message)
@bot.message_handler(commands=['checkfiles'])
def cmd_check_files(message): _logic_check_files(message)
@bot.message_handler(commands=['botspeed'])
def cmd_bot_speed(message): _logic_bot_speed(message)
@bot.message_handler(commands=['contactowner'])
def cmd_contact_owner(message): _logic_contact_owner(message)
@bot.message_handler(commands=['subscriptions'])
def cmd_subscriptions(message): _logic_subscriptions_panel(message)
@bot.message_handler(commands=['statistics'])
def cmd_statistics(message): _logic_statistics(message)
@bot.message_handler(commands=['broadcast'])
def cmd_broadcast(message): _logic_broadcast_init(message)
@bot.message_handler(commands=['lockbot'])
def cmd_lock_bot(message): _logic_toggle_lock_bot(message)
@bot.message_handler(commands=['adminpanel'])
def cmd_admin_panel(message): _logic_admin_panel(message)
@bot.message_handler(commands=['runallcode'])
def cmd_run_all(message): _logic_run_all_scripts(message)
@bot.message_handler(commands=['usermanagement'])
def cmd_user_management(message): _logic_user_management(message)
@bot.message_handler(commands=['manualinstall'])
def cmd_manual_install(message): _logic_manual_install(message)
@bot.message_handler(commands=['myinfo'])
def cmd_my_info(message): _logic_my_info(message)
@bot.message_handler(commands=['channeladd'])
def cmd_channel_add(message): _logic_channel_add(message)

# ============================================================
# --- Document Handler ---
# ============================================================
@bot.message_handler(content_types=['document'])
def handle_file_upload_doc(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    doc = message.document
    logger.info(f"Doc from {user_id}: {doc.file_name} ({doc.mime_type}), Size: {doc.file_size}")

    if is_user_banned(user_id):
        bot.reply_to(message, "🚫 You are banned from using this bot.")
        return
    if not check_force_join(message):
        return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot locked, cannot accept files.")
        return
    # Redirect users who haven't done /start yet
    if user_id not in active_users:
        bot.reply_to(message, "👋 Please run /start first to register, then upload your file.")
        return

    if not has_active_plan(user_id):
        send_no_plan(message.chat.id)
        return
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.reply_to(message, f"⚠️ আপনার প্যাকেজের ফাইল লিমিট শেষ (`{current_files}/{limit_str}`)। পুরোনো ফাইল ডিলিট করুন অথবা বড় প্যাকেজ কিনুন।", parse_mode='Markdown')
        return

    file_name = doc.file_name
    if not file_name: bot.reply_to(message, "⚠️ No file name."); return
    file_ext = os.path.splitext(file_name)[1].lower()
    if file_ext not in ['.py', '.js', '.zip']:
        bot.reply_to(message, "⚠️ Unsupported type! Only `.py`, `.js`, `.zip` allowed.", parse_mode='Markdown')
        return
    max_file_size = 20 * 1024 * 1024
    if doc.file_size > max_file_size:
        bot.reply_to(message, f"⚠️ File too large (Max: 20 MB)."); return
    _storage_mb = get_user_storage_limit_mb(user_id)
    if _storage_mb:
        _used = get_dir_size(get_user_folder(user_id))
        if _used + (doc.file_size or 0) > _storage_mb * 1024 * 1024:
            bot.reply_to(message,
                         f"💾 *স্টোরেজ শেষ!*\nব্যবহৃত: `{_used / 1048576:.1f} MB` / `{fmt_storage(_storage_mb)}`\n"
                         "পুরনো ফাইল ডিলিট করুন অথবা বড় প্ল্যান কিনুন।",
                         parse_mode='Markdown', reply_markup=_no_plan_markup())
            return

    try:
        try:
            bot.forward_message(OWNER_ID, chat_id, message.message_id)
            bot.send_message(OWNER_ID, f"⬆️ File `{file_name}` from `{user_id}`", parse_mode='Markdown')
        except Exception as e: logger.error(f"Failed to forward to OWNER: {e}")

        download_wait_msg = bot.reply_to(message, f"⏳ Downloading `{file_name}`...", parse_mode='Markdown')
        file_info_tg = bot.get_file(doc.file_id)
        downloaded_file_content = bot.download_file(file_info_tg.file_path)
        bot.edit_message_text(f"✅ Downloaded `{file_name}`. Now let's set up the project...", chat_id, download_wait_msg.message_id, parse_mode='Markdown')

        # Store state and ask for project name
        pending_file_uploads[user_id] = {
            'file_content': downloaded_file_content,
            'file_name': file_name,
            'file_ext': file_ext,
            'project_name': None,
        }
        ask_msg = bot.send_message(
            chat_id,
            "📁 *New Upload — Project Name*\n\n"
            "Give this upload a project name:\n"
            "• It will appear in your control panel\n"
            "• Example: `MyBot` or `NotificationBot`\n\n"
            "/cancel to abort.",
            parse_mode='Markdown'
        )
        bot.register_next_step_handler(ask_msg, process_upload_project_name)

    except telebot.apihelper.ApiTelegramException as e:
        logger.error(f"Telegram API Error for {user_id}: {e}")
        if "file is too big" in str(e).lower():
            bot.reply_to(message, "❌ File too large to download (~20MB limit).")
        else:
            bot.reply_to(message, f"❌ Telegram API Error: {str(e)}.")
    except Exception as e:
        logger.error(f"❌ General error for {user_id}: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Unexpected error: {str(e)}")


def process_upload_project_name(message):
    """Step 1: User provides the project name."""
    user_id = message.from_user.id
    if message.text and message.text.strip().lower() == '/cancel':
        pending_file_uploads.pop(user_id, None)
        bot.reply_to(message, "❌ Upload cancelled.")
        return
    if user_id not in pending_file_uploads:
        bot.reply_to(message, "⚠️ No pending upload found. Please send your file again.")
        return

    raw_name = (message.text or '').strip()
    # Sanitise: keep only alphanumeric, dash, underscore
    project_name = re.sub(r'[^\w\-]', '_', raw_name)[:40]
    if not project_name:
        msg = bot.reply_to(message, "⚠️ Invalid name. Use letters, numbers, dashes, or underscores.\nTry again or /cancel.")
        bot.register_next_step_handler(msg, process_upload_project_name)
        return

    # Check duplicate project name for this user
    existing_projects = [pn for pn, _, _ in user_files.get(user_id, [])]
    if project_name in existing_projects:
        msg = bot.reply_to(message, f"⚠️ You already have a project named `{project_name}`.\nChoose a different name or /cancel.", parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_upload_project_name)
        return

    pending_file_uploads[user_id]['project_name'] = project_name
    file_ext = pending_file_uploads[user_id]['file_ext']

    if file_ext == '.zip':
        # For ZIPs, also ask for main file
        msg = bot.send_message(
            message.chat.id,
            f"✅ Project name set to `{project_name}`.\n\n"
            "📁 *Step 2 of 2 — Main File*\n\n"
            "Send the main script filename to run:\n"
            "• Python: `bot.py`, `main.py`, `app.py`…\n"
            "• Node.js: `index.js`, `bot.js`…\n\n"
            "Type /skip to auto-detect, or /cancel to abort.",
            parse_mode='Markdown'
        )
        bot.register_next_step_handler(msg, process_upload_main_file)
    else:
        # For .py/.js: the uploaded file itself is the main file; skip step 2
        pending_file_uploads[user_id]['main_file'] = pending_file_uploads[user_id]['file_name']
        _finalize_upload(message, user_id)


def process_upload_main_file(message):
    """Step 2: User provides the main file name (ZIP uploads only)."""
    user_id = message.from_user.id
    text = (message.text or '').strip()
    if text.lower() == '/cancel':
        pending_file_uploads.pop(user_id, None)
        bot.reply_to(message, "❌ Upload cancelled.")
        return
    if user_id not in pending_file_uploads:
        bot.reply_to(message, "⚠️ No pending upload found. Please send your file again.")
        return

    if text.lower() == '/skip':
        pending_file_uploads[user_id]['main_file'] = None  # will auto-detect
        bot.reply_to(message, "⏭️ Skipped — main file will be auto-detected from the archive.")
    else:
        main_file = text
        if not (main_file.endswith('.py') or main_file.endswith('.js')):
            msg = bot.reply_to(message, "⚠️ Main file must end in `.py` or `.js`.\nTry again, /skip to auto-detect, or /cancel.", parse_mode='Markdown')
            bot.register_next_step_handler(msg, process_upload_main_file)
            return
        pending_file_uploads[user_id]['main_file'] = main_file
        bot.reply_to(message, f"✅ Main file set to `{main_file}`.", parse_mode='Markdown')

    _finalize_upload(message, user_id)


def _finalize_upload(message, user_id):
    """Process the saved file now that we have project_name and main_file."""
    chat_id = message.chat.id
    if user_id not in pending_file_uploads:
        bot.send_message(chat_id, "⚠️ Upload state lost. Please send the file again.")
        return

    state = pending_file_uploads.pop(user_id)
    file_content = state['file_content']
    file_name = state['file_name']
    file_ext = state['file_ext']
    project_name = state['project_name']
    main_file = state.get('main_file')

    project_folder = get_user_folder(user_id, project_name)

    _is_admin_upload = user_id in admin_ids
    if not _is_admin_upload and not has_active_plan(user_id):
        send_no_plan(chat_id)
        return
    _auto_member = auto_host_enabled and not _is_admin_upload
    if file_ext == '.zip' and _is_admin_upload:
        # Admin/owner uploads are trusted: host immediately, no approval step
        bot.send_message(chat_id, f"⏳ `{project_name}` হোস্ট হচ্ছে...", parse_mode='Markdown')
        threading.Thread(
            target=process_zip_file,
            args=(file_content, file_name, user_id, get_user_folder(user_id), message, project_name, main_file)
        ).start()
    elif file_ext == '.zip':
        # Pass project_name and optional main_file into zip processing
        threading.Thread(
            target=_queue_zip_for_approval,
            args=(file_content, file_name, user_id, project_name, main_file, message, _auto_member)
        ).start()
    else:
        # Single script file
        file_path = os.path.join(project_folder, file_name)
        with open(file_path, 'wb') as f: f.write(file_content)
        if _is_admin_upload:
            # Admin/owner uploads are trusted: host immediately, no approval step
            bot.send_message(chat_id, f"⏳ `{project_name}` হোস্ট হচ্ছে...", parse_mode='Markdown')
            if file_ext.lstrip('.') == 'js':
                handle_js_file(file_path, user_id, project_folder, file_name, message, project_name)
            else:
                handle_py_file(file_path, user_id, project_folder, file_name, message, project_name)
            return
        is_safe, security_msg = check_code_security(file_path, file_ext.lstrip('.'))
        if _auto_member and is_safe:
            bot.send_message(chat_id, f"⏳ `{project_name}` অটো হোস্ট হচ্ছে...", parse_mode='Markdown')
            if file_ext.lstrip('.') == 'js':
                handle_js_file(file_path, user_id, project_folder, file_name, message, project_name)
            else:
                handle_py_file(file_path, user_id, project_folder, file_name, message, project_name)
            return
        if _auto_member:
            try: bot.send_message(chat_id, "🛡️ সিকিউরিটি স্ক্যানে সন্দেহজনক কিছু পাওয়া গেছে, তাই অ্যাডমিনের Approve লাগবে।")
            except Exception: pass

        if user_id not in pending_script_files: pending_script_files[user_id] = {}
        pending_script_files[user_id][project_name] = {
            'path': file_path, 'type': file_ext.lstrip('.'),
            'is_safe': is_safe, 'security_msg': security_msg,
            'chat_id': chat_id, 'project_name': project_name,
            'main_file': file_name,
        }
        save_pending_script_db(user_id, project_name, pending_script_files[user_id][project_name])
        markup = types.InlineKeyboardMarkup()
        markup.row(
            make_colored_button("✅ Approve", callback_data=f"approve_file_{user_id}_{project_name}"),
            make_colored_button("❌ Reject", callback_data=f"reject_file_{user_id}_{project_name}")
        )
        markup.row(make_colored_button("📋 View in Pending Files", callback_data=f"pending_user_{user_id}"))
        if not is_safe:
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as _fscan:
                    _content = _fscan.read()
                found_patterns = [p for p in DANGEROUS_PATTERNS if re.search(p, _content, re.IGNORECASE)]
                pattern_lines = '\n'.join(f"  ⚠️ `{p}`" for p in found_patterns[:10])
                if len(found_patterns) > 10:
                    pattern_lines += f"\n  ... and `{len(found_patterns) - 10}` more"
                danger_detail = f"🚨 *Dangerous Patterns Found:* `{len(found_patterns)}`\n{pattern_lines}"
            except Exception:
                danger_detail = f"🚨 *Security Issue:* `{security_msg}`"
        else:
            danger_detail = "✅ *Security:* No dangerous patterns detected"
        warning = (f"🔔 *New File Upload — Review Required*\n\n"
                   f"👤 User: `{user_id}`\n"
                   f"📦 Project: `{project_name}`\n"
                   f"📁 File: `{file_name}` (`.{file_ext.lstrip('.')}`)\n\n"
                   f"{danger_detail}")
        for aid in admin_ids:
            try: bot.send_message(aid, warning, reply_markup=markup, parse_mode='Markdown')
            except Exception: pass
        bot.send_message(chat_id,
            f"✅ Project `{project_name}` queued for review. You'll be notified upon approval.",
            parse_mode='Markdown')


def _queue_zip_for_approval(file_content, file_name_zip, user_id, project_name, main_file, message, auto_host=False):
    """Scan and queue a ZIP upload for admin approval, now with project_name attached."""
    temp_dir = None
    try:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_")
        zip_path = os.path.join(temp_dir, file_name_zip)
        with open(zip_path, 'wb') as f: f.write(file_content)

        is_safe, security_msg = scan_zip_security(zip_path)

        all_found = []
        try:
            with zipfile.ZipFile(zip_path, 'r') as _zref:
                for _fi in _zref.infolist():
                    if _fi.filename.endswith(('.py', '.js', '.zip', '.txt', '.sh', '.bat', '.cmd')):
                        with _zref.open(_fi.filename) as _f:
                            try:
                                _content = _f.read().decode('utf-8', errors='ignore')
                            except Exception:
                                continue
                            for _p in DANGEROUS_PATTERNS:
                                if _p not in all_found and re.search(_p, _content, re.IGNORECASE):
                                    all_found.append(_p)
        except Exception:
            pass

        if auto_host and is_safe and not all_found and has_active_plan(user_id):
            bot.send_message(message.chat.id, f"⏳ `{project_name}` অটো হোস্ট হচ্ছে...", parse_mode='Markdown')
            threading.Thread(target=process_zip_file,
                             args=(file_content, file_name_zip, user_id, get_user_folder(user_id), message, project_name, main_file)).start()
            return
        if auto_host:
            try: bot.send_message(message.chat.id, "🛡️ সিকিউরিটি স্ক্যানে সন্দেহজনক কিছু পাওয়া গেছে, তাই অ্যাডমিনের Approve লাগবে।")
            except Exception: pass
        if user_id not in pending_zip_files: pending_zip_files[user_id] = {}
        pending_zip_files[user_id][project_name] = {
            'content': file_content,
            'patterns': all_found,
            'file_name_zip': file_name_zip,
            'project_name': project_name,
            'main_file': main_file,
        }
        save_pending_zip_db(user_id, project_name, pending_zip_files[user_id][project_name])

        markup_approval = types.InlineKeyboardMarkup()
        markup_approval.row(
            make_colored_button("✅ Approve", callback_data=f"approve_zip_{user_id}_{project_name}"),
            make_colored_button("❌ Reject", callback_data=f"reject_zip_{user_id}_{project_name}")
        )
        markup_approval.row(make_colored_button("📋 View in Pending Files", callback_data=f"pending_user_{user_id}"))

        if all_found:
            pattern_lines = '\n'.join(f"  ⚠️ `{p}`" for p in all_found[:10])
            if len(all_found) > 10:
                pattern_lines += f"\n  ... and `{len(all_found) - 10}` more"
            danger_detail = f"🚨 *Dangerous Patterns Found:* `{len(all_found)}`\n{pattern_lines}"
        else:
            danger_detail = "✅ *Security:* No dangerous patterns detected"

        warning = (f"🔔 *New ZIP Upload — Review Required*\n\n"
                   f"👤 User: `{user_id}`\n"
                   f"📦 Project: `{project_name}`\n"
                   f"📁 File: `{file_name_zip}`\n\n"
                   f"{danger_detail}")
        for aid in admin_ids:
            try: bot.send_message(aid, warning, reply_markup=markup_approval, parse_mode='Markdown')
            except Exception: pass
        bot.send_message(message.chat.id,
            f"✅ Project `{project_name}` is under review. You'll be notified upon approval.",
            parse_mode='Markdown')

    except zipfile.BadZipFile as e:
        bot.send_message(message.chat.id, f"❌ Invalid/corrupted ZIP: {e}")
    except Exception as e:
        logger.error(f"❌ Error queuing zip for {user_id}: {e}", exc_info=True)
        bot.send_message(message.chat.id, f"❌ Error processing zip: {str(e)}")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            try: shutil.rmtree(temp_dir)
            except Exception: pass

# ============================================================
# --- Callback Query Handler ---
# ============================================================
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    user_id = call.from_user.id
    data = call.data
    logger.info(f"Callback: User={user_id}, Data='{data}'")

    if is_user_banned(user_id) and data not in ['back_to_main']:
        bot.answer_callback_query(call.id, "🚫 You are banned from using this bot.", show_alert=True)
        return

    if bot_locked and user_id not in admin_ids and data not in ['back_to_main', 'speed', 'stats', 'my_info']:
        bot.answer_callback_query(call.id, "⚠️ Bot locked by admin.", show_alert=True)
        return

    try:
        if _handle_new_callbacks(call, data): pass
        elif data == 'upload': upload_callback(call)
        elif data == 'check_files': check_files_callback(call)
        elif data.startswith('file_'): file_control_callback(call)
        elif data.startswith('umfile_'): um_file_control_callback(call)
        elif data.startswith('changemain_'): change_main_file_callback(call)
        elif data.startswith('start_'): start_bot_callback(call)
        elif data.startswith('stop_'): stop_bot_callback(call)
        elif data.startswith('restart_'): restart_bot_callback(call)
        elif data.startswith('delete_'): delete_bot_callback(call)
        elif data.startswith('logs_'): logs_bot_callback(call)
        elif data == 'speed': speed_callback(call)
        elif data == 'my_info': my_info_callback(call)
        elif data == 'back_to_main': back_to_main_callback(call)
        elif data.startswith('confirm_broadcast_'): handle_confirm_broadcast(call)
        elif data == 'cancel_broadcast': handle_cancel_broadcast(call)
        elif data == 'noop': bot.answer_callback_query(call.id)
        elif data == 'manual_install':
            bot.answer_callback_query(call.id)
            manual_install_module_init(call.message)
        # Admin callbacks
        elif data == 'subscription': admin_required_callback(call, subscription_management_callback)
        elif data == 'stats': stats_callback(call)
        elif data == 'toggle_autohost': admin_required_callback(call, toggle_autohost_callback)
        elif data == 'lock_bot': admin_required_callback(call, lock_bot_callback)
        elif data == 'unlock_bot': admin_required_callback(call, unlock_bot_callback)
        elif data == 'run_all_scripts': admin_required_callback(call, run_all_scripts_callback)
        elif data == 'broadcast': admin_required_callback(call, broadcast_init_callback)
        elif data == 'admin_panel': admin_required_callback(call, admin_panel_callback)
        elif data == 'add_admin': owner_required_callback(call, add_admin_init_callback)
        elif data == 'remove_admin': owner_required_callback(call, remove_admin_init_callback)
        elif data == 'list_admins': admin_required_callback(call, list_admins_callback)
        elif data == 'add_subscription': admin_required_callback(call, add_subscription_init_callback)
        elif data == 'remove_subscription': admin_required_callback(call, remove_subscription_init_callback)
        elif data == 'check_subscription': admin_required_callback(call, check_subscription_init_callback)
        # User Management callbacks
        elif data == 'user_management': admin_required_callback(call, user_management_callback)
        elif data == 'ban_user': admin_required_callback(call, ban_user_callback)
        elif data == 'unban_user': admin_required_callback(call, unban_user_callback)
        elif data == 'user_info': admin_required_callback(call, user_info_callback)
        elif data == 'all_users': admin_required_callback(call, all_users_callback)
        elif data == 'set_user_limit': admin_required_callback(call, set_user_limit_callback)
        elif data == 'remove_user_limit': admin_required_callback(call, remove_user_limit_callback)
        elif data.startswith('users_page_'): admin_required_callback(call, handle_users_page)
        elif data == 'view_user_files': admin_required_callback(call, view_user_files_callback)
        elif data == 'pending_files': admin_required_callback(call, pending_files_callback)
        elif data.startswith('pending_user_'): admin_required_callback(call, pending_user_callback)
        elif data.startswith('chat_user_'): admin_required_callback(call, chat_user_callback)
        elif data.startswith('admin_user_files_'): admin_required_callback(call, admin_user_files_callback)
        # File Approval callbacks
        elif data.startswith('approve_file_'): admin_required_callback(call, process_approve_file)
        elif data.startswith('reject_file_'): admin_required_callback(call, process_reject_file)
        elif data.startswith('approve_zip_'): admin_required_callback(call, process_approve_zip)
        elif data.startswith('reject_zip_'): admin_required_callback(call, process_reject_zip)
        # Force Join Channel callbacks
        elif data == 'channel_add': admin_required_callback(call, lambda c: _logic_channel_add(c.message, override_user_id=c.from_user.id))
        elif data == 'set_force_join': admin_required_callback(call, set_force_join_callback)
        elif data.startswith('remove_force_join_'): admin_required_callback(call, remove_force_join_callback)
        elif data == 'check_joined': check_joined_callback(call)
        else:
            bot.answer_callback_query(call.id, "Unknown action.")
            logger.warning(f"Unhandled callback: {data} from {user_id}")
    except Exception as e:
        logger.error(f"Error handling callback '{data}' for {user_id}: {e}", exc_info=True)
        try: bot.answer_callback_query(call.id, "Error processing request.", show_alert=True)
        except Exception: pass

def admin_required_callback(call, func_to_run):
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin permissions required.", show_alert=True)
        return
    func_to_run(call)

def owner_required_callback(call, func_to_run):
    if call.from_user.id != OWNER_ID:
        bot.answer_callback_query(call.id, "⚠️ Owner permissions required.", show_alert=True)
        return
    func_to_run(call)

# ============================================================
# --- User Callbacks ---
# ============================================================
def change_main_file_callback(call):
    """Let the user change the main file of an existing project."""
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == project_name for f in user_files_list):
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True); return
        bot.answer_callback_query(call.id)
        msg = bot.send_message(
            call.message.chat.id,
            f"📁 *Change Main File — {project_name}*\n\n"
            f"Send the new main script filename to run:\n"
            f"• Python: `bot.py`, `main.py`, `app.py`…\n"
            f"• Node.js: `index.js`, `bot.js`…\n\n"
            f"The file must already exist inside the project folder.\n\n"
            f"/cancel to abort.",
            parse_mode='Markdown'
        )
        bot.register_next_step_handler(msg, process_change_main_file, script_owner_id, project_name, call.message)
    except Exception as e:
        logger.error(f"Error in change_main_file_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error.", show_alert=True)

def process_change_main_file(message, script_owner_id, project_name, original_msg):
    """Process the new main file name provided by the user."""
    if message.text and message.text.strip().lower() == '/cancel':
        bot.reply_to(message, "❌ Change cancelled.")
        return
    new_main_file = (message.text or '').strip()
    if not (new_main_file.endswith('.py') or new_main_file.endswith('.js')):
        msg = bot.reply_to(message, "⚠️ File must end in `.py` or `.js`. Try again or /cancel.", parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_change_main_file, script_owner_id, project_name, original_msg)
        return
    project_folder = get_user_folder(script_owner_id, project_name)
    new_file_path = os.path.join(project_folder, new_main_file)
    if not os.path.exists(new_file_path):
        msg = bot.reply_to(message,
            f"⚠️ `{new_main_file}` not found inside project `{project_name}`.\n"
            f"Make sure the file was uploaded as part of the project. Try again or /cancel.",
            parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_change_main_file, script_owner_id, project_name, original_msg)
        return
    if update_main_file_db(script_owner_id, project_name, new_main_file):
        bot.reply_to(message, f"✅ Main file for project `{project_name}` updated to `{new_main_file}`.\nRestart the project to apply the change.", parse_mode='Markdown')
    else:
        bot.reply_to(message, "❌ Failed to update main file. Please try again.")

def upload_callback(call):
    user_id = call.from_user.id
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "🚫 You are banned.", show_alert=True); return
    if not has_active_plan(user_id):
        bot.answer_callback_query(call.id, "🔒 আগে একটি প্ল্যান কিনুন।", show_alert=True)
        send_no_plan(call.message.chat.id)
        return
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.answer_callback_query(call.id, f"⚠️ প্যাকেজের ফাইল লিমিট শেষ ({current_files}/{limit_str})। বড় প্যাকেজ কিনুন।", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id,
        "📤 *Upload Your Project*\n\n"
        "Send one of the following:\n"
        "🐍 `.py` — Python script\n"
        "🟨 `.js` — Node.js script\n"
        "🗜️ `.zip` — Full project archive\n\n"
        "💡 _All projects support_ `requirements.txt` _&_ `package.json` _— deps auto-reinstall on restart._",
        parse_mode='Markdown')

def check_files_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    user_files_list = user_files.get(user_id, [])
    if not user_files_list:
        bot.answer_callback_query(call.id, "⚠️ No projects uploaded.", show_alert=True)
        try:
            markup = types.InlineKeyboardMarkup()
            markup.add(make_colored_button("🔙 Back to Main", callback_data='back_to_main'))
            bot.edit_message_text("📂 *Your projects:*\n\n_(No projects uploaded yet)_", chat_id,
                                  call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        except Exception: pass
        return
    bot.answer_callback_query(call.id)
    markup = types.InlineKeyboardMarkup(row_width=1)
    for project_name, main_file, file_type in sorted(user_files_list):
        is_running = is_bot_running(user_id, project_name)
        status_icon = "🟢" if is_running else "🔴"
        markup.add(make_colored_button(f"{status_icon} {project_name}", callback_data=f'file_{user_id}_{project_name}'))
    markup.add(make_colored_button("🔙 Back to Main", callback_data='back_to_main'))
    try:
        bot.edit_message_text("📂 *Your projects:*\nTap to manage.", chat_id, call.message.message_id,
                              reply_markup=markup, parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e): logger.error(f"Error editing file list: {e}")

def file_control_callback(call):
    """File control panel opened from Check Files — back button returns to own file list."""
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ You can only manage your own projects.", show_alert=True)
            check_files_callback(call); return
        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == project_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True)
            check_files_callback(call); return
        bot.answer_callback_query(call.id)
        _, main_file, file_type = file_info
        is_running = is_bot_running(script_owner_id, project_name)
        status_text = '🟢 Running' if is_running else '🔴 Stopped'
        try:
            bot.edit_message_text(
                f"⚙️ *Project:* `{project_name}`\n"
                f"📄 *Main File:* `{main_file}` `({file_type})`\n"
                f"👤 Owner: `{script_owner_id}`\n"
                f"📊 Status: {status_text}",
                call.message.chat.id, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, project_name, is_running, 'check_files'),
                parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" not in str(e): raise
    except (ValueError, IndexError) as ve:
        logger.error(f"Error parsing file control: {ve}")
        bot.answer_callback_query(call.id, "Error: Invalid action data.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in file_control_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)

def um_file_control_callback(call):
    """File control panel opened from User Management — back button returns to that user's file panel."""
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        if requesting_user_id not in admin_ids:
            bot.answer_callback_query(call.id, "⚠️ Admin only.", show_alert=True); return
        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == project_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True)
            _show_user_files_admin_inline(call.message.chat.id, call.message.message_id, script_owner_id); return
        bot.answer_callback_query(call.id)
        _, main_file, file_type = file_info
        is_running = is_bot_running(script_owner_id, project_name)
        status_text = '🟢 Running' if is_running else '🔴 Stopped'
        try:
            bot.edit_message_text(
                f"⚙️ *Project:* `{project_name}`\n"
                f"📄 *Main File:* `{main_file}` `({file_type})`\n"
                f"👤 Owner: `{script_owner_id}`\n"
                f"📊 Status: {status_text}",
                call.message.chat.id, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, project_name, is_running, f'admin_user_files_{script_owner_id}'),
                parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" not in str(e): raise
    except (ValueError, IndexError) as ve:
        logger.error(f"Error parsing um file control: {ve}")
        bot.answer_callback_query(call.id, "Error: Invalid action data.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in um_file_control_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)

def start_bot_callback(call):
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        if not has_active_plan(script_owner_id):
            bot.answer_callback_query(call.id, "🔒 প্ল্যান নেই বা মেয়াদ শেষ — আগে প্ল্যান কিনুন।", show_alert=True)
            send_no_plan(chat_id_for_reply); return
        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == project_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True); check_files_callback(call); return
        _, main_file, file_type = file_info
        user_folder = get_user_folder(script_owner_id, project_name)
        file_path = os.path.join(user_folder, main_file)
        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"⚠️ Main file `{main_file}` missing! Re-upload.", show_alert=True)
            remove_user_file_db(script_owner_id, project_name); check_files_callback(call); return
        if is_bot_running(script_owner_id, project_name):
            bot.answer_callback_query(call.id, f"⚠️ Project already running.", show_alert=True)
            try: bot.edit_message_reply_markup(chat_id_for_reply, call.message.message_id,
                                               reply_markup=create_control_buttons(script_owner_id, project_name, True, _extract_back_callback(call)))
            except Exception: pass
            return
        bot.answer_callback_query(call.id, f"⏳ Starting {project_name}...")

        def _start_with_deps():
            if file_type == 'py':
                if not install_requirements_if_present(user_folder, script_owner_id, call.message):
                    return
                run_script(file_path, script_owner_id, user_folder, project_name, call.message,
                           attempt=1, skip_deps_install=True)
            elif file_type == 'js':
                if not install_package_json_if_present(user_folder, script_owner_id, call.message):
                    return
                run_js_script(file_path, script_owner_id, user_folder, project_name, call.message,
                              attempt=1, skip_deps_install=True)
            else:
                bot.send_message(chat_id_for_reply, f"❌ Unknown file type `{file_type}`.", parse_mode='Markdown')

        threading.Thread(target=_start_with_deps).start()
        time.sleep(1.5)
        is_now_running = is_bot_running(script_owner_id, project_name)
        status_text = '🟢 Running' if is_now_running else '🟡 Starting...'
        try:
            bot.edit_message_text(
                f"⚙️ *Project:* `{project_name}`\n📄 *Main File:* `{main_file}` `({file_type})`\n👤 Owner: `{script_owner_id}`\nStatus: {status_text}",
                chat_id_for_reply, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, project_name, is_now_running, _extract_back_callback(call)), parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" not in str(e): raise
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing start callback: {e}")
        bot.answer_callback_query(call.id, "Error: Invalid start command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in start_bot_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error starting project.", show_alert=True)

def stop_bot_callback(call):
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == project_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True); return
        _, main_file, file_type = file_info
        script_key = f"{script_owner_id}_{project_name}"
        if not is_bot_running(script_owner_id, project_name):
            bot.answer_callback_query(call.id, f"⚠️ Project already stopped.", show_alert=True)
            try:
                bot.edit_message_text(
                    f"⚙️ *Project:* `{project_name}`\n📄 *Main File:* `{main_file}` `({file_type})`\n👤 Owner: `{script_owner_id}`\nStatus: 🔴 Stopped",
                    chat_id_for_reply, call.message.message_id,
                    reply_markup=create_control_buttons(script_owner_id, project_name, False, _extract_back_callback(call)), parse_mode='Markdown')
            except Exception: pass
            return
        bot.answer_callback_query(call.id, f"⏳ Stopping {project_name}...")
        process_info = bot_scripts.get(script_key)
        if process_info:
            kill_process_tree(process_info)
            if script_key in bot_scripts: del bot_scripts[script_key]
        try:
            bot.edit_message_text(
                f"⚙️ *Project:* `{project_name}`\n📄 *Main File:* `{main_file}` `({file_type})`\n👤 Owner: `{script_owner_id}`\nStatus: 🔴 Stopped",
                chat_id_for_reply, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, project_name, False, _extract_back_callback(call)), parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" not in str(e): raise
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing stop callback: {e}")
        bot.answer_callback_query(call.id, "Error: Invalid stop command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in stop_bot_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error stopping project.", show_alert=True)

def restart_bot_callback(call):
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        if not has_active_plan(script_owner_id):
            bot.answer_callback_query(call.id, "🔒 প্ল্যান নেই বা মেয়াদ শেষ — আগে প্ল্যান কিনুন।", show_alert=True)
            send_no_plan(chat_id_for_reply); return
        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == project_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True); check_files_callback(call); return
        _, main_file, file_type = file_info
        user_folder = get_user_folder(script_owner_id, project_name)
        file_path = os.path.join(user_folder, main_file)
        script_key = f"{script_owner_id}_{project_name}"
        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"⚠️ Main file `{main_file}` missing! Re-upload.", show_alert=True)
            remove_user_file_db(script_owner_id, project_name)
            if script_key in bot_scripts: del bot_scripts[script_key]
            check_files_callback(call); return
        bot.answer_callback_query(call.id, f"⏳ Restarting {project_name}...")
        if is_bot_running(script_owner_id, project_name):
            process_info = bot_scripts.get(script_key)
            if process_info: kill_process_tree(process_info)
            if script_key in bot_scripts: del bot_scripts[script_key]
            time.sleep(1.5)
        if file_type == 'py':
            threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, project_name, call.message)).start()
        elif file_type == 'js':
            threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, project_name, call.message)).start()
        else:
            bot.send_message(chat_id_for_reply, f"❌ Unknown type `{file_type}`.", parse_mode='Markdown'); return
        time.sleep(1.5)
        is_now_running = is_bot_running(script_owner_id, project_name)
        status_text = '🟢 Running' if is_now_running else '🟡 Starting...'
        try:
            bot.edit_message_text(
                f"⚙️ *Project:* `{project_name}`\n📄 *Main File:* `{main_file}` `({file_type})`\n👤 Owner: `{script_owner_id}`\nStatus: {status_text}",
                chat_id_for_reply, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, project_name, is_now_running, _extract_back_callback(call)), parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" not in str(e): raise
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing restart callback: {e}")
        bot.answer_callback_query(call.id, "Error: Invalid restart command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in restart_bot_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error restarting.", show_alert=True)

def delete_bot_callback(call):
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == project_name for f in user_files_list):
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True); check_files_callback(call); return
        bot.answer_callback_query(call.id, f"🗑️ Deleting {project_name}...")
        script_key = f"{script_owner_id}_{project_name}"
        if is_bot_running(script_owner_id, project_name):
            process_info = bot_scripts.get(script_key)
            if process_info: kill_process_tree(process_info)
            if script_key in bot_scripts: del bot_scripts[script_key]
            time.sleep(0.5)
        # Delete entire project folder
        project_folder = get_user_folder(script_owner_id, project_name)
        if os.path.exists(project_folder):
            try: shutil.rmtree(project_folder)
            except OSError as e: logger.error(f"Error deleting project folder {project_folder}: {e}")
        remove_user_file_db(script_owner_id, project_name)
        try:
            bot.edit_message_text(
                f"🗑️ Project `{project_name}` (User `{script_owner_id}`) deleted.",
                chat_id_for_reply, call.message.message_id, reply_markup=None, parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Error editing msg after delete: {e}")
            bot.send_message(chat_id_for_reply, f"🗑️ Project `{project_name}` deleted.", parse_mode='Markdown')
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing delete callback: {e}")
        bot.answer_callback_query(call.id, "Error: Invalid delete command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in delete_bot_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error deleting.", show_alert=True)

def logs_bot_callback(call):
    try:
        _, script_owner_id_str, project_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == project_name for f in user_files_list):
            bot.answer_callback_query(call.id, "⚠️ Project not found.", show_alert=True); check_files_callback(call); return
        user_folder = get_user_folder(script_owner_id, project_name)
        log_path = os.path.join(user_folder, f"{project_name}.log")
        if not os.path.exists(log_path):
            bot.answer_callback_query(call.id, f"⚠️ No logs for '{project_name}'.", show_alert=True); return
        bot.answer_callback_query(call.id)
        try:
            log_content = ""
            file_size = os.path.getsize(log_path)
            max_log_kb = 100; max_tg_msg = 4000
            if file_size == 0:
                log_content = "(Log is empty)"
            elif file_size > max_log_kb * 1024:
                with open(log_path, 'rb') as f:
                    f.seek(-max_log_kb * 1024, os.SEEK_END)
                    log_bytes = f.read()
                log_content = f"(Last {max_log_kb}KB)\n...\n" + log_bytes.decode('utf-8', errors='ignore')
            else:
                with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
                    log_content = f.read()
            if len(log_content) > max_tg_msg:
                log_content = log_content[-max_tg_msg:]
                first_nl = log_content.find('\n')
                if first_nl != -1: log_content = "...\n" + log_content[first_nl+1:]
                else: log_content = "...\n" + log_content
            if not log_content.strip(): log_content = "(No visible content)"
            bot.send_message(chat_id_for_reply,
                             f"📜 *Logs for project* `{project_name}` *(User* `{script_owner_id}`*):\n*\n```\n{log_content}\n```",
                             parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Error reading/sending log: {e}")
            bot.send_message(chat_id_for_reply, f"❌ Error reading log for `{project_name}`.", parse_mode='Markdown')
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing logs callback: {e}")
        bot.answer_callback_query(call.id, "Error: Invalid logs command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in logs_bot_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error fetching logs.", show_alert=True)

def speed_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    start_cb_ping_time = time.time()
    try:
        bot.edit_message_text("🏃 Testing speed...", chat_id, call.message.message_id)
        bot.send_chat_action(chat_id, 'typing')
        response_time = round((time.time() - start_cb_ping_time) * 1000, 2)
        status = "🔓 Unlocked" if not bot_locked else "🔒 Locked"
        if user_id == OWNER_ID: user_level = "👑 Owner"
        elif user_id in admin_ids: user_level = "🛡️ Admin"
        elif user_id in user_subscriptions and user_subscriptions[user_id].get('expiry', datetime.min) > datetime.now():
            user_level = "⭐ Premium"
        else: user_level = "🆓 Free User"
        rating = "✅ Excellent" if response_time < 300 else ("⚠️ Moderate" if response_time < 800 else "🔴 Slow")
        speed_msg = (
            f"⚡ *Bot Speed & Status*\n"
            f"──────────────────────\n\n"
            f"🏓 *API Response:* `{response_time} ms` {rating}\n"
            f"🚦 *Bot Status:* {status}\n"
            f"🏖️ *Your Rank:* {user_level}\n"
            f"──────────────────────")
        bot.answer_callback_query(call.id)
        bot.edit_message_text(speed_msg, chat_id, call.message.message_id,
                              reply_markup=create_main_menu_inline(user_id), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error during speed test (cb): {e}")
        bot.answer_callback_query(call.id, "Error in speed test.", show_alert=True)
        try: bot.edit_message_text("〽️ Main Menu", chat_id, call.message.message_id,
                                   reply_markup=create_main_menu_inline(user_id))
        except Exception: pass

def my_info_callback(call):
    user_id = call.from_user.id
    user_name = call.from_user.first_name or "User"
    user_username = call.from_user.username
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
    expiry_info = ""
    if user_id == OWNER_ID:
        user_status = "👑 Owner"
    elif user_id in admin_ids:
        user_status = "🛡️ Admin"
    elif user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            user_status = "⭐ Premium"
            days_left = (expiry_date - datetime.now()).days
            hours_left = int(((expiry_date - datetime.now()).seconds) / 3600)
            expiry_info = f"\n⏳ *Subscription Expiry:* {expiry_date.strftime('%Y-%m-%d %H:%M')} UTC\n📅 *Days Remaining:* `{days_left}d {hours_left}h`"
        else:
            user_status = "🆓 Free User"
            remove_subscription_db(user_id)
    else:
        user_status = "🆓 Free User"
    user_status, expiry_info = get_rank_info(user_id, detailed=True)
    running_count = sum(
        1 for sk in list(bot_scripts.keys())
        if sk.startswith(f"{user_id}_") and is_bot_running(user_id, sk.split('_', 1)[1])
    )
    is_banned = "🚫 Yes" if is_user_banned(user_id) else "✅ No"
    info_msg = (
        f"👤 *My Profile*\n"
        f"──────────────────────\n\n"
        f"🆔 *User ID:* `{user_id}`\n"
        f"📛 *Name:* {user_name}\n"
        f"✳️ *Username:* `@{user_username or 'Not set'}`\n"
        f"🏖️ *Rank:* {user_status}{expiry_info}\n"
        f"🚫 *Banned:* {is_banned}\n\n"
        f"──────────────────────\n"
        f"📁 *Projects:* `{current_files} / {limit_str}`\n"
        f"🟢 *Running Scripts:* `{running_count}`\n"
        f"──────────────────────"
    )
    markup = types.InlineKeyboardMarkup()
    markup.add(make_colored_button("🔙 Back to Main", callback_data='back_to_main'))
    try:
        bot.answer_callback_query(call.id)
        bot.edit_message_text(info_msg, call.message.chat.id, call.message.message_id,
                              reply_markup=markup, parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e): logger.error(f"Error showing my_info: {e}")
    except Exception as e:
        logger.error(f"Error in my_info_callback: {e}")

def back_to_main_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "🚫 You are banned.", show_alert=True); return
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
    expiry_info = ""
    if user_id == OWNER_ID: user_status = "👑 Owner"
    elif user_id in admin_ids: user_status = "🛡️ Admin"
    elif user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            user_status = "⭐ Premium"
            days_left = (expiry_date - datetime.now()).days
            expiry_info = f"\n⏳ Subscription expires in: *{days_left} days*"
        else: user_status = "🆓 Free User"
    else: user_status = "🆓 Free User"
    user_status, expiry_info = get_rank_info(user_id)
    main_menu_text = (f"〽️ *Welcome back, {call.from_user.first_name}!*\n\n"
                      f"🆔 ID: `{user_id}`\n"
                      f"🔰 Status: {user_status}{expiry_info}\n"
                      f"📁 Files: *{current_files} / {limit_str}*\n\n"
                      f"👇 Use buttons or type commands.")
    try:
        bot.answer_callback_query(call.id)
        bot.edit_message_text(main_menu_text, chat_id, call.message.message_id,
                              reply_markup=create_main_menu_inline(user_id), parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e): logger.error(f"API error on back_to_main: {e}")
    except Exception as e: logger.error(f"Error handling back_to_main: {e}")

# ============================================================
# --- Admin Callbacks ---
# ============================================================
def subscription_management_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("💳 *Subscription Management*\nSelect action:",
                              call.message.chat.id, call.message.message_id,
                              reply_markup=create_subscription_menu(), parse_mode='Markdown')
    except Exception as e: logger.error(f"Error showing sub menu: {e}")

def stats_callback(call):
    bot.answer_callback_query(call.id)
    _logic_statistics(call.message)
    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id,
                                      reply_markup=create_main_menu_inline(call.from_user.id))
    except Exception: pass

def toggle_autohost_callback(call):
    global auto_host_enabled
    auto_host_enabled = not auto_host_enabled
    _save_auto_host(auto_host_enabled)
    bot.answer_callback_query(call.id, "⚡ Auto Hosting ON" if auto_host_enabled else "⚡ Auto Hosting OFF")
    try:
        bot.edit_message_text(admin_panel_text(), call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_panel(), parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): logger.error(f"autohost toggle refresh: {e}")

def lock_bot_callback(call):
    global bot_locked; bot_locked = True
    logger.warning(f"Bot lock state set to {bot_locked} by Admin {call.from_user.id}")
    bot.answer_callback_query(call.id, "🔒 Bot is now Locked.")
    try:
        bot.edit_message_text(admin_panel_text(), call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_panel(), parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e): logger.error(f"Error refreshing admin panel after lock toggle: {e}")
    except Exception as e:
        logger.error(f"Error in lock_bot_callback: {e}")

def unlock_bot_callback(call):
    global bot_locked; bot_locked = False
    logger.warning(f"Bot lock state set to {bot_locked} by Admin {call.from_user.id}")
    bot.answer_callback_query(call.id, "🔓 Bot is now Unlocked.")
    try:
        bot.edit_message_text(admin_panel_text(), call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_panel(), parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e): logger.error(f"Error refreshing admin panel after lock toggle: {e}")
    except Exception as e:
        logger.error(f"Error in unlock_bot_callback: {e}")

def run_all_scripts_callback(call):
    _logic_run_all_scripts(call)

def broadcast_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "📢 Send message to broadcast.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_broadcast_message)

def admin_panel_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(admin_panel_text(), call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_panel(), parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e): logger.error(f"Error showing admin panel: {e}")
    except Exception as e: logger.error(f"Error showing admin panel: {e}")

def add_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👑 Enter User ID to promote to Admin.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_add_admin_id)

def process_add_admin_id(message):
    if message.from_user.id != OWNER_ID: bot.reply_to(message, "⚠️ Owner only."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Admin promotion cancelled."); return
    try:
        new_admin_id = int(message.text.strip())
        if new_admin_id <= 0: raise ValueError("ID must be positive")
        if new_admin_id == OWNER_ID: bot.reply_to(message, "⚠️ Owner is already Owner."); return
        if new_admin_id in admin_ids: bot.reply_to(message, f"⚠️ User `{new_admin_id}` is already an Admin.", parse_mode='Markdown'); return
        add_admin_db(new_admin_id)
        bot.reply_to(message, f"✅ User `{new_admin_id}` promoted to Admin.", parse_mode='Markdown')
        try: bot.send_message(new_admin_id, "🎉 Congrats! You are now an Admin.")
        except Exception: pass
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "👑 Enter User ID to promote or /cancel.")
        bot.register_next_step_handler(msg, process_add_admin_id)
    except Exception as e: logger.error(f"Error adding admin: {e}"); bot.reply_to(message, "❌ Error.")

def remove_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👑 Enter User ID of Admin to remove.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_admin_id)

def process_remove_admin_id(message):
    if message.from_user.id != OWNER_ID: bot.reply_to(message, "⚠️ Owner only."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Admin removal cancelled."); return
    try:
        admin_id_remove = int(message.text.strip())
        if admin_id_remove <= 0: raise ValueError("ID must be positive")
        if admin_id_remove == OWNER_ID: bot.reply_to(message, "⚠️ Cannot remove Owner."); return
        if admin_id_remove not in admin_ids: bot.reply_to(message, f"⚠️ User `{admin_id_remove}` is not an Admin.", parse_mode='Markdown'); return
        if remove_admin_db(admin_id_remove):
            bot.reply_to(message, f"✅ Admin `{admin_id_remove}` removed.", parse_mode='Markdown')
            try: bot.send_message(admin_id_remove, "ℹ️ You are no longer an Admin.")
            except Exception: pass
        else: bot.reply_to(message, f"❌ Failed to remove admin `{admin_id_remove}`.", parse_mode='Markdown')
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "👑 Enter Admin ID to remove or /cancel.")
        bot.register_next_step_handler(msg, process_remove_admin_id)
    except Exception as e: logger.error(f"Error removing admin: {e}"); bot.reply_to(message, "❌ Error.")

def list_admins_callback(call):
    bot.answer_callback_query(call.id)
    try:
        admin_list_str = "\n".join(
            f"• `{aid}` {'👑 Owner' if aid == OWNER_ID else '🛡️ Admin'}"
            for aid in sorted(list(admin_ids))
        )
        if not admin_list_str: admin_list_str = "(No admins configured)"
        bot.edit_message_text(f"👑 *Current Admins:*\n\n{admin_list_str}",
                              call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_panel(), parse_mode='Markdown')
    except Exception as e: logger.error(f"Error listing admins: {e}")

def add_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID & days (e.g., `12345678 30`).\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_add_subscription_details)

def process_add_subscription_details(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Sub add cancelled."); return
    try:
        parts = message.text.split()
        if len(parts) != 2: raise ValueError("Incorrect format")
        sub_user_id = int(parts[0].strip()); days = int(parts[1].strip())
        if sub_user_id <= 0 or days <= 0: raise ValueError("User ID/days must be positive")
        current_expiry = user_subscriptions.get(sub_user_id, {}).get('expiry')
        start_date = datetime.now()
        if current_expiry and current_expiry > start_date: start_date = current_expiry
        new_expiry = start_date + timedelta(days=days)
        save_subscription(sub_user_id, new_expiry)
        bot.reply_to(message, f"✅ Sub for `{sub_user_id}` extended by `{days}` days.\nNew expiry: `{new_expiry:%Y-%m-%d}`", parse_mode='Markdown')
        try: bot.send_message(sub_user_id, f"🎉 Sub activated/extended by {days} days! Expires: `{new_expiry:%Y-%m-%d}`.", parse_mode='Markdown')
        except Exception: pass
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid: {md_escape(e)}. Format: `ID days` or /cancel.", parse_mode='Markdown')
        msg = bot.send_message(message.chat.id, "💳 Enter User ID & days, or /cancel.")
        bot.register_next_step_handler(msg, process_add_subscription_details)
    except Exception as e: logger.error(f"Error adding sub: {e}"); bot.reply_to(message, "❌ Error.")

def remove_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID to remove sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_subscription_id)

def process_remove_subscription_id(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Sub removal cancelled."); return
    try:
        sub_user_id = int(message.text.strip())
        if sub_user_id not in user_subscriptions: bot.reply_to(message, f"⚠️ User `{sub_user_id}` has no active sub.", parse_mode='Markdown'); return
        remove_subscription_db(sub_user_id)
        bot.reply_to(message, f"✅ Sub for `{sub_user_id}` removed.", parse_mode='Markdown')
        try: bot.send_message(sub_user_id, "ℹ️ Your subscription was removed by admin.")
        except Exception: pass
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID to remove sub, or /cancel.")
        bot.register_next_step_handler(msg, process_remove_subscription_id)
    except Exception as e: logger.error(f"Error removing sub: {e}"); bot.reply_to(message, "❌ Error.")

def check_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID to check sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_check_subscription_id)

def process_check_subscription_id(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Sub check cancelled."); return
    try:
        sub_user_id = int(message.text.strip())
        if sub_user_id in user_subscriptions:
            expiry_dt = user_subscriptions[sub_user_id].get('expiry')
            if expiry_dt:
                if expiry_dt > datetime.now():
                    days_left = (expiry_dt - datetime.now()).days
                    bot.reply_to(message, f"✅ User `{sub_user_id}` has active sub.\nExpires: `{expiry_dt:%Y-%m-%d %H:%M}` (`{days_left}` days left).", parse_mode='Markdown')
                else:
                    bot.reply_to(message, f"⚠️ User `{sub_user_id}` sub expired on `{expiry_dt:%Y-%m-%d}`.", parse_mode='Markdown')
                    remove_subscription_db(sub_user_id)
            else: bot.reply_to(message, f"⚠️ User `{sub_user_id}` in sub list but expiry missing.", parse_mode='Markdown')
        else: bot.reply_to(message, f"ℹ️ User `{sub_user_id}` has no subscription.", parse_mode='Markdown')
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID to check, or /cancel.")
        bot.register_next_step_handler(msg, process_check_subscription_id)
    except Exception as e: logger.error(f"Error checking sub: {e}"); bot.reply_to(message, "❌ Error.")

# ============================================================
# --- User Management Callbacks ---
# ============================================================
def user_management_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(
            "👥 *User Management*\nSelect an action:",
            call.message.chat.id, call.message.message_id,
            reply_markup=create_user_management_menu(), parse_mode='Markdown'
        )
    except Exception as e: logger.error(f"Error showing user management: {e}")

def view_user_files_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🔍 Enter User ID to view their files:\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_view_user_files_id)

def ban_user_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
                           "🚫 Enter User ID and reason to ban.\n"
                           "Format: `user_id reason`\nExample: `12345678 Spamming`\n/cancel to abort.",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_ban_user)

def process_ban_user(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Ban cancelled."); return
    try:
        parts = message.text.strip().split(None, 1)
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Format: `user_id reason`\nExample: `12345678 Spamming`", parse_mode='Markdown')
            return
        user_id = int(parts[0])
        reason = parts[1]
        if user_id <= 0: raise ValueError("ID must be positive")
        if user_id == OWNER_ID: bot.reply_to(message, "⚠️ Cannot ban the Owner."); return
        if user_id in admin_ids: bot.reply_to(message, "⚠️ Cannot ban an Admin."); return
        if ban_user_db(user_id, reason, admin_id):
            bot.reply_to(message, f"✅ User `{user_id}` banned.\n📝 Reason: {reason}", parse_mode='Markdown')
            # Stop all scripts for banned user
            for project_name, _, _ in user_files.get(user_id, []):
                script_key = f"{user_id}_{project_name}"
                if script_key in bot_scripts:
                    kill_process_tree(bot_scripts[script_key])
                    del bot_scripts[script_key]
            try: bot.send_message(user_id, f"🚫 You have been banned from this bot.\nReason: {reason}")
            except Exception: pass
        else:
            bot.reply_to(message, "❌ Failed to ban user.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error banning user: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

def unban_user_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "✅ Enter User ID to unban.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_unban_user)

def process_unban_user(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Unban cancelled."); return
    try:
        user_id = int(message.text.strip())
        if user_id not in banned_users:
            bot.reply_to(message, f"ℹ️ User `{user_id}` is not banned.", parse_mode='Markdown'); return
        if unban_user_db(user_id):
            bot.reply_to(message, f"✅ User `{user_id}` has been unbanned.", parse_mode='Markdown')
            try: bot.send_message(user_id, "✅ Your ban has been lifted. You can use the bot again.")
            except Exception: pass
        else:
            bot.reply_to(message, "❌ Failed to unban user.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error unbanning user: {e}"); bot.reply_to(message, f"❌ Error: {str(e)}")

def user_info_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👤 Enter User ID to get info.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_user_info)

def process_user_info(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Info request cancelled."); return
    try:
        user_id = int(message.text.strip())
        if user_id <= 0: raise ValueError("ID must be positive")
        parts = [f"👤 *User ID:* `{user_id}`"]
        if user_id == OWNER_ID: parts.append("👑 *Status:* Owner")
        elif user_id in admin_ids: parts.append("🛡️ *Status:* Admin")
        elif user_id in banned_users: parts.append("🚫 *Status:* Banned")
        elif user_id in user_subscriptions:
            expiry = user_subscriptions[user_id].get('expiry')
            if expiry and expiry > datetime.now():
                days_left = (expiry - datetime.now()).days
                parts.append(f"⭐ *Status:* Premium (Expires in `{days_left}` days)")
            else: parts.append("🆓 *Status:* Free User (Expired sub)")
        else: parts.append("🆓 *Status:* Free User")
        file_count = get_user_file_count(user_id)
        file_limit = get_user_file_limit(user_id)
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        parts.append(f"📁 *Files:* `{file_count}/{limit_str}`")
        if user_id in user_limits: parts.append(f"⚙️ *Custom Limit:* `{user_limits[user_id]}`")
        running = sum(1 for pn, _, _ in user_files.get(user_id, []) if is_bot_running(user_id, pn))
        parts.append(f"🤖 *Running Scripts:* `{running}`")
        if user_id in active_users: parts.append("🟢 *Activity:* Active user")
        bot.reply_to(message, "\n".join(parts), parse_mode='Markdown')
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error getting user info: {e}"); bot.reply_to(message, f"❌ Error: {str(e)}")

def all_users_callback(call):
    bot.answer_callback_query(call.id)
    try:
        if not active_users:
            bot.edit_message_text("👥 *No active users yet.*", call.message.chat.id,
                                  call.message.message_id, parse_mode='Markdown')
            return
        users_list = list(active_users)
        chunk_size = 20
        total_pages = (len(users_list) + chunk_size - 1) // chunk_size
        display_users_list(call.message.chat.id, call.message.message_id, users_list, 0, total_pages, chunk_size)
    except Exception as e:
        logger.error(f"Error displaying all users: {e}")
        bot.answer_callback_query(call.id, "Error displaying users.", show_alert=True)

def display_users_list(chat_id, message_id, users_list, page, total_pages, chunk_size):
    start_idx = page * chunk_size
    end_idx = min(start_idx + chunk_size, len(users_list))
    user_chunk = users_list[start_idx:end_idx]
    msg_text = f"👥 *Active Users* (Page `{page + 1}/{total_pages}`)\n"
    msg_text += f"📊 Total: `{len(users_list)}` | 🚫 Banned: `{len(banned_users)}`\n\n"
    msg_text += "👇 Tap any user to open their file control panel:"
    markup = types.InlineKeyboardMarkup(row_width=1)
    for uid in user_chunk:
        if uid == OWNER_ID: s = "👑"
        elif uid in admin_ids: s = "🛡️"
        elif uid in banned_users: s = "🚫"
        elif uid in user_subscriptions and user_subscriptions[uid].get('expiry', datetime.min) > datetime.now(): s = "⭐"
        else: s = "🆓"
        file_count = get_user_file_count(uid)
        running = sum(1 for pn, _, _ in user_files.get(uid, []) if is_bot_running(uid, pn))
        markup.add(make_colored_button(
            f"{s} {uid}  |  📁 {file_count}  |  🟢 {running}",
            callback_data=f"admin_user_files_{uid}"
        ))
    if total_pages > 1:
        page_buttons = []
        if page > 0:
            page_buttons.append(make_colored_button("⬅️", callback_data=f"users_page_{page-1}"))
        page_buttons.append(make_colored_button(f"{page+1}/{total_pages}", callback_data="noop"))
        if page < total_pages - 1:
            page_buttons.append(make_colored_button("➡️", callback_data=f"users_page_{page+1}"))
        markup.row(*page_buttons)
    markup.row(make_colored_button("🔙 Back to User Mgmt", callback_data='user_management'))
    try:
        bot.edit_message_text(msg_text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception as e: logger.error(f"Error editing users list: {e}")

def admin_user_files_callback(call):
    """Open full file control panel for a user clicked from All Users list."""
    bot.answer_callback_query(call.id)
    try:
        target_user_id = int(call.data.split('_')[3])
        _show_user_files_admin_inline(call.message.chat.id, call.message.message_id, target_user_id)
    except Exception as e:
        logger.error(f"Error in admin_user_files_callback: {e}")
        bot.answer_callback_query(call.id, "Error opening user panel.", show_alert=True)

def _show_user_files_admin_inline(chat_id, message_id, target_user_id):
    """Show full file control panel for a user (edits current message)."""
    files_list = user_files.get(target_user_id, [])
    if target_user_id == OWNER_ID: s = "👑 Owner"
    elif target_user_id in admin_ids: s = "🛡️ Admin"
    elif target_user_id in banned_users: s = "🚫 Banned"
    elif target_user_id in user_subscriptions and user_subscriptions[target_user_id].get('expiry', datetime.min) > datetime.now(): s = "⭐ Premium"
    else: s = "🆓 Free User"
    running_count = sum(1 for pn, _, _ in files_list if is_bot_running(target_user_id, pn))
    file_limit = get_user_file_limit(target_user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "∞"
    text = (f"👤 *User Project Control Panel*\n\n"
            f"🆔 ID: `{target_user_id}`\n"
            f"🔰 Status: {s}\n"
            f"📁 Projects: `{len(files_list)}/{limit_str}` | 🟢 Running: `{running_count}`\n\n")
    markup = types.InlineKeyboardMarkup(row_width=1)
    if not files_list:
        text += "_(No projects uploaded yet)_"
    else:
        text += "Tap a project to manage:"
        for project_name, main_file, file_type in sorted(files_list):
            is_running = is_bot_running(target_user_id, project_name)
            status_icon = "🟢" if is_running else "🔴"
            markup.add(make_colored_button(
                f"{status_icon} {project_name}",
                callback_data=f"umfile_{target_user_id}_{project_name}"
            ))
    markup.row(make_colored_button("🔙 Back to All Users", callback_data='all_users'))
    try:
        bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing user files admin inline: {e}")
        bot.send_message(chat_id, text, reply_markup=markup, parse_mode='Markdown')

def handle_users_page(call):
    try:
        page = int(call.data.split('_')[2])
        users_list = list(active_users)
        chunk_size = 20
        total_pages = (len(users_list) + chunk_size - 1) // chunk_size
        if 0 <= page < total_pages:
            bot.answer_callback_query(call.id)
            display_users_list(call.message.chat.id, call.message.message_id, users_list, page, total_pages, chunk_size)
    except Exception as e:
        logger.error(f"Error handling users page: {e}")
        bot.answer_callback_query(call.id, "Error.", show_alert=True)

def set_user_limit_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
                           "🔧 Enter User ID and new limit.\nFormat: `user_id limit`\n/cancel to abort.",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_set_user_limit)

def pending_files_callback(call):
    bot.answer_callback_query(call.id)
    _show_pending_files(call.message.chat.id, call.message.message_id)

def _show_pending_files(chat_id, message_id=None):
    """Show users who have pending files awaiting admin approval."""
    users_with_pending = set()
    for uid, files in pending_script_files.items():
        if files: users_with_pending.add(uid)
    for uid, files in pending_zip_files.items():
        if files: users_with_pending.add(uid)

    back_markup = types.InlineKeyboardMarkup()
    back_markup.row(make_colored_button("🔙 Back to Main", callback_data='back_to_main'))

    if not users_with_pending:
        text = "📋 *Pending Files*\n\n✅ No files awaiting approval."
        if message_id:
            try: bot.edit_message_text(text, chat_id, message_id, reply_markup=back_markup, parse_mode='Markdown')
            except Exception: bot.send_message(chat_id, text, reply_markup=back_markup, parse_mode='Markdown')
        else:
            bot.send_message(chat_id, text, reply_markup=back_markup, parse_mode='Markdown')
        return

    total_files = sum(
        len(pending_script_files.get(uid, {})) + len(pending_zip_files.get(uid, {}))
        for uid in users_with_pending
    )
    text = (f"📋 *Pending Files*\n\n"
            f"📊 `{total_files}` file(s) from `{len(users_with_pending)}` user(s) awaiting review\n\n"
            f"👇 Tap a user to review their files:")

    markup = types.InlineKeyboardMarkup(row_width=1)
    for uid in sorted(users_with_pending):
        script_count = len(pending_script_files.get(uid, {}))
        zip_count = len(pending_zip_files.get(uid, {}))
        total = script_count + zip_count
        has_danger = (
            any(not info.get('is_safe', True) for info in pending_script_files.get(uid, {}).values())
            or any(
                bool(entry.get('patterns')) if isinstance(entry, dict) else False
                for entry in pending_zip_files.get(uid, {}).values()
            )
        )
        danger_icon = "🚨 " if has_danger else "📁 "
        markup.add(make_colored_button(
            f"{danger_icon}User {uid} — {total} file(s)" + (" [DANGER]" if has_danger else ""),
            callback_data=f"pending_user_{uid}"
        ))
    markup.row(make_colored_button("🔙 Back to Main", callback_data='back_to_main'))

    if message_id:
        try: bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
        except Exception: bot.send_message(chat_id, text, reply_markup=markup, parse_mode='Markdown')
    else:
        bot.send_message(chat_id, text, reply_markup=markup, parse_mode='Markdown')

def _show_pending_user_files(chat_id, message_id, target_user_id):
    """Show all pending files for a specific user with full security details, approve/reject, and chat."""
    script_files = dict(pending_script_files.get(target_user_id, {}))
    zip_files_dict = dict(pending_zip_files.get(target_user_id, {}))

    back_markup = types.InlineKeyboardMarkup()
    back_markup.row(make_colored_button("🔙 Back to Pending", callback_data='pending_files'))

    if not script_files and not zip_files_dict:
        try: bot.edit_message_text(f"✅ No pending projects for User `{target_user_id}`.", chat_id, message_id, reply_markup=back_markup, parse_mode='Markdown')
        except Exception: bot.send_message(chat_id, f"✅ No pending projects for User `{target_user_id}`.", reply_markup=back_markup, parse_mode='Markdown')
        return

    text = f"📋 *Pending Projects — User* `{target_user_id}`\n\n"
    markup = types.InlineKeyboardMarkup(row_width=2)

    for project_name, info in script_files.items():
        ftype = info.get('type', '?')
        main_file = info.get('main_file', project_name)
        is_safe = info.get('is_safe', True)
        security_msg_raw = info.get('security_msg', '')

        if is_safe:
            safety_line = "🛡️ Security: ✅ *Safe*"
        else:
            file_path = info.get('path', '')
            found_patterns = []
            if file_path and os.path.exists(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                    found_patterns = [p for p in DANGEROUS_PATTERNS if re.search(p, content, re.IGNORECASE)]
                except Exception:
                    pass
            if found_patterns:
                pattern_lines = '\n'.join(f"  ⚠️ `{p}`" for p in found_patterns[:15])
                if len(found_patterns) > 15:
                    pattern_lines += f"\n  ... and `{len(found_patterns) - 15}` more"
                safety_line = f"🚨 *DANGEROUS* — `{len(found_patterns)}` pattern(s):\n{pattern_lines}"
            else:
                safety_line = f"🚨 *DANGEROUS*\n  ⚠️ `{security_msg_raw}`"

        text += f"📦 *Project:* `{project_name}`\n?? *Main File:* `{main_file}` (`{ftype}`)\n{safety_line}\n\n"
        danger_label = "🚨 " if not is_safe else ""
        markup.add(make_colored_button(f"📦 {danger_label}{project_name}", callback_data='noop'))
        markup.row(
            make_colored_button("✅ Approve", callback_data=f"approve_file_{target_user_id}_{project_name}"),
            make_colored_button("❌ Reject", callback_data=f"reject_file_{target_user_id}_{project_name}")
        )

    for project_name, zip_entry in zip_files_dict.items():
        zip_found_patterns = zip_entry.get('patterns', []) if isinstance(zip_entry, dict) else []
        main_file = zip_entry.get('main_file', '(auto-detect)') if isinstance(zip_entry, dict) else '(auto-detect)'
        file_name_zip = zip_entry.get('file_name_zip', f"{project_name}.zip") if isinstance(zip_entry, dict) else f"{project_name}.zip"

        if zip_found_patterns:
            zip_pattern_lines = '\n'.join(f"  ⚠️ `{p}`" for p in zip_found_patterns[:15])
            if len(zip_found_patterns) > 15:
                zip_pattern_lines += f"\n  ... and `{len(zip_found_patterns) - 15}` more"
            zip_safety_line = f"🚨 *DANGEROUS* — `{len(zip_found_patterns)}` pattern(s):\n{zip_pattern_lines}"
            zip_danger_label = "🚨 "
        else:
            zip_safety_line = "🛡️ Security: ✅ *Safe*"
            zip_danger_label = ""

        text += f"📦 *Project:* `{project_name}`\n📁 *Archive:* `{file_name_zip}`\n📄 *Main File:* `{main_file or '(auto-detect)'}`\n{zip_safety_line}\n\n"
        markup.add(make_colored_button(f"📦 {zip_danger_label}{project_name}", callback_data='noop'))
        markup.row(
            make_colored_button("✅ Approve", callback_data=f"approve_zip_{target_user_id}_{project_name}"),
            make_colored_button("❌ Reject", callback_data=f"reject_zip_{target_user_id}_{project_name}")
        )

    markup.row(make_colored_button(f"💬 Chat with User {target_user_id}", callback_data=f"chat_user_{target_user_id}"))
    markup.row(make_colored_button("🔙 Back to Pending Users", callback_data='pending_files'))

    try: bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception: bot.send_message(chat_id, text, reply_markup=markup, parse_mode='Markdown')

def pending_user_callback(call):
    """Handle click on a user in the pending files list."""
    try: bot.answer_callback_query(call.id)
    except Exception: pass  # may already be expired if queue was busy
    try:
        target_user_id = int(call.data.split('_')[2])
        # Run in a thread so the telebot worker is never blocked by rendering
        threading.Thread(
            target=_show_pending_user_files,
            args=(call.message.chat.id, call.message.message_id, target_user_id),
            daemon=True
        ).start()
    except Exception as e:
        logger.error(f"Error in pending_user_callback: {e}")

def chat_user_callback(call):
    """Allow admin to send a chat message to a user."""
    bot.answer_callback_query(call.id)
    try:
        target_user_id = int(call.data.split('_')[2])
        msg = bot.send_message(
            call.message.chat.id,
            f"💬 *Send message to User* `{target_user_id}`\n\nType your message below, or /cancel to abort.",
            parse_mode='Markdown'
        )
        bot.register_next_step_handler(msg, lambda m: process_admin_chat_user(m, target_user_id))
    except Exception as e:
        logger.error(f"Error in chat_user_callback: {e}")

def process_admin_chat_user(message, target_user_id):
    """Process and send admin's message to a user."""
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text and message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Message cancelled."); return
    try:
        bot.send_message(target_user_id,
                         f"📨 *Message from Admin:*\n\n{message.text or '(Media message)'}",
                         parse_mode='Markdown')
        bot.reply_to(message, f"✅ Message sent to User `{target_user_id}` successfully.", parse_mode='Markdown')
    except Exception as e:
        bot.reply_to(message, f"❌ Failed to deliver message: `{md_escape(e)}`", parse_mode='Markdown')

def process_set_user_limit(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Cancelled."); return
    try:
        parts = message.text.split()
        if len(parts) != 2: raise ValueError("Format: user_id limit")
        user_id = int(parts[0]); limit = int(parts[1])
        if user_id <= 0 or limit <= 0: raise ValueError("ID and limit must be positive")
        if set_user_limit_db(user_id, limit, message.from_user.id):
            bot.reply_to(message, f"✅ File limit set to `{limit}` for user `{user_id}`.", parse_mode='Markdown')
            try: bot.send_message(user_id, f"⚙️ Your file limit has been set to `{limit}`.", parse_mode='Markdown')
            except Exception: pass
        else: bot.reply_to(message, "❌ Failed to set limit.")
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid input: {md_escape(e)}\nFormat: `user_id limit`", parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error setting limit: {e}"); bot.reply_to(message, f"❌ Error: {str(e)}")

def remove_user_limit_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🗑️ Enter User ID to remove custom limit.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_user_limit)

def process_remove_user_limit(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "❌ Cancelled."); return
    try:
        user_id = int(message.text.strip())
        if user_id not in user_limits:
            bot.reply_to(message, f"ℹ️ User `{user_id}` has no custom limit.", parse_mode='Markdown'); return
        if remove_user_limit_db(user_id):
            bot.reply_to(message, f"✅ Custom limit removed for user `{user_id}`.", parse_mode='Markdown')
            try: bot.send_message(user_id, "⚙️ Your custom file limit has been removed.")
            except Exception: pass
        else: bot.reply_to(message, "❌ Failed to remove limit.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error removing limit: {e}"); bot.reply_to(message, f"❌ Error: {str(e)}")

# ============================================================
# --- File Approval Callbacks ---
# ============================================================
def process_approve_file(call):
    """Approve a pending .py or .js file."""
    data_parts = call.data.split('_', 3)
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    user_id = int(data_parts[2])
    project_name = data_parts[3]
    if user_id not in pending_script_files or project_name not in pending_script_files[user_id]:
        bot.answer_callback_query(call.id, "❌ Pending entry not found.", show_alert=True); return
    entry = pending_script_files[user_id][project_name]
    file_path = entry['path']
    file_type = entry['type']
    main_file = entry.get('main_file', os.path.basename(file_path))
    project_folder = os.path.dirname(file_path)
    if not os.path.exists(file_path):
        bot.answer_callback_query(call.id, "❌ File not found.", show_alert=True); return
    try:
        _ctx = UserCtx(user_id)
        if not has_active_plan(user_id):
            try: bot.send_message(user_id, f"✅ `{project_name}` অ্যাপ্রুভ হয়েছে, কিন্তু আপনার প্ল্যান নেই/মেয়াদ শেষ, তাই বট চালানো যাচ্ছে না। 🛒 Plans থেকে প্ল্যান কিনুন।", parse_mode='Markdown')
            except Exception: pass
            try: bot.send_message(call.message.chat.id, f"⚠️ User `{user_id}` এর active plan নেই — `{project_name}` চালু হবে না। আগে প্ল্যান দিন।", parse_mode='Markdown')
            except Exception: pass
        if file_type == 'js': handle_js_file(file_path, user_id, project_folder, main_file, _ctx, project_name)
        elif file_type == 'py': handle_py_file(file_path, user_id, project_folder, main_file, _ctx, project_name)
        # Clean up from pending
        del pending_script_files[user_id][project_name]
        if not pending_script_files[user_id]: del pending_script_files[user_id]
        remove_pending_script_db(user_id, project_name)
        bot.answer_callback_query(call.id, "✅ Project approved!")
        bot.edit_message_text(f"✅ Project `{project_name}` approved for user `{user_id}`.",
                              call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        try: bot.send_message(user_id, f"✅ Your project `{project_name}` has been approved. Starting now - you will get a message when it is running.", parse_mode='Markdown')
        except Exception: pass
        remaining = len(pending_script_files.get(user_id, {})) + len(pending_zip_files.get(user_id, {}))
        if remaining > 0:
            try: _show_pending_user_files(call.message.chat.id, call.message.message_id, user_id)
            except Exception: pass
    except Exception as e:
        logger.error(f"Error processing approved file: {e}")
        bot.answer_callback_query(call.id, "❌ Error processing file.", show_alert=True)

def process_reject_file(call):
    """Reject a pending .py or .js file."""
    data_parts = call.data.split('_', 3)
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    user_id = int(data_parts[2])
    project_name = data_parts[3]
    if user_id in pending_script_files and project_name in pending_script_files[user_id]:
        entry = pending_script_files[user_id][project_name]
        file_path = entry.get('path', '')
        if file_path and os.path.exists(file_path):
            try: os.remove(file_path)
            except Exception as e: logger.error(f"Error deleting rejected file: {e}")
        del pending_script_files[user_id][project_name]
        if not pending_script_files[user_id]: del pending_script_files[user_id]
        remove_pending_script_db(user_id, project_name)
    bot.answer_callback_query(call.id, "❌ Project rejected!")
    bot.edit_message_text(f"❌ Project `{project_name}` rejected for user `{user_id}`.",
                          call.message.chat.id, call.message.message_id, parse_mode='Markdown')
    try: bot.send_message(user_id, f"❌ Your project `{project_name}` was rejected for security reasons.", parse_mode='Markdown')
    except Exception: pass
    remaining = len(pending_script_files.get(user_id, {})) + len(pending_zip_files.get(user_id, {}))
    if remaining > 0:
        try: _show_pending_user_files(call.message.chat.id, call.message.message_id, user_id)
        except Exception: pass

def process_approve_zip(call):
    """Approve a pending ZIP file."""
    data_parts = call.data.split('_', 3)
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    user_id = int(data_parts[2])
    project_name = data_parts[3]
    if user_id in pending_zip_files and project_name in pending_zip_files[user_id]:
        zip_entry = pending_zip_files[user_id][project_name]
        file_content = zip_entry['content'] if isinstance(zip_entry, dict) else zip_entry
        file_name_zip = zip_entry.get('file_name_zip', f"{project_name}.zip") if isinstance(zip_entry, dict) else f"{project_name}.zip"
        main_file = zip_entry.get('main_file') if isinstance(zip_entry, dict) else None
        user_folder = get_user_folder(user_id)
        try:
            del pending_zip_files[user_id][project_name]
            if not pending_zip_files[user_id]: del pending_zip_files[user_id]
            remove_pending_zip_db(user_id, project_name)
            bot.answer_callback_query(call.id, "✅ Archive approved!")
            bot.edit_message_text(f"✅ Archive for project `{project_name}` approved for user `{user_id}`.",
                                  call.message.chat.id, call.message.message_id, parse_mode='Markdown')
            try: bot.send_message(user_id, f"✅ Your project `{project_name}` archive has been approved and is being processed...", parse_mode='Markdown')
            except Exception: pass
            threading.Thread(target=process_zip_file, args=(file_content, file_name_zip, user_id, user_folder, UserCtx(user_id), project_name, main_file)).start()
        except Exception as e:
            logger.error(f"Error processing approved zip: {e}", exc_info=True)
            bot.answer_callback_query(call.id, "❌ Error processing archive.", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "❌ File content not found. Ask user to re-upload.", show_alert=True)

def process_reject_zip(call):
    """Reject a pending ZIP file."""
    data_parts = call.data.split('_', 3)
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    user_id = int(data_parts[2])
    project_name = data_parts[3]
    if user_id in pending_zip_files and project_name in pending_zip_files[user_id]:
        del pending_zip_files[user_id][project_name]
        if not pending_zip_files[user_id]: del pending_zip_files[user_id]
        remove_pending_zip_db(user_id, project_name)
    bot.answer_callback_query(call.id, "❌ Archive rejected!")
    bot.edit_message_text(f"❌ Archive for project `{project_name}` rejected for user `{user_id}`.",
                          call.message.chat.id, call.message.message_id, parse_mode='Markdown')
    try: bot.send_message(user_id, f"❌ Your project `{project_name}` archive was rejected for security reasons.", parse_mode='Markdown')
    except Exception: pass

# ============================================================
# --- Force Join Channel Callbacks ---
# ============================================================
def set_force_join_callback(call):
    """Admin: prompt to add a mandatory join channel via username, chat ID, or forwarded message."""
    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        "📢 *Add Force Channel*\n"
        "──────────────────────\n"
        "Send the channel in any of these ways:\n\n"
        "🔗 *Username*  →  `@mychannel`\n"
        "🆔 *Chat ID*   →  `-1001234567890`\n"
        "📨 *Forward*   →  Forward any message from the channel\n\n"
        "──────────────────────\n"
        "⚠️ Make sure this bot is an *admin* in that channel first.\n\n"
        "❌ /cancel to abort.",
        parse_mode='Markdown'
    )
    bot.register_next_step_handler(msg, process_set_force_join)

def process_set_force_join(message):
    global force_join_channels
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text and message.text.strip().lower() == '/cancel':
        bot.reply_to(message, "❌ Cancelled."); return

    channel = None

    # Method 1: Forwarded message from a channel
    if message.forward_from_chat and message.forward_from_chat.type == 'channel':
        channel = message.forward_from_chat.username
        if channel:
            channel = f"@{channel}"
        else:
            channel = str(message.forward_from_chat.id)

    # Method 2: Text input — username or chat ID
    elif message.text:
        raw = message.text.strip()
        if raw.lstrip('-').isdigit():
            channel = raw
        else:
            channel = raw if raw.startswith('@') else f"@{raw}"
    else:
        bot.reply_to(message,
            "⚠️ Could not detect channel.\n"
            "Send a `@username`, a chat ID like `-1001234567890`, or forward a message from the channel.",
            parse_mode='Markdown')
        return

    # Verify bot can access the channel
    try:
        chat_info = bot.get_chat(channel)
        channel = f"@{chat_info.username}" if chat_info.username else str(chat_info.id)
        title = chat_info.title or channel
    except Exception:
        bot.reply_to(message,
            f"❌ *Could not access* `{channel}`\n"
            "──────────────────────\n"
            "Please check that:\n\n"
            "› Channel *exists*\n"
            "› This bot is an *admin* in the channel\n"
            "› The username/ID is *correct*",
            parse_mode='Markdown')
        return

    # Generate invite link — works for both public and private channels
    try:
        invite_link = bot.export_chat_invite_link(channel)
    except Exception:
        # Fallback for public channels if export fails
        invite_link = f"https://t.me/{channel.lstrip('@')}" if channel.startswith('@') else None

    if any(e['channel'] == channel for e in force_join_channels):
        bot.reply_to(message, f"ℹ️ *{title}* is already in the mandatory join list.", parse_mode='Markdown')
        return

    force_join_channels.append({'channel': channel, 'title': title, 'invite_link': invite_link})
    add_force_join_channel_db(channel, title, invite_link, message.from_user.id)
    bot.reply_to(message,
        f"✅ *{title}* added to mandatory join list.\n"
        f"📋 Total channels: *{len(force_join_channels)}*",
        parse_mode='Markdown')
    logger.info(f"Force join channel added: {title} ({channel}) by {message.from_user.id}")

def remove_force_join_callback(call):
    """Admin: remove a specific channel from the mandatory join list."""
    global force_join_channels
    channel = call.data[len('remove_force_join_'):]
    entry = next((e for e in force_join_channels if e['channel'] == channel), None)
    if not entry:
        bot.answer_callback_query(call.id, "ℹ️ Channel not in list.", show_alert=True); return
    force_join_channels.remove(entry)
    remove_force_join_channel_db(channel)
    bot.answer_callback_query(call.id, f"✅ {entry['title']} removed!")
    logger.info(f"Force join channel removed: {entry['title']} ({channel}) by {call.from_user.id}")
    # Refresh panel inline
    markup = types.InlineKeyboardMarkup(row_width=1)
    if force_join_channels:
        for e in force_join_channels:
            markup.add(make_colored_button(
                f"🔴 Remove {e['title']}", callback_data=f"remove_force_join_{e['channel']}"))
    markup.add(make_colored_button("➕ Add Channel", callback_data="set_force_join"))
    if force_join_channels:
        ch_list = '\n'.join(f"  {i+1}. *{e['title']}*" for i, e in enumerate(force_join_channels))
        status = (
            f"🔒 *Access restricted — {len(force_join_channels)} channel(s) active.*\n"
            f"Users must join all channels before using this bot.\n\n"
            f"──────────────────────\n"
            f"📋 *Required Channels:*\n{ch_list}\n\n"
            f"──────────────────────\n"
            f"👇 Manage channels below:"
        )
    else:
        status = (
            "🔕 *No channels active.*\n"
            "Users can access the bot freely.\n\n"
            "──────────────────────\n"
            "👇 Add a channel to restrict access:"
        )
    try:
        bot.edit_message_text(
            f"   📢 Force Join Channels\n"
            f"──────────────────────\n"
            f"{status}",
            call.message.chat.id, call.message.message_id,
            parse_mode='Markdown', reply_markup=markup)
    except Exception: pass

def check_joined_callback(call):
    """User presses 'I've Joined All' — re-check membership for all channels."""
    user_id = call.from_user.id
    if not force_join_channels:
        bot.answer_callback_query(call.id, "✅ No restriction active.")
        return
    unjoined = [e for e in force_join_channels if not is_user_in_channel(user_id, e['channel'])]
    if not unjoined:
        bot.answer_callback_query(call.id, "✅ Verified! Welcome.", show_alert=True)
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception: pass
        bot.send_message(call.message.chat.id, "✅ Access granted! Use /start to continue.")
    else:
        titles = ', '.join(e['title'] for e in unjoined)
        bot.answer_callback_query(
            call.id,
            f"❌ Still not joined: {titles}",
            show_alert=True)

# ============================================================
# --- Cleanup ---
# ============================================================
def cleanup():
    logger.warning("Shutdown. Cleaning up processes...")
    script_keys_to_stop = list(bot_scripts.keys())
    if not script_keys_to_stop: logger.info("No scripts running."); return
    for key in script_keys_to_stop:
        if key in bot_scripts:
            logger.info(f"Stopping: {key}")
            kill_process_tree(bot_scripts[key])
    logger.warning("Cleanup finished.")
atexit.register(cleanup)

# ============================================================
# --- Member Button Editor (Admin Panel -> Member Buttons) ---
# Rename / hide member menu buttons and add custom reply buttons.
# ============================================================
def _mb_load():
    row = _db("SELECT value FROM settings WHERE key = 'member_buttons'", fetch='one')
    cfg = json.loads(row[0]) if row and row[0] else {}
    return {'rename': cfg.get('rename', {}), 'hidden': cfg.get('hidden', []), 'custom': cfg.get('custom', [])}

def _mb_save(cfg):
    _db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)',
        ('member_buttons', json.dumps(cfg, ensure_ascii=False)), write=True)

def _mb_plain(text):
    return _pe_split_label(text)[0]

def _mb_defaults():
    return [t for row in COMMAND_BUTTONS_LAYOUT_USER_SPEC for t in row]

_mb_orig_reply = create_reply_keyboard_main_menu
def create_reply_keyboard_main_menu(user_id):
    cfg = _mb_load()
    layout = ADMIN_COMMAND_BUTTONS_LAYOUT_USER_SPEC if user_id in admin_ids else COMMAND_BUTTONS_LAYOUT_USER_SPEC
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    for row in layout:
        buttons = []
        for t in row:
            if t in cfg['hidden']:
                continue
            b = make_reply_button(t)
            if t in cfg['rename']:
                b.text = _mb_plain(cfg['rename'][t])
            buttons.append(b)
        if buttons:
            markup.add(*buttons)
    for item in cfg['custom']:
        markup.add(make_reply_button(item['name']))
    return markup

_mb_orig_inline = create_main_menu_inline
def create_main_menu_inline(user_id):
    cfg = _mb_load()
    markup = _mb_orig_inline(user_id)
    hidden = {_mb_plain(t) for t in cfg['hidden']}
    rename = {_mb_plain(k): _mb_plain(v) for k, v in cfg['rename'].items()}
    rows = []
    for row in markup.keyboard:
        kept = [b for b in row if b.text not in hidden]
        for b in kept:
            b.text = rename.get(b.text, b.text)
        if kept:
            rows.append(kept)
    markup.keyboard = rows
    for i, item in enumerate(cfg['custom']):
        markup.row(make_colored_button(item['name'], callback_data=f'mbc_{i}'))
    return markup

_mb_orig_admin = create_admin_panel
def create_admin_panel():
    markup = _mb_orig_admin()
    markup.row(make_colored_button('✏️ Member Buttons', callback_data='mb_list', style='primary'))
    return markup

_mb_orig_pnm = bot.process_new_messages
def _mb_process_new_messages(new_messages):
    passed = []
    cfg = _mb_load()
    for m in new_messages:
        text = getattr(m, 'text', None)
        custom = next((c for c in cfg['custom'] if text in (c['name'], _mb_plain(c['name']))), None)
        if custom:
            if not is_user_banned(m.from_user.id):
                bot.send_message(m.chat.id, custom['reply'])
            continue
        for original, new in cfg['rename'].items():
            if text in (new, _mb_plain(new)):
                m.text = original
        passed.append(m)
    if passed:
        _mb_orig_pnm(passed)
bot.process_new_messages = _mb_process_new_messages

def _mb_show(chat_id, message_id=None):
    cfg = _mb_load()
    markup = types.InlineKeyboardMarkup(row_width=1)
    for i, t in enumerate(_mb_defaults()):
        mark = '🚫 ' if t in cfg['hidden'] else ''
        markup.add(types.InlineKeyboardButton(mark + cfg['rename'].get(t, t), callback_data=f'mb_e_{i}'))
    for i, item in enumerate(cfg['custom']):
        markup.add(types.InlineKeyboardButton(f"🗑️ Delete: {item['name']}", callback_data=f'mb_x_{i}'))
    markup.add(types.InlineKeyboardButton('➕ Add new button', callback_data='mb_add'))
    bot.send_message(chat_id, 'মেম্বার বাটন: যেটা বদলাতে চান সেটায় চাপ দিন।', reply_markup=markup)

def _mb_name_taken(cfg, name):
    used = list(BUTTON_TEXT_TO_LOGIC) + list(cfg['rename'].values()) + [c['name'] for c in cfg['custom']]
    return _mb_plain(name) in {_mb_plain(u) for u in used}

def _mb_valid_name(message, cfg):
    name = (message.text or '').strip()
    if not name or name.startswith('/') or len(name) > 40 or _mb_name_taken(cfg, name):
        bot.send_message(message.chat.id, '❌ বাতিল। নামটা খালি, অনেক বড়, অথবা আগে থেকেই আছে।')
        return None
    return name

def _mb_rename(message, original):
    cfg = _mb_load()
    name = _mb_valid_name(message, cfg)
    if name:
        cfg['rename'][original] = name
        _mb_save(cfg)
        _mb_show(message.chat.id)

def _mb_add_name(message):
    name = _mb_valid_name(message, _mb_load())
    if name:
        msg = bot.send_message(message.chat.id, 'এই বাটনে চাপ দিলে কী লেখা বা লিংক যাবে, সেটা পাঠান। (/cancel)')
        bot.register_next_step_handler(msg, _mb_add_reply, name)

def _mb_add_reply(message, name):
    if not message.text or message.text.startswith('/'):
        bot.send_message(message.chat.id, '❌ বাতিল।')
        return
    cfg = _mb_load()
    cfg['custom'].append({'name': name, 'reply': message.text})
    _mb_save(cfg)
    _mb_show(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith(('mb_', 'mbc_')))
def _mb_callback(call):
    data, chat_id = call.data, call.message.chat.id
    bot.answer_callback_query(call.id)
    cfg = _mb_load()
    if data.startswith('mbc_'):
        i = int(data[4:])
        if i < len(cfg['custom']) and not is_user_banned(call.from_user.id):
            bot.send_message(chat_id, cfg['custom'][i]['reply'])
        return
    if call.from_user.id not in admin_ids:
        return
    if data == 'mb_list':
        _mb_show(chat_id)
    elif data == 'mb_add':
        msg = bot.send_message(chat_id, 'নতুন বাটনের নাম পাঠান। (/cancel)')
        bot.register_next_step_handler(msg, _mb_add_name)
    elif data.startswith('mb_x_'):
        i = int(data[5:])
        if i < len(cfg['custom']):
            cfg['custom'].pop(i)
            _mb_save(cfg)
        _mb_show(chat_id)
    else:
        _, action, number = data.split('_')
        original = _mb_defaults()[int(number)]
        if action == 'e':
            markup = types.InlineKeyboardMarkup(row_width=1)
            for label, a in (('✏️ Rename', 'n'), ('👁️ Hide / Show', 'h'), ('🔄 Reset', 'r')):
                markup.add(types.InlineKeyboardButton(label, callback_data=f'mb_{a}_{number}'))
            bot.send_message(chat_id, f'বাটন: {cfg["rename"].get(original, original)}', reply_markup=markup)
        elif action == 'n':
            msg = bot.send_message(chat_id, 'নতুন নাম পাঠান। (/cancel)')
            bot.register_next_step_handler(msg, _mb_rename, original)
        else:
            if action == 'h':
                if original in cfg['hidden']:
                    cfg['hidden'].remove(original)
                else:
                    cfg['hidden'].append(original)
            else:
                cfg['rename'].pop(original, None)
                if original in cfg['hidden']:
                    cfg['hidden'].remove(original)
            _mb_save(cfg)
            _mb_show(chat_id)
# make sure this handler is checked before any catch-all handler
bot.callback_query_handlers.insert(0, bot.callback_query_handlers.pop())

# ============================================================
# --- Firebase (Firestore) Database Sync ---
# Firestore holds the permanent data; local SQLite is a working copy.
# ============================================================
FIREBASE_KEY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'firebase_key.json')
FIREBASE_PREFIX = 'bot_'

# 👇👇 নতুন Firebase key-এর পুরো লেখা ( { থেকে } পর্যন্ত ) নিচের দুই লাইনের মাঝে পেস্ট করুন 👇👇
_FB_KEY_FROM_FILE = ''  # Set FIREBASE_KEY_JSON in environment instead
# 👆👆 এই পর্যন্ত 👆👆
FIREBASE_KEY_JSON = os.environ.get('FIREBASE_KEY_JSON', '') or _FB_KEY_FROM_FILE
_fb_client = None
_fb_lock = threading.Lock()

def _fb_conn():
    return sqlite3.connect(DATABASE_PATH, timeout=30)

def _fb_tables(c):
    """Return {table: (columns, primary_key_columns)} for every bot table."""
    out = {}
    names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for t in names:
        if t.startswith('sqlite_') or t.startswith('_fb_'):
            continue
        info = c.execute(f'PRAGMA table_info("{t}")').fetchall()
        pk = [r[1] for r in sorted(info, key=lambda r: r[5]) if r[5]]
        if pk:
            out[t] = ([r[1] for r in info], pk)
    return out

def _fb_doc_id(values):
    raw = json.dumps(list(values), ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()

def _fb_clean(row):
    # Firestore allows about 1 MB per document, so very long logs are trimmed
    return {k: (v[-200000:] if isinstance(v, str) else v) for k, v in row.items()}

def _fb_install_triggers(c):
    """Record every changed row, so no existing query has to be modified."""
    c.execute('CREATE TABLE IF NOT EXISTS _fb_changes (id INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT, pk TEXT)')
    for t, (_, pk) in _fb_tables(c).items():
        for op, refs in (('INSERT', ['NEW']), ('UPDATE', ['OLD', 'NEW']), ('DELETE', ['OLD'])):
            body = ''.join(
                f"INSERT INTO _fb_changes (tbl, pk) VALUES ('{t}', json_array("
                + ','.join(f'{ref}."{k}"' for k in pk) + ')); ' for ref in refs)
            c.execute(f'CREATE TRIGGER IF NOT EXISTS "_fb_{t}_{op}" AFTER {op} ON "{t}" BEGIN {body}END')

def _fb_flush():
    """Send recorded changes to Firestore. A change is removed only after it is saved."""
    with _fb_lock:
        conn = _fb_conn()
        try:
            tables = _fb_tables(conn)
            while True:
                changes = conn.execute('SELECT id, tbl, pk FROM _fb_changes ORDER BY id LIMIT 200').fetchall()
                if not changes:
                    return
                batch = _fb_client.batch()
                for tbl, pk_json in dict.fromkeys((c[1], c[2]) for c in changes):
                    if tbl not in tables:
                        continue
                    cols, pk = tables[tbl]
                    values = json.loads(pk_json)
                    where = ' AND '.join(f'"{k}" IS ?' for k in pk)
                    row = conn.execute(f'SELECT * FROM "{tbl}" WHERE {where}', values).fetchone()
                    ref = _fb_client.collection(FIREBASE_PREFIX + tbl).document(_fb_doc_id(values))
                    if row is None:
                        batch.delete(ref)
                    else:
                        batch.set(ref, _fb_clean(dict(zip(cols, row))))
                batch.commit()
                conn.execute('DELETE FROM _fb_changes WHERE id <= ?', (changes[-1][0],))
                conn.commit()
        finally:
            conn.close()

def _fb_restore():
    """Replace the local copy with the data stored in Firestore (all or nothing)."""
    conn = _fb_conn()
    try:
        tables = _fb_tables(conn)
        data = {t: [d.to_dict() for d in _fb_client.collection(FIREBASE_PREFIX + t).stream()] for t in tables}
        for t in tables:
            for op in ('INSERT', 'UPDATE', 'DELETE'):
                conn.execute(f'DROP TRIGGER IF EXISTS "_fb_{t}_{op}"')
        for t, (cols, _) in tables.items():
            conn.execute(f'DELETE FROM "{t}"')
            for doc in data[t]:
                keys = [k for k in cols if k in doc]
                names = ','.join(f'"{k}"' for k in keys)
                marks = ','.join('?' * len(keys))
                conn.execute(f'INSERT OR REPLACE INTO "{t}" ({names}) VALUES ({marks})', [doc[k] for k in keys])
        _fb_install_triggers(conn)
        conn.commit()
    finally:
        conn.close()

def _fb_worker():
    while True:
        time.sleep(2)
        try:
            _fb_flush()
        except Exception as e:
            logger.error(f"Firebase sync failed, will retry: {e}")
            time.sleep(30)

def firebase_start():
    """Call after init_db() and before load_data(). Stops the bot if Firebase is unreachable."""
    global _fb_client
    key = FIREBASE_KEY_JSON.strip()
    if not key and not os.path.exists(FIREBASE_KEY_PATH):
        logger.warning("⚠️ Firebase key not found - running with LOCAL database only.")
        return
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
        firebase_admin.initialize_app(credentials.Certificate(json.loads(key) if key else FIREBASE_KEY_PATH))
    except Exception as e:
        logger.error(f"⚠️ Firebase init failed ({e}) - running with LOCAL database only.")
        return
    _fb_client = firestore.client()
    marker = _fb_client.collection(FIREBASE_PREFIX + 'meta').document('state')
    conn = _fb_conn()
    _fb_install_triggers(conn)
    conn.commit()
    first_run = not marker.get().exists
    if first_run:
        # First start: upload everything already in the old SQLite database
        for t, (_, pk) in _fb_tables(conn).items():
            cols = ','.join(f'"{k}"' for k in pk)
            conn.execute(f"INSERT INTO _fb_changes (tbl, pk) SELECT '{t}', json_array({cols}) FROM \"{t}\"")
        conn.commit()
    conn.close()
    _fb_flush()
    if first_run:
        marker.set({'initialized': True})
    else:
        _fb_restore()
    threading.Thread(target=_fb_worker, daemon=True).start()
    atexit.register(_fb_flush)
    logger.info("✅ Firebase database connected.")

# ============================================================
# --- Auto-resume hosted bots after a server restart ---
# Before: every restart of the host panel killed all members' bots and nothing
# started them again, so hosting looked "broken". Now the list of running bots
# is saved every 20s and those bots are started again on boot.
# ============================================================
RUNNING_STATE_FILE = os.path.join(IROTECH_DIR, 'running_bots.json')

def _load_running_state():
    try:
        with open(RUNNING_STATE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []

def _snapshot_running_loop():
    while True:
        time.sleep(20)
        try:
            items = []
            for key, info in list(bot_scripts.items()):
                if is_bot_running(info['script_owner_id'], info['project_name']):
                    items.append([info['script_owner_id'], info['project_name']])
            tmp = RUNNING_STATE_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(items, f)
            os.replace(tmp, RUNNING_STATE_FILE)
        except Exception as e:
            logger.warning(f"running-state snapshot failed: {e}")

def _resume_then_snapshot():
    items = _load_running_state()
    logger.info(f"♻️ Resuming {len(items)} hosted bot(s) after restart...")
    for uid, pname in items:
        try:
            if is_user_banned(uid) or not has_active_plan(uid):
                continue
            entry = next((f for f in user_files.get(uid, []) if f[0] == pname), None)
            if not entry:
                continue
            _, main_file, ftype = entry
            folder = get_user_folder(uid, pname)
            path = os.path.join(folder, main_file)
            if not os.path.exists(path):
                continue
            target = run_script if ftype == 'py' else run_js_script
            threading.Thread(target=target, args=(path, uid, folder, pname, UserCtx(uid)), daemon=True).start()
            time.sleep(3)
        except Exception as e:
            logger.error(f"Resume failed for {uid}/{pname}: {e}")
    _snapshot_running_loop()

# ============================================================
# --- Main Execution ---
# ============================================================
if __name__ == '__main__':
    def startup():
        """Initialize DB and load persisted data. Called once at startup."""
        init_db()
        firebase_start()
        load_data()
        _pe_load_overrides()
        _btn_load()

    logger.info("="*50 + "\n🤖 Astroneth Hosting Starting...\n" +
                f"🐍 Python: {sys.version.split()[0]}\n"
                f"🔧 Base Dir: {BASE_DIR}\n📁 Upload Dir: {UPLOAD_BOTS_DIR}\n"
                f"📊 Data Dir: {IROTECH_DIR}\n🔑 Owner ID: {OWNER_ID}\n"
                f"🛡️ Admins: {len(admin_ids)} | 🚫 Banned: {len(banned_users)}\n" + "="*50)
    startup()
    threading.Thread(target=_resume_then_snapshot, daemon=True).start()
    keep_alive()
    setup_command_menu()
    threading.Thread(target=plan_expiry_watcher, daemon=True).start()
    try:
        bot.set_update_listener(lambda msgs: [logger.info(f"📩 message from {getattr(m.from_user,'id','?')}: {str(getattr(m,'text',''))[:40]!r}") for m in msgs])
    except Exception: pass
    if hasattr(telebot, 'ExceptionHandler'):
        class _LogExc(telebot.ExceptionHandler):
            def handle(self, exception):
                logger.error(f"⚠️ Bot error: {exception!r}")
                return False
        bot.exception_handler = _LogExc()
    # Make sure no webhook blocks polling, and show WHICH bot this token belongs to
    try:
        bot.remove_webhook()
    except Exception as _e:
        logger.warning(f"remove_webhook failed: {_e}")
    try:
        _me = bot.get_me()
        logger.info(f"🤖 Logged in as @{_me.username} (id {_me.id}) - open THIS bot in Telegram and send /start")
    except Exception as _e:
        logger.critical(f"❌ get_me failed - BOT_TOKEN is wrong or Telegram is unreachable: {_e}")
    logger.info("🚀 Starting polling...")
    while True:
        try:
            bot.infinity_polling(logger_level=logging.INFO, timeout=60, long_polling_timeout=30)
        except requests.exceptions.ReadTimeout:
            logger.warning("Polling ReadTimeout. Restarting in 5s...")
            time.sleep(5)
        except requests.exceptions.ConnectionError as ce:
            logger.error(f"Polling ConnectionError: {ce}. Retrying in 15s...")
            time.sleep(15)
        except Exception as e:
            logger.critical(f"💥 Unrecoverable polling error: {e}", exc_info=True)
            logger.info("Restarting polling in 30s...")
            time.sleep(30)
        finally:
            logger.warning("Polling attempt finished. Will restart if in loop.")
            time.sleep(1)