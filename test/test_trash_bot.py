"""Test del bot Rifiuti Taino.

Esecuzione dalla cartella del progetto:
    python -m unittest discover test -v

I test non usano la rete né Telegram: le chiamate al bot e la pagina del Comune sono simulate.
Per provare anche il parsing sulla pagina reale del Comune:
    RUN_LIVE_TESTS=1 python -m unittest discover test -v
"""
import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from telegram import Chat, Message, MessageEntity, Update, User
from telegram.ext import Application, ExtBot

# Il bot legge config.json e scrive log e file JSON nella cartella corrente:
# lavoriamo in una cartella temporanea per non toccare i file veri.
URLOPEN_VERO = urllib.request.urlopen  # solo per i test live: negli altri la rete è disattivata (vedi setUp)
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DIR = tempfile.mkdtemp(prefix="trash_bot_test_")
CALENDARIO = {
    "06-01-26": ["UMIDO", "CARTA", "PLASTICA"],
    "07-01-26": ["umido ", "VETRO E LATTINE"],
    "08-01-26": ["INGOMBRANTI"]
}
with open(os.path.join(TEST_DIR, "config.json"), "w") as f:
    json.dump({"token": "123:TEST", "calendar_file": "calendario.json",
               "notifications": {"enabled": True, "time": "20:00"}}, f)
os.makedirs(os.path.join(TEST_DIR, "data", "trash"))
with open(os.path.join(TEST_DIR, "data", "trash", "calendario.json"), "w") as f:
    json.dump(CALENDARIO, f)
os.chdir(TEST_DIR)
sys.path.insert(0, PROJECT_DIR)

from taino_bot import app, config, data, handlers, logs, messages, sources, storage, utils, web  # noqa: E402

logs.setup_logging(config.data_path("logs"))

# Estratto della news del Comune con la stessa struttura HTML della pagina reale
HTET_HTML = """
<html><body>
<a id="descrizione" class="anchor-content" href="#">Municipium</a>
<h2>Descrizione </h2>
<div class="row"><div class="offset-md-1 col-md-11">
<div ><p>Siamo lieti di informare che a partire da luned&igrave; 10 febbraio 2025 la Dottoressa Htet Htet Ne Win assumer&agrave; il ruolo di MMG.</p>
<p>Orari Ambulatori e Ritiro Ricette:</p>
<p><strong>TAINO c/o Centro Bielli - Via Europa, 15</strong></p>
<p><strong>Marted&igrave; -&nbsp; &nbsp; &nbsp;9.00/11.00&nbsp; Ambulatorio&nbsp; &nbsp; &nbsp; 11.30/12.00 Ritiro Ricette</strong><br /><strong>Gioved&igrave; -&nbsp; &nbsp; &nbsp;9.00/11.00&nbsp; Ambulatorio&nbsp; &nbsp; &nbsp; 11.30/12.00 Ritiro Ricette</strong></p>
<p>ANGERA Piazza Parrocchiale, 8</p>
<p>Luned&igrave; -&nbsp; &nbsp; &nbsp; &nbsp; 13.00/16.00 Ambulatorio<br />Mercoled&igrave; -&nbsp; &nbsp;15.00/18.00&nbsp; &nbsp; &nbsp; 18.30/19.00 Ritiro Ricette<br />Venerd&igrave; -&nbsp; &nbsp; &nbsp; 15.00/18.00&nbsp; &nbsp; &nbsp; 18.30/19.00 Ritiro Ricette</p>
<p>Contatti:<br /><strong>Richiesta ricette farmaci ripetivi</strong>: e-mail: dott.newin@gmail.com o Chiamate o Whatsapp: 327 2704456</p>
<p>Le ricette vengono inviate dematerializzate (tel) oppure via mail.</p>
<p><strong>Richiesta appuntamenti:</strong> Chiamate o Whatsapp: 327 2704456 dal luned&igrave; al venerd&igrave; dalle 8.00 alle 9.00</p>
<p>&nbsp;</p></div>
</div></div>
</body></html>
"""


# Estratto della pagina della biblioteca (con il refuso "Lunerdì" presente sulla pagina reale)
BIBLIOTECA_HTML = """
<html><body>
<a id="sede-principale" class="anchor-content" href="#">Municipium</a>
<h2>Sede principale </h2>
<div class="card-body">
    <h1 class="card-title h5">
        <a class="text-decoration-none" href="https://www.comune.taino.va.it/it/point-of-interest/735368">
            Municipio
        </a>
    </h1>
    <div class="card-text">
        <p>Piazza Pajetta, 21020 Taino VA, Italia</p>
    </div>
</div>
<a id="contatti" class="anchor-content" href="#">Municipium</a>
<h2>Contatti  <span class="sr-only">Utili</span> </h2>
<div class="offset-md-1 col-md-11 page-pnrr-content" data-element="organizationalunit">
    <strong>Email</strong> : <a href="mailto:biblioteca@comune.taino.va.it">biblioteca@comune.taino.va.it</a>
</div>
<div class="offset-md-1 col-md-11 page-pnrr-content" data-element="organizationalunit">
    <strong>Telefono</strong> : <a href="tel:0331.956405 (int. 8)">0331.956405 (int. 8)</a>
</div>
<a id="ulteriori-informazioni" class="anchor-content" href="#">Municipium</a>
<h2>Ulteriori Informazioni </h2>
<div class="row"><div class="offset-md-1 col-md-11">
<div ><p>Orario ufficio:</p>
<ul>
<li>Lunerd&igrave; dalle 10:00 alle 12:00</li>
<li>Mercoled&igrave; dalle 15:00 alle 18:00</li>
<li>Gioved&igrave; dalle 15:00 alle 18:00</li>
<li>Venerd&igrave; dalle 10:00 alle 12:00</li>
<li>Sabato dalle 10:00 alle 12:00</li>
</ul></div>
</div></div>
<p><b>Ultimo aggiornamento</b>: 18 febbraio 2026, 17:58</p>
</body></html>
"""


# Testi esatti dei messaggi, generati dal codice e confrontati carattere per carattere.
# Per rigenerarli dopo una modifica voluta dei testi: UPDATE_SNAPSHOTS=1 python -m unittest discover test
SNAPSHOT_FILE = os.path.join(PROJECT_DIR, "test", "snapshots", "messaggi.json")


def describe_markup(markup):
    """Rappresentazione confrontabile di una tastiera Telegram."""
    if markup is None:
        return None
    if markup is messages.COMMANDS_KEYBOARD:
        return "COMMANDS_KEYBOARD"
    if hasattr(markup, "inline_keyboard"):
        return [[[b.text, b.callback_data] for b in riga] for riga in markup.inline_keyboard]
    return [[b.text for b in riga] for riga in markup.keyboard]


def testo_visibile_markdown(testo):
    """Testo che Telegram mostra per un messaggio con parse_mode="Markdown" (versione 1).

    Regole della documentazione della Bot API (https://core.telegram.org/bots/api#markdown-style):
    fuori dalle entità "\\" fa l'escape di _ * ` [; dentro un'entità l'escape non vale e l'entità
    finisce al primo delimitatore uguale ("use _snake_\\__case_ for italic snake_case").
    Solleva ValueError dove Telegram rifiuterebbe il messaggio ("Can't parse entities").
    I link [testo](url) non sono usati dal bot: qui una "[" senza escape è un errore.
    """
    visibile, i = [], 0
    while i < len(testo):
        c = testo[i]
        if c == "\\" and testo[i + 1:i + 2] in ("_", "*", "`", "["):
            visibile.append(testo[i + 1])
            i += 2
        elif c in "_*`":
            fine = testo.find(c, i + 1)
            if fine == -1:
                raise ValueError(f"Can't find end of the entity starting at offset {i}: {testo!r}")
            visibile.append(testo[i + 1:fine])
            i = fine + 1
        elif c == "[":
            raise ValueError(f"'[' senza escape alla posizione {i}: {testo!r}")
        else:
            visibile.append(c)
            i += 1
    return "".join(visibile)


def fake_datetime(fixed):
    """Sostituto di datetime con now() fisso (ma con lo stesso comportamento per il resto)."""
    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.replace(tzinfo=tz) if tz else fixed
    return FakeDatetime


def fake_urlopen(page):
    """Sostituto di urllib.request.urlopen che restituisce la pagina indicata."""
    response = MagicMock()
    response.read.return_value = page.encode("utf-8")
    response.__enter__.return_value = response
    return MagicMock(return_value=response)


class TestTrashBot(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        storage.subscribers = []
        storage.medici_utenti = {}
        sources.calendar_data = dict(CALENDARIO)
        web._page_cache.clear()
        web._page_cache_locks.clear()
        web._aggiornamenti.clear()
        handlers._hint_locks.clear()
        web.RETRY_DELAY = 0
        # Nessun test usa la rete per sbaglio (per esempio un aggiornamento in background che
        # parte dopo la fine di un patch): senza un patch esplicito il download fallisce
        rete_disattivata = patch("urllib.request.urlopen", side_effect=OSError("rete disattivata nei test"))
        rete_disattivata.start()
        self.addCleanup(rete_disattivata.stop)
        for nome in (web.PAGE_CACHE_FILE,):
            if os.path.exists(nome):
                os.remove(nome)
        for nome in ("subscribers.json", storage.MEDICI_UTENTI_FILE):
            if os.path.exists(nome):
                os.remove(nome)

        self.context = SimpleNamespace(
            bot=SimpleNamespace(
                send_message=AsyncMock(return_value=SimpleNamespace(message_id=100)),
                delete_message=AsyncMock()
            ),
            chat_data={}
        )

    def make_update(self, chat_id=42):
        message = SimpleNamespace(reply_text=AsyncMock(), delete=AsyncMock())
        return SimpleNamespace(effective_chat=SimpleNamespace(id=chat_id), message=message, effective_message=message)

    def make_callback_update(self, callback_data, chat_id=42):
        query = SimpleNamespace(
            data=callback_data,
            answer=AsyncMock(),
            edit_message_text=AsyncMock(),
            message=SimpleNamespace(chat=SimpleNamespace(id=chat_id), reply_text=AsyncMock())
        )
        return SimpleNamespace(callback_query=query)

    def sent_texts(self):
        return [c.kwargs["text"] for c in self.context.bot.send_message.call_args_list]

    # --- Tastiera dei comandi ---

    def test_commands_keyboard_has_all_commands(self):
        testi = [b.text for riga in messages.COMMANDS_KEYBOARD.keyboard for b in riga]
        self.assertEqual(testi, ["/trash", "/ecocentro", "/medico", "/biblioteca"])
        self.assertTrue(messages.COMMANDS_KEYBOARD.is_persistent)
        self.assertTrue(messages.COMMANDS_KEYBOARD.resize_keyboard)

    # --- Messaggio dei rifiuti ---

    def test_format_trash_message_empty(self):
        self.assertIn("non c'è niente da esporre", messages.format_trash_message([]))

    def test_format_trash_message_known_items(self):
        messaggio = messages.format_trash_message(["UMIDO", "CARTA", "PLASTICA", "VETRO E LATTINE", "SECCO"])
        for voce in messages.TRASH_ICONS.values():
            self.assertIn(voce, messaggio)

    def test_format_trash_message_normalizes_case_and_spaces(self):
        self.assertIn(messages.TRASH_ICONS["UMIDO"], messages.format_trash_message([" umido "]))

    def test_format_trash_message_unknown_item(self):
        self.assertIn("🔹 *INGOMBRANTI*", messages.format_trash_message(["INGOMBRANTI"]))

    def test_get_trash_exposure_date_returns_tomorrow(self):
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 18, 0))):
            self.assertEqual(sources.get_trash_exposure_date(), ["UMIDO", "CARTA", "PLASTICA"])

    def test_tomorrow_uses_rome_time_even_if_system_clock_is_utc(self):
        from datetime import timezone
        utc_now = datetime(2026, 1, 5, 23, 30, tzinfo=timezone.utc)  # a Roma è già il 6 gennaio, 00:30

        class UtcSystemDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return utc_now.astimezone(tz) if tz else utc_now.replace(tzinfo=None)

        with patch.object(utils, "datetime", UtcSystemDatetime):
            self.assertEqual(utils.chiave_domani(), "07-01-26")

    def test_warns_when_calendar_has_no_dates_for_next_year(self):
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 12, 31, 18, 0))), \
             self.assertLogs("trash_bot", level="WARNING") as log:
            self.assertEqual(sources.get_trash_exposure_date(), [])

        self.assertTrue(any("non contiene date del 2027" in riga for riga in log.output))

    async def test_daily_notification_warns_when_calendar_expired(self):
        storage.subscribers = [1]
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 12, 31, 20, 0))), \
             self.assertLogs("trash_bot", level="WARNING") as log:
            await handlers.send_daily_notification(self.context)

        self.assertTrue(any("non contiene date del 2027" in riga for riga in log.output))
        self.context.bot.send_message.assert_not_called()

    def test_no_calendar_warning_on_normal_day_without_collection(self):
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 10, 18, 0))), \
             self.assertLogs("trash_bot", level="WARNING") as log:
            sources.get_trash_exposure_date()

        self.assertFalse(any("non contiene date" in riga for riga in log.output))

    def test_get_trash_exposure_date_no_collection(self):
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 10, 18, 0))):
            self.assertEqual(sources.get_trash_exposure_date(), [])

    # --- Iscritti alle notifiche ---

    def test_add_chat_id_saves_new_subscriber(self):
        self.assertTrue(storage.add_chat_id(42))
        with open("subscribers.json") as f:
            self.assertEqual(json.load(f), [42])
        self.assertEqual(storage.load_subscribers(), [42])

    def test_add_chat_id_ignores_duplicates(self):
        storage.add_chat_id(42)
        self.assertFalse(storage.add_chat_id(42))
        self.assertEqual(storage.subscribers, [42])

    def test_save_json_keeps_old_file_if_write_fails(self):
        storage.save_json("subscribers.json", [1, 2])
        with patch("json.dump", side_effect=OSError("spegnimento improvviso")):
            with self.assertRaises(OSError):
                storage.save_json("subscribers.json", [1, 2, 3])

        with open("subscribers.json") as f:
            self.assertEqual(json.load(f), [1, 2])

    def test_save_json_same_format_as_before(self):
        storage.save_json("subscribers.json", [42])
        with open("subscribers.json") as f:
            self.assertEqual(f.read(), json.dumps([42], indent=2))
        self.assertFalse(os.path.exists("subscribers.json.tmp"))

    def test_load_subscribers_without_file(self):
        self.assertEqual(storage.load_subscribers(), [])

    # --- Comandi /start, /trash e messaggi liberi ---

    async def test_start_subscribes_and_shows_keyboard(self):
        update = self.make_update()
        await handlers.start(update, self.context)

        self.assertEqual(storage.subscribers, [42])
        kwargs = update.message.reply_text.call_args.kwargs
        self.assertIs(kwargs["reply_markup"], messages.COMMANDS_KEYBOARD)
        self.assertIn("/medico", update.message.reply_text.call_args.args[0])
        self.assertIn("/biblioteca", update.message.reply_text.call_args.args[0])

    async def test_stop_unsubscribes_and_keeps_doctor(self):
        # UX-05: /stop toglie la chat dalla notifica (anche dal file), il medico scelto resta
        storage.subscribers = [7, 42]
        storage.save_medico_utente(42, "marzo")
        update = self.make_update()
        await handlers.stop(update, self.context)

        self.assertEqual(storage.subscribers, [7])
        self.assertEqual(storage.load_subscribers(), [7])
        self.assertEqual(storage.load_medici_utenti(), {"42": "marzo"})
        self.assertIn("Non riceverai più", update.message.reply_text.call_args.args[0])
        self.assertIs(update.message.reply_text.call_args.kwargs["reply_markup"], messages.COMMANDS_KEYBOARD)

    async def test_stop_when_not_subscribed(self):
        update = self.make_update()
        await handlers.stop(update, self.context)

        self.assertEqual(storage.subscribers, [])
        self.assertFalse(os.path.exists("subscribers.json"))
        self.assertIn("Non sei iscritto", update.message.reply_text.call_args.args[0])

    async def test_no_notification_after_stop(self):
        storage.subscribers = [7, 42]
        await handlers.stop(self.make_update(), self.context)
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 20, 0))):  # domani c'è raccolta
            await handlers.send_daily_notification(self.context)
        destinatari = [c.kwargs["chat_id"] for c in self.context.bot.send_message.call_args_list]
        self.assertEqual(destinatari, [7])

    async def test_start_mentions_stop_and_privacy(self):
        update = self.make_update()
        await handlers.start(update, self.context)
        testo = testo_visibile_markdown(update.message.reply_text.call_args.args[0])
        self.assertIn("/stop", testo)
        self.assertIn("salva solo l'ID di questa chat", testo)

    async def test_trash_command_new_subscriber(self):
        update = self.make_update()
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 18, 0))):
            await handlers.send_trash_exposure(update, self.context)

        self.assertEqual(storage.subscribers, [42])
        self.assertIn("aggiunto", update.message.reply_text.call_args.args[0])
        self.assertIn(messages.TRASH_ICONS["CARTA"], self.sent_texts()[0])
        self.assertIs(self.context.bot.send_message.call_args.kwargs["reply_markup"], messages.COMMANDS_KEYBOARD)

    async def test_commands_work_on_edited_messages(self):
        # Per un messaggio modificato Telegram manda edited_message: update.message è None
        storage.medici_utenti = {"42": "marzo"}
        comandi = (handlers.start, handlers.send_trash_exposure, handlers.send_ecocentro_openings,
                   handlers.send_medico_hours)
        for comando in comandi:
            with self.subTest(comando=comando.__name__):
                update = self.make_update()
                update.message = None
                with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 10, 0))):
                    await comando(update, self.context)
                risposte = update.effective_message.reply_text.call_count + self.context.bot.send_message.call_count
                self.assertGreater(risposte, 0)

        update = self.make_update()
        update.message = None
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            await handlers.send_biblioteca_hours(update, self.context)
        update.effective_message.reply_text.assert_awaited_once()

    async def test_trash_command_existing_subscriber(self):
        storage.subscribers = [42]
        update = self.make_update()
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 18, 0))):
            await handlers.send_trash_exposure(update, self.context)

        update.message.reply_text.assert_not_called()
        self.context.bot.send_message.assert_called_once()

    def test_commands_keyboard_has_placeholder(self):
        self.assertIn("bottoni", messages.COMMANDS_KEYBOARD.input_field_placeholder)

    async def test_handle_message_new_user_is_subscribed(self):
        update = self.make_update()
        await handlers.handle_message(update, self.context)

        self.assertEqual(storage.subscribers, [42])
        update.message.delete.assert_awaited_once()
        self.assertIn("aggiunto", self.sent_texts()[0])

    async def test_handle_message_deletes_text_and_shows_keyboard(self):
        storage.subscribers = [42]
        update = self.make_update()
        await handlers.handle_message(update, self.context)

        update.message.delete.assert_awaited_once()
        self.assertIn("solo con i bottoni", self.sent_texts()[0])
        self.assertIs(self.context.bot.send_message.call_args.kwargs["reply_markup"], messages.COMMANDS_KEYBOARD)
        self.assertEqual(self.context.chat_data["hint_message_id"], 100)

    async def test_handle_message_replaces_previous_hint(self):
        storage.subscribers = [42]
        self.context.chat_data["hint_message_id"] = 99
        await handlers.handle_message(self.make_update(), self.context)

        self.context.bot.delete_message.assert_awaited_once_with(chat_id=42, message_id=99)
        self.assertEqual(self.context.chat_data["hint_message_id"], 100)

    async def test_handle_message_calls_telegram_in_parallel(self):
        storage.subscribers = [42]
        self.context.chat_data["hint_message_id"] = 99
        latenza = 0.2

        async def lenta(*args, **kwargs):
            await asyncio.sleep(latenza)
            return SimpleNamespace(message_id=100)

        update = self.make_update()
        update.message.delete = AsyncMock(side_effect=lenta)
        self.context.bot.delete_message = AsyncMock(side_effect=lenta)
        self.context.bot.send_message = AsyncMock(side_effect=lenta)

        inizio = asyncio.get_running_loop().time()
        await handlers.handle_message(update, self.context)
        durata = asyncio.get_running_loop().time() - inizio

        # In sequenza servirebbero 3 × 0,2 s; in parallelo circa 0,2 s
        self.assertLess(durata, 2 * latenza)
        self.assertEqual(self.context.chat_data["hint_message_id"], 100)

    async def test_handle_message_keeps_one_hint_with_concurrent_messages(self):
        # Un album di foto (o più messaggi ravvicinati) arriva come più update elaborati in
        # parallelo (concurrent_updates): in chat deve comunque restare un solo promemoria (ASY-02)
        storage.subscribers = [42]
        id_messaggi = iter(range(100, 200))

        async def invio_lento(*args, **kwargs):
            await asyncio.sleep(0.05)
            return SimpleNamespace(message_id=next(id_messaggi))

        self.context.bot.send_message = AsyncMock(side_effect=invio_lento)
        await asyncio.gather(*(handlers.handle_message(self.make_update(), self.context) for _ in range(3)))

        cancellati = {c.kwargs["message_id"] for c in self.context.bot.delete_message.call_args_list}
        self.assertEqual({100, 101, 102} - cancellati, {self.context.chat_data["hint_message_id"]})

    async def test_handle_message_works_if_delete_fails(self):
        storage.subscribers = [42]
        update = self.make_update()
        update.message.delete.side_effect = Exception("messaggio troppo vecchio")
        self.context.chat_data["hint_message_id"] = 99
        self.context.bot.delete_message.side_effect = Exception("promemoria già cancellato")
        await handlers.handle_message(update, self.context)

        self.context.bot.send_message.assert_awaited_once()
        self.assertEqual(self.context.chat_data["hint_message_id"], 100)

    # --- Notifica giornaliera ---

    async def test_daily_notification_sends_to_all_subscribers(self):
        storage.subscribers = [1, 2]
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 20, 0))):
            await handlers.send_daily_notification(self.context)

        chat_ids = [c.kwargs["chat_id"] for c in self.context.bot.send_message.call_args_list]
        self.assertEqual(chat_ids, [1, 2])

    async def test_daily_notification_skipped_without_collection(self):
        storage.subscribers = [1]
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 10, 20, 0))):
            await handlers.send_daily_notification(self.context)

        self.context.bot.send_message.assert_not_called()

    async def test_daily_notification_without_subscribers(self):
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 20, 0))):
            await handlers.send_daily_notification(self.context)

        self.context.bot.send_message.assert_not_called()

    async def test_daily_notification_continues_after_error(self):
        storage.subscribers = [1, 2]
        self.context.bot.send_message.side_effect = [Exception("bot bloccato"), None]
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 20, 0))):
            await handlers.send_daily_notification(self.context)

        self.assertEqual(self.context.bot.send_message.call_count, 2)

    async def test_daily_notification_removes_users_who_blocked_the_bot(self):
        from telegram.error import Forbidden
        storage.subscribers = [1, 2]
        self.context.bot.send_message.side_effect = [Forbidden("bot was blocked by the user"), None]
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 20, 0))):
            await handlers.send_daily_notification(self.context)

        self.assertEqual(storage.subscribers, [2])
        self.assertEqual(storage.load_subscribers(), [2])
        self.assertEqual(self.context.bot.send_message.call_count, 2)

    async def test_daily_notification_retries_after_flood_limit(self):
        from telegram.error import RetryAfter
        storage.subscribers = [1]
        self.context.bot.send_message.side_effect = [RetryAfter(3), None]
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 20, 0))), \
             patch("asyncio.sleep", AsyncMock()) as sleep:
            await handlers.send_daily_notification(self.context)

        sleep.assert_awaited_once_with(3)
        self.assertEqual(self.context.bot.send_message.call_count, 2)
        self.assertEqual(storage.subscribers, [1])

    # --- Ecocentro ---

    async def ecocentro_reply(self, giorno):
        update = self.make_update()
        with patch.object(utils, "datetime", fake_datetime(giorno)):
            await handlers.send_ecocentro_openings(update, self.context)
        return update.message.reply_text.call_args.args[0]

    async def test_ecocentro_summer_monday(self):
        messaggio = await self.ecocentro_reply(datetime(2026, 6, 1, 10, 0))
        self.assertIn("APERTO", messaggio)
        self.assertIn("ESTIVO", messaggio)
        self.assertIn("14:00 - 18:00", messaggio)

    async def test_ecocentro_winter_wednesday(self):
        messaggio = await self.ecocentro_reply(datetime(2026, 1, 7, 10, 0))
        self.assertIn("INVERNALE", messaggio)
        self.assertIn("15:00 - 17:00", messaggio)

    async def test_ecocentro_saturday(self):
        messaggio = await self.ecocentro_reply(datetime(2026, 1, 10, 10, 0))
        self.assertIn("9:00 - 12:00 e 14:00 - 17:00", messaggio)

    async def test_ecocentro_closed_tuesday(self):
        messaggio = await self.ecocentro_reply(datetime(2026, 1, 6, 10, 0))
        self.assertIn("CHIUSO", messaggio)

    # --- Parsing della pagina del Comune (dott.ssa Htet) ---

    def test_fetch_medico_info_parses_studios(self):
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)):
            studi, contatti = sources.fetch_medico_info()

        self.assertEqual([s["nome"] for s in studi], ["Taino", "Angera"])
        self.assertEqual(studi[0]["indirizzo"], "c/o Centro Bielli - Via Europa, 15")
        self.assertEqual(studi[1]["indirizzo"], "Piazza Parrocchiale, 8")
        self.assertEqual(studi[0]["orari"]["Martedì"], [("09:00 - 11:00", "Ambulatorio"), ("11:30 - 12:00", "Ritiro Ricette")])
        self.assertEqual(studi[1]["orari"]["Lunedì"], [("13:00 - 16:00", "Ambulatorio")])
        self.assertEqual(set(studi[0]["orari"]), {"Martedì", "Giovedì"})
        self.assertEqual(set(studi[1]["orari"]), {"Lunedì", "Mercoledì", "Venerdì"})

    def test_fetch_medico_info_unlabeled_slot_is_ambulatorio(self):
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)):
            studi, _ = sources.fetch_medico_info()

        self.assertEqual(studi[1]["orari"]["Mercoledì"], [("15:00 - 18:00", "Ambulatorio"), ("18:30 - 19:00", "Ritiro Ricette")])

    def test_fetch_medico_info_parses_contacts(self):
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)):
            _, contatti = sources.fetch_medico_info()

        self.assertEqual(len(contatti), 2)
        self.assertTrue(contatti[0].startswith("Richiesta ricette"))
        self.assertTrue(contatti[1].startswith("Richiesta appuntamenti"))
        self.assertIn("lunedì", contatti[1])

    def test_fetch_medico_info_page_without_description(self):
        with patch("urllib.request.urlopen", fake_urlopen("<html><body>Pagina cambiata</body></html>")):
            with self.assertRaises(ValueError):
                sources.fetch_medico_info()

    def test_fetch_medico_info_page_without_hours(self):
        # La sezione c'è, ma gli orari non sono più riconoscibili (DAT-02): come per la biblioteca
        # è un errore, non un medico che "non riceve"
        senza_orari = HTET_HTML.split("<p>Orari Ambulatori")[0] + "<p>Orari in aggiornamento.</p></div>\n</div></div>"
        formato_cambiato = HTET_HTML.replace("&igrave; -", "&igrave;:")  # "Martedì: 9.00/11.00 ..."
        for nome, pagina in (("senza orari", senza_orari), ("formato cambiato", formato_cambiato)):
            with self.subTest(pagina=nome), patch("urllib.request.urlopen", fake_urlopen(pagina)):
                with self.assertRaises(ValueError):
                    sources.fetch_medico_info()

    async def test_htet_page_without_hours_keeps_last_valid_copy(self):
        storage.medici_utenti = {"42": "htet"}
        martedi = fake_datetime(datetime(2026, 1, 6, 10, 0))
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)), patch.object(utils, "datetime", martedi):
            await handlers.send_medico_hours(self.make_update(), self.context)
        self.scadi_copia("medico_htet")

        # La pagina cambia formato: l'aggiornamento non deve sostituire la copia valida
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML.replace("&igrave; -", "&igrave;:"))):
            await web.get_cached("medico_htet", sources.fetch_medico_info)
            await self.attendi_aggiornamenti_in_background()

        self.context.bot.send_message.reset_mock()
        with patch.object(utils, "datetime", martedi):
            await handlers.send_medico_hours(self.make_update(), self.context)
        self.assertIn("🕒 09:00 - 11:00 Ambulatorio", self.sent_texts()[0])
        self.assertNotIn("non riceve", self.sent_texts()[0])
        with open(web.PAGE_CACHE_FILE, encoding="utf-8") as f:
            studi_su_disco, _ = json.load(f)["medico_htet"]
        self.assertTrue(any(studio["orari"] for studio in studi_su_disco))

    @unittest.skipUnless(os.environ.get("RUN_LIVE_TESTS"), "imposta RUN_LIVE_TESTS=1 per usare la pagina reale")
    def test_fetch_medico_info_live_page(self):
        with patch("urllib.request.urlopen", URLOPEN_VERO):
            studi, contatti = sources.fetch_medico_info()
        self.assertTrue(studi)
        self.assertTrue(all(s["orari"] for s in studi))
        self.assertTrue(contatti)

    # --- Orari della dr. Marzo ---

    def test_marzo_schedule_covers_weekdays(self):
        giorni = [g for s in data.MARZO_STUDI for g in s["orari"]]
        self.assertEqual(sorted(giorni, key=data.GIORNI_IT.index), data.GIORNI_IT[:5])

    # --- Scelta del medico ---

    def test_medico_choice_keyboard_lists_all_doctors(self):
        bottoni = [b for riga in messages.medico_choice_keyboard().inline_keyboard for b in riga]
        self.assertEqual([b.callback_data for b in bottoni], [f"medico:{m}" for m in data.MEDICI])
        self.assertEqual([b.text for b in bottoni], list(data.MEDICI.values()))

    def test_save_and_load_medico_utente(self):
        storage.save_medico_utente(42, "marzo")
        self.assertEqual(storage.load_medici_utenti(), {"42": "marzo"})

    def test_load_medici_utenti_without_file(self):
        self.assertEqual(storage.load_medici_utenti(), {})

    async def test_medico_without_choice_asks_doctor(self):
        update = self.make_update()
        await handlers.send_medico_hours(update, self.context)

        self.assertIn("Chi è il tuo medico", update.message.reply_text.call_args.args[0])
        markup = update.message.reply_text.call_args.kwargs["reply_markup"]
        self.assertEqual(len(markup.inline_keyboard), len(data.MEDICI))
        self.context.bot.send_message.assert_not_called()

    async def test_medico_with_unknown_saved_choice_asks_again(self):
        storage.medici_utenti = {"42": "medico_rimosso"}
        update = self.make_update()
        await handlers.send_medico_hours(update, self.context)

        self.assertIn("Chi è il tuo medico", update.message.reply_text.call_args.args[0])

    async def test_choose_marzo_saves_and_sends_hours(self):
        update = self.make_callback_update("medico:marzo")
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 5, 10, 0))):  # lunedì
            await handlers.handle_medico_choice(update, self.context)

        update.callback_query.answer.assert_awaited_once()
        self.assertEqual(storage.load_medici_utenti(), {"42": "marzo"})
        self.assertIn("Valentina Marzo", update.callback_query.edit_message_text.call_args.args[0])

        messaggio = self.sent_texts()[0]
        self.assertIn("Lunedì", messaggio)
        self.assertIn("Taino", messaggio)
        self.assertIn("Via Europa, 11", messaggio)
        self.assertIn("16:00 - 19:00", messaggio)
        self.assertNotIn("Angera", messaggio)

    async def test_doctor_choice_is_not_written_to_logs(self):
        # SEC-01: nei log resta il chat_id (serve per la diagnosi), non quale medico ha scelto la chat
        for medico_id in data.MEDICI:
            storage.medici_utenti = {}
            with self.subTest(medico=medico_id), \
                 patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)), \
                 patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 6, 10, 0))), \
                 self.assertLogs("trash_bot", level="DEBUG") as log:
                await handlers.handle_medico_choice(self.make_callback_update(f"medico:{medico_id}"), self.context)
                await handlers.send_medico_hours(self.make_update(), self.context)

            self.assertEqual(storage.medici_utenti, {"42": medico_id})
            righe = "\n".join(log.output)
            self.assertIn("42", righe)
            for parola in (medico_id, *(p for p in data.MEDICI[medico_id].split() if len(p) > 3)):
                self.assertNotIn(parola.lower(), righe.lower())

    async def test_saved_marzo_choice_is_used(self):
        storage.medici_utenti = {"42": "marzo"}
        update = self.make_update()
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 6, 10, 0))):  # martedì
            await handlers.send_medico_hours(update, self.context)

        update.message.reply_text.assert_not_called()
        messaggio = self.sent_texts()[0]
        self.assertIn("Angera", messaggio)
        self.assertIn("📞 09:00 - 11:00 Segreteria", messaggio)

        markup = self.context.bot.send_message.call_args.kwargs["reply_markup"]
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, "medico:cambia")

    async def test_saved_htet_choice_uses_comune_page(self):
        storage.medici_utenti = {"42": "htet"}
        update = self.make_update()
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)), \
             patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 6, 10, 0))):  # martedì
            await handlers.send_medico_hours(update, self.context)

        messaggio = self.sent_texts()[0]
        self.assertIn("Htet Htet Ne Win", messaggio)
        self.assertIn("Centro Bielli", messaggio)
        self.assertIn("💊 11:30 - 12:00 Ritiro Ricette", messaggio)
        self.assertIn("Richiesta appuntamenti", messaggio)

    async def test_medico_weekend_not_available(self):
        storage.medici_utenti = {"42": "marzo"}
        with patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 10, 10, 0))):  # sabato
            await handlers.send_medico_hours(self.make_update(), self.context)

        self.assertIn("non riceve", self.sent_texts()[0])

    async def test_htet_page_error_sends_error_message(self):
        storage.medici_utenti = {"42": "htet"}
        with patch("urllib.request.urlopen", side_effect=OSError("rete assente")):
            await handlers.send_medico_hours(self.make_update(), self.context)

        self.assertIn("Non sono riuscito", self.sent_texts()[0])
        # UX-02: dal messaggio di errore si può cambiare medico
        markup = self.context.bot.send_message.call_args.kwargs["reply_markup"]
        self.assertIs(markup, messages.CAMBIA_MEDICO_KEYBOARD)

    async def test_change_doctor_button_asks_again(self):
        storage.medici_utenti = {"42": "marzo"}
        update = self.make_callback_update("medico:cambia")
        await handlers.handle_medico_choice(update, self.context)

        self.assertIn("Chi è il tuo medico", update.callback_query.message.reply_text.call_args.args[0])
        self.assertEqual(storage.medici_utenti, {"42": "marzo"})
        self.context.bot.send_message.assert_not_called()

    async def test_unknown_doctor_choice_is_ignored(self):
        update = self.make_callback_update("medico:sconosciuto")
        await handlers.handle_medico_choice(update, self.context)

        self.assertEqual(storage.medici_utenti, {})
        update.callback_query.edit_message_text.assert_not_called()
        self.context.bot.send_message.assert_not_called()

    # --- Biblioteca ---

    def test_giorno_da_testo_handles_typos(self):
        self.assertEqual(utils.giorno_da_testo("Lunerdì"), "Lunedì")
        self.assertEqual(utils.giorno_da_testo("martedi"), "Martedì")
        self.assertEqual(utils.giorno_da_testo("Mercoledì"), "Mercoledì")
        self.assertIsNone(utils.giorno_da_testo("Orario"))

    def test_fetch_biblioteca_info_parses_page(self):
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            info = sources.fetch_biblioteca_info()

        self.assertEqual(info["orari"], {
            "Lunedì": ["10:00 - 12:00"],
            "Mercoledì": ["15:00 - 18:00"],
            "Giovedì": ["15:00 - 18:00"],
            "Venerdì": ["10:00 - 12:00"],
            "Sabato": ["10:00 - 12:00"]
        })
        self.assertEqual(info["sede"], "Municipio, Piazza Pajetta, 21020 Taino VA, Italia")
        self.assertEqual(info["email"], "biblioteca@comune.taino.va.it")
        self.assertEqual(info["telefono"], "0331.956405 (int. 8)")
        self.assertEqual(info["aggiornamento"], "18 febbraio 2026, 17:58")

    def test_fetch_biblioteca_info_multiple_slots_per_day(self):
        pagina = BIBLIOTECA_HTML.replace(
            "<li>Sabato dalle 10:00 alle 12:00</li>",
            "<li>Sabato dalle 9.00 alle 12.00 e dalle 14:00 alle 17:00</li>"
        )
        with patch("urllib.request.urlopen", fake_urlopen(pagina)):
            info = sources.fetch_biblioteca_info()

        self.assertEqual(info["orari"]["Sabato"], ["09:00 - 12:00", "14:00 - 17:00"])

    def test_fetch_biblioteca_info_page_without_hours(self):
        with patch("urllib.request.urlopen", fake_urlopen("<html><body>Pagina cambiata</body></html>")):
            with self.assertRaises(ValueError):
                sources.fetch_biblioteca_info()

    @unittest.skipUnless(os.environ.get("RUN_LIVE_TESTS"), "imposta RUN_LIVE_TESTS=1 per usare la pagina reale")
    def test_fetch_biblioteca_info_live_page(self):
        with patch("urllib.request.urlopen", URLOPEN_VERO):
            info = sources.fetch_biblioteca_info()
        self.assertTrue(info["orari"])
        self.assertIsNotNone(info["email"])

    async def biblioteca_reply(self, giorno, pagina=BIBLIOTECA_HTML):
        update = self.make_update()
        with patch("urllib.request.urlopen", fake_urlopen(pagina)), \
             patch.object(utils, "datetime", fake_datetime(giorno)):
            await handlers.send_biblioteca_hours(update, self.context)
        self.assertIs(update.message.reply_text.call_args.kwargs["reply_markup"], messages.COMMANDS_KEYBOARD)
        return update.message.reply_text.call_args.args[0]

    async def test_biblioteca_open_today(self):
        messaggio = await self.biblioteca_reply(datetime(2026, 1, 7, 10, 0))  # mercoledì
        self.assertIn("Oggi è *Mercoledì*", messaggio)
        self.assertIn("*APERTA*", messaggio)
        self.assertIn("🕒 15:00 - 18:00", messaggio)

    async def test_biblioteca_closed_today(self):
        messaggio = await self.biblioteca_reply(datetime(2026, 1, 6, 10, 0))  # martedì
        self.assertIn("*CHIUSA*", messaggio)

    async def test_biblioteca_shows_week_and_contacts(self):
        messaggio = await self.biblioteca_reply(datetime(2026, 1, 6, 10, 0))
        self.assertIn("• Lunedì: 10:00 - 12:00", messaggio)
        self.assertIn("• Martedì: chiuso", messaggio)
        self.assertIn("• Domenica: chiuso", messaggio)
        self.assertIn("Piazza Pajetta", messaggio)
        self.assertIn("0331.956405 (int. 8)", messaggio)
        self.assertIn("biblioteca@comune.taino.va.it", messaggio)
        self.assertIn("18 febbraio 2026", messaggio)

    async def test_biblioteca_page_error_sends_error_message(self):
        update = self.make_update()
        with patch("urllib.request.urlopen", side_effect=OSError("rete assente")):
            await handlers.send_biblioteca_hours(update, self.context)

        self.assertIn("Non sono riuscito", update.message.reply_text.call_args.args[0])

    # --- Cache delle pagine del Comune ---

    async def test_cache_avoids_second_download(self):
        urlopen = fake_urlopen(BIBLIOTECA_HTML)
        with patch("urllib.request.urlopen", urlopen):
            primo = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
            secondo = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)

        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(primo, secondo)

    async def test_cache_concurrent_requests_download_once(self):
        urlopen = fake_urlopen(BIBLIOTECA_HTML)
        with patch("urllib.request.urlopen", urlopen):
            risultati = await asyncio.gather(*(web.get_cached("biblioteca", sources.fetch_biblioteca_info) for _ in range(5)))

        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(len(risultati), 5)

    async def test_cache_expires(self):
        urlopen = fake_urlopen(BIBLIOTECA_HTML)
        with patch("urllib.request.urlopen", urlopen):
            await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
            istante, valore = web._page_cache["biblioteca"]
            web._page_cache["biblioteca"] = (istante - web.PAGE_CACHE_TTL - 1, valore)
            await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
            await self.attendi_aggiornamenti_in_background()

        self.assertEqual(urlopen.call_count, 2)

    async def test_cache_serves_stale_copy_when_site_is_down(self):
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            valido = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        istante, valore = web._page_cache["biblioteca"]
        web._page_cache["biblioteca"] = (istante - web.PAGE_CACHE_TTL - 1, valore)

        with patch("urllib.request.urlopen", side_effect=OSError("rete assente")):
            self.assertEqual(await web.get_cached("biblioteca", sources.fetch_biblioteca_info), valido)
            await self.attendi_aggiornamenti_in_background()
        self.assertEqual(web._page_cache["biblioteca"][1], valido)

    async def test_cache_without_copy_propagates_error(self):
        with patch("urllib.request.urlopen", side_effect=OSError("rete assente")) as urlopen:
            with self.assertRaises(OSError):
                await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        self.assertNotIn("biblioteca", web._page_cache)
        self.assertEqual(urlopen.call_count, 2)  # un nuovo tentativo, poi l'errore

    @staticmethod
    def http_500():
        import urllib.error
        return urllib.error.HTTPError(data.BIBLIOTECA_URL, 500, "Internal Server Error", {}, None)

    async def test_retries_once_after_http_500_without_copy(self):
        risposta = fake_urlopen(BIBLIOTECA_HTML).return_value
        with patch("urllib.request.urlopen", side_effect=[self.http_500(), risposta]) as urlopen:
            info = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)

        self.assertEqual(urlopen.call_count, 2)
        self.assertIn("Mercoledì", info["orari"])

    async def test_no_retry_and_no_hammering_when_copy_available(self):
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            valido = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        istante, valore = web._page_cache["biblioteca"]
        web._page_cache["biblioteca"] = (istante - web.PAGE_CACHE_TTL - 1, valore)

        with patch("urllib.request.urlopen", side_effect=self.http_500()) as urlopen:
            self.assertEqual(await web.get_cached("biblioteca", sources.fetch_biblioteca_info), valido)
            self.assertEqual(await web.get_cached("biblioteca", sources.fetch_biblioteca_info), valido)
            await self.attendi_aggiornamenti_in_background()
            self.assertEqual(await web.get_cached("biblioteca", sources.fetch_biblioteca_info), valido)
            await self.attendi_aggiornamenti_in_background()

        # Un solo tentativo, e nei minuti successivi il sito non viene ricontattato
        self.assertEqual(urlopen.call_count, 1)

    async def test_saved_copy_survives_restart(self):
        storage.medici_utenti = {"42": "htet"}
        with patch("urllib.request.urlopen", fake_urlopen(HTET_HTML)), \
             patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 6, 10, 0))):
            await handlers.send_medico_hours(self.make_update(), self.context)
        messaggio_normale = self.sent_texts()[0]
        self.assertTrue(os.path.exists(web.PAGE_CACHE_FILE))

        # Riavvio del bot (cache in memoria vuota) mentre il sito del Comune dà errore 500
        web._page_cache.clear()
        self.context.bot.send_message.reset_mock()
        with patch("urllib.request.urlopen", side_effect=self.http_500()), \
             patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 6, 10, 0))):
            await handlers.send_medico_hours(self.make_update(), self.context)

        self.assertEqual(self.sent_texts()[0], messaggio_normale)

    async def test_corrupted_saved_copy_is_ignored(self):
        with open(web.PAGE_CACHE_FILE, "w") as f:
            f.write("{non è json")
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            info = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)

        self.assertIn("Lunedì", info["orari"])
        with open(web.PAGE_CACHE_FILE) as f:
            self.assertIn("biblioteca", json.load(f))

    # --- Copia scaduta: risposta subito, download in background (ASY-01) ---

    async def attendi_aggiornamenti_in_background(self):
        """Aspetta i download partiti in background, da chiamare dentro il patch della rete."""
        await asyncio.gather(*list(web._aggiornamenti.values()))

    def scadi_copia(self, nome, secondi_oltre_ttl=1):
        istante, valore = web._page_cache[nome]
        web._page_cache[nome] = (istante - web.PAGE_CACHE_TTL - secondi_oltre_ttl, valore)

    @staticmethod
    def sito_bloccato(pagina):
        """Sito del Comune che risponde solo dopo sblocca.set(), per simularne la lentezza."""
        sblocca = threading.Event()
        risposta = fake_urlopen(pagina).return_value

        def urlopen(*args, **kwargs):
            sblocca.wait(2)
            return risposta
        return urlopen, sblocca

    BIBLIOTECA_HTML_NUOVA = BIBLIOTECA_HTML.replace(
        "<li>Mercoled&igrave; dalle 15:00 alle 18:00</li>", "<li>Mercoled&igrave; dalle 16:00 alle 19:00</li>")

    async def test_expired_copy_is_served_without_waiting_for_the_site(self):
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            vecchia = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        self.scadi_copia("biblioteca")

        sito_lento, sblocca = self.sito_bloccato(self.BIBLIOTECA_HTML_NUOVA)
        with patch("urllib.request.urlopen", side_effect=sito_lento) as urlopen:
            # Prima della correzione la richiesta aspettava il sito: qui scadrebbe il timeout
            valore = await asyncio.wait_for(web.get_cached("biblioteca", sources.fetch_biblioteca_info), timeout=1)
            self.assertEqual(valore, vecchia)
            sblocca.set()
            await self.attendi_aggiornamenti_in_background()

        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(web._page_cache["biblioteca"][1]["orari"]["Mercoledì"], ["16:00 - 19:00"])
        with open(web.PAGE_CACHE_FILE, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["biblioteca"]["orari"]["Mercoledì"], ["16:00 - 19:00"])

    async def test_biblioteca_answers_immediately_when_site_is_slow(self):
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        self.scadi_copia("biblioteca")

        update = self.make_update()
        sito_lento, sblocca = self.sito_bloccato(self.BIBLIOTECA_HTML_NUOVA)
        with patch("urllib.request.urlopen", side_effect=sito_lento), \
             patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 7, 10, 0))):  # mercoledì
            await asyncio.wait_for(handlers.send_biblioteca_hours(update, self.context), timeout=1)
            sblocca.set()
            await self.attendi_aggiornamenti_in_background()

        self.assertIn("🕒 15:00 - 18:00", update.message.reply_text.call_args.args[0])

    async def test_concurrent_requests_on_expired_copy_download_once(self):
        urlopen = fake_urlopen(BIBLIOTECA_HTML)
        with patch("urllib.request.urlopen", urlopen):
            await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
            self.scadi_copia("biblioteca")
            await asyncio.gather(*(web.get_cached("biblioteca", sources.fetch_biblioteca_info) for _ in range(5)))
            await self.attendi_aggiornamenti_in_background()

        self.assertEqual(urlopen.call_count, 2)  # il primo download e un solo aggiornamento

    async def test_copy_older_than_stale_max_age_waits_for_fresh_page(self):
        # Oltre STALE_MAX_AGE la copia è troppo vecchia per mostrarla senza prima riprovare il sito
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        self.scadi_copia("biblioteca", secondi_oltre_ttl=web.STALE_MAX_AGE)

        with patch("urllib.request.urlopen", fake_urlopen(self.BIBLIOTECA_HTML_NUOVA)):
            info = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)

        self.assertEqual(info["orari"]["Mercoledì"], ["16:00 - 19:00"])
        self.assertFalse(web._aggiornamenti)

    async def test_copy_older_than_stale_max_age_is_still_used_if_site_is_down(self):
        with patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML)):
            valido = await web.get_cached("biblioteca", sources.fetch_biblioteca_info)
        self.scadi_copia("biblioteca", secondi_oltre_ttl=web.STALE_MAX_AGE)

        with patch("urllib.request.urlopen", side_effect=self.http_500()):
            self.assertEqual(await web.get_cached("biblioteca", sources.fetch_biblioteca_info), valido)

    async def test_error_handler_logs_exception(self):
        try:
            raise RuntimeError("errore di prova")
        except RuntimeError as e:
            errore = e
        with self.assertLogs("trash_bot", level="ERROR") as log:
            await handlers.error_handler(None, SimpleNamespace(error=errore))

        self.assertIn("errore di prova", "\n".join(log.output))

    # --- Log giornalieri ---

    def test_log_rotation_does_not_reopen_file_on_every_record(self):
        handler = logs.logger.handlers[0]
        with patch.object(logs, "datetime", fake_datetime(datetime(2030, 1, 1, 10, 0))):
            logs.logger.info("primo messaggio del nuovo giorno")
            stream = handler.stream
            logs.logger.info("secondo messaggio")
            self.assertIs(handler.stream, stream)

        self.assertTrue(os.path.isabs(handler.baseFilename))
        self.assertTrue(os.path.exists(os.path.join("logs", "bot_2030-01-01.log")))

    def test_bot_token_never_logged_by_httpx(self):
        # httpx scrive a livello INFO l'URL di ogni chiamata, e per Telegram l'URL contiene il token:
        # anche abilitando INFO/DEBUG su tutti i log (es. per indagare la lentezza) non deve comparire
        logs.setup_logging(config.data_path("logs"))
        radice = logging.getLogger()
        self.addCleanup(radice.setLevel, radice.level)
        radice.setLevel(logging.DEBUG)

        self.assertFalse(logging.getLogger("httpx").isEnabledFor(logging.INFO))
        self.assertTrue(logging.getLogger("httpx").isEnabledFor(logging.WARNING))

    def test_old_logs_are_deleted_on_day_change(self):
        vecchio = os.path.join("logs", "bot_2029-12-01.log")
        recente = os.path.join("logs", "bot_2029-12-30.log")
        for nome in (vecchio, recente):
            with open(nome, "w") as f:
                f.write("log\n")

        with patch.object(logs, "datetime", fake_datetime(datetime(2030, 1, 2, 10, 0))):
            logs.logger.info("nuovo giorno")

        self.assertFalse(os.path.exists(vecchio))
        self.assertTrue(os.path.exists(recente))

    # --- Avvio del bot ---

    def test_token_from_environment_overrides_config(self):
        with patch.dict(os.environ, {"TELEGRAM_TOKEN": "999:ENV"}), \
             patch.object(Application, "run_polling", autospec=True) as run_polling:
            app.main()

        self.assertEqual(run_polling.call_args.args[0].bot.token, "999:ENV")

    def test_token_from_config_without_environment(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TELEGRAM_TOKEN", None)
            with patch.object(Application, "run_polling", autospec=True) as run_polling:
                app.main()

        self.assertEqual(run_polling.call_args.args[0].bot.token, "123:TEST")

    def test_data_dir_from_environment(self):
        cartella = tempfile.mkdtemp(prefix="trash_bot_data_")
        with open(os.path.join(cartella, "config.json"), "w") as f:
            json.dump({"token": "123:DIR", "calendar_file": "cal.json"}, f)
        os.makedirs(os.path.join(cartella, "data", "trash"))
        with open(os.path.join(cartella, "data", "trash", "cal.json"), "w") as f:
            json.dump({"01-01-30": ["CARTA"]}, f)

        with patch.dict(os.environ, {"BOT_DATA_DIR": cartella}):
            cfg, calendario = config.load_config()
            storage.add_chat_id(7)
            storage.save_medico_utente(7, "marzo")

        self.assertEqual(cfg["token"], "123:DIR")
        self.assertEqual(calendario, {"01-01-30": ["CARTA"]})
        with open(os.path.join(cartella, "subscribers.json")) as f:
            self.assertEqual(json.load(f), [7])
        self.assertTrue(os.path.exists(os.path.join(cartella, storage.MEDICI_UTENTI_FILE)))
        self.assertFalse(os.path.exists("subscribers.json"))

    def make_data_dir(self, calendar_file, posizione_calendario):
        """Cartella dati con config.json che punta a calendar_file e il calendario in posizione_calendario."""
        cartella = tempfile.mkdtemp(prefix="trash_bot_cal_")
        with open(os.path.join(cartella, "config.json"), "w") as f:
            json.dump({"token": "123:CAL", "calendar_file": calendar_file}, f)
        percorso = os.path.join(cartella, *posizione_calendario.split("/"))
        os.makedirs(os.path.dirname(percorso), exist_ok=True)
        with open(percorso, "w") as f:
            json.dump({"05-01-26": ["CARTA"]}, f)
        return cartella

    def test_calendar_is_read_from_data_trash(self):
        # Conta solo il nome del file: entrambi i valori indicano data/trash/2026.json
        for calendar_file in ("2026.json", "data/trash/2026.json"):
            with self.subTest(calendar_file=calendar_file):
                cartella = self.make_data_dir(calendar_file, "data/trash/2026.json")
                with patch.dict(os.environ, {"BOT_DATA_DIR": cartella}), \
                     self.assertNoLogs("trash_bot", level="WARNING"):
                    _, calendario = config.load_config()
                self.assertEqual(calendario, {"05-01-26": ["CARTA"]})

    def test_calendar_outside_data_trash_is_not_used(self):
        cartella = self.make_data_dir("2026.json", "2026.json")
        with patch.dict(os.environ, {"BOT_DATA_DIR": cartella}), \
             self.assertLogs("trash_bot", level="ERROR") as log:
            with self.assertRaises(FileNotFoundError):
                config.load_config()
        self.assertTrue(any(os.path.join("data", "trash", "2026.json") in riga for riga in log.output))

    def test_missing_calendar_still_fails_clearly(self):
        cartella = self.make_data_dir("2027.json", "data/trash/2026.json")
        with patch.dict(os.environ, {"BOT_DATA_DIR": cartella}), \
             self.assertLogs("trash_bot", level="ERROR") as log:
            with self.assertRaises(FileNotFoundError):
                config.load_config()
        self.assertTrue(any("2027.json" in riga for riga in log.output))

    def make_data_dir_with_config(self, contenuto_config):
        cartella = self.make_data_dir("2026.json", "data/trash/2026.json")
        with open(os.path.join(cartella, "config.json"), "w") as f:
            json.dump(contenuto_config, f)
        return cartella

    def test_missing_token_or_calendar_file_fails_clearly(self):
        # Prima: KeyError più avanti (token) o subito (calendar_file), senza una riga nel log del bot (DEP-05)
        for contenuto, atteso in (({"calendar_file": "2026.json"}, "TELEGRAM_TOKEN"),
                                  ({"token": "123:CAL"}, "calendar_file")):
            with self.subTest(atteso=atteso):
                cartella = self.make_data_dir_with_config(contenuto)
                with patch.dict(os.environ, {"BOT_DATA_DIR": cartella}), \
                     self.assertLogs("trash_bot", level="ERROR") as log:
                    os.environ.pop("TELEGRAM_TOKEN", None)
                    with self.assertRaises(ValueError):
                        config.load_config()
                self.assertTrue(any(atteso in riga for riga in log.output))

    def test_token_only_in_environment(self):
        # Configurazione consigliata dal README: token solo nell'EnvironmentFile di systemd
        cartella = self.make_data_dir_with_config({"calendar_file": "2026.json"})
        with patch.dict(os.environ, {"BOT_DATA_DIR": cartella, "TELEGRAM_TOKEN": "999:ENV"}):
            cfg, calendario = config.load_config()
        self.assertEqual(cfg["token"], "999:ENV")
        self.assertEqual(calendario, {"05-01-26": ["CARTA"]})

    def test_calendar_with_accents_is_read_as_utf8_with_any_system_encoding(self):
        # Il calendario si scrive a mano in UTF-8: deve leggersi uguale anche dove la codifica di
        # sistema non è UTF-8 (Windows cp1252, locale C). Qui si forza ASCII nel processo figlio (DEP-01)
        cartella = self.make_data_dir("2026.json", "data/trash/2026.json")
        atteso = {"05-01-26": ["CARTA", "RACCOLTA STRAORDINARIA - CITTÀ"]}
        with open(os.path.join(cartella, "data", "trash", "2026.json"), "w", encoding="utf-8") as f:
            json.dump(atteso, f, ensure_ascii=False)

        codice = (f"import json, sys; sys.path.insert(0, {PROJECT_DIR!r}); from taino_bot import config; "
                  "print(json.dumps(config.load_config()[1]))")
        ambiente = dict(os.environ, BOT_DATA_DIR=cartella, LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        risultato = subprocess.run([sys.executable, "-c", codice], cwd=cartella, env=ambiente, capture_output=True, text=True)

        self.assertEqual(risultato.returncode, 0, risultato.stderr)
        self.assertEqual(json.loads(risultato.stdout), atteso)

    def test_config_and_calendar_saved_with_bom_are_read(self):
        # Alcuni editor di Windows salvano "UTF-8 con BOM": json.load lo rifiuta se non si usa utf-8-sig
        cartella = self.make_data_dir("2026.json", "data/trash/2026.json")
        for nome in ("config.json", os.path.join("data", "trash", "2026.json")):
            percorso = os.path.join(cartella, nome)
            with open(percorso, encoding="utf-8") as f:
                contenuto = f.read()
            with open(percorso, "w", encoding="utf-8-sig") as f:
                f.write(contenuto)

        with patch.dict(os.environ, {"BOT_DATA_DIR": cartella}):
            cfg, calendario = config.load_config()
        self.assertEqual(cfg["calendar_file"], "2026.json")
        self.assertEqual(calendario, {"05-01-26": ["CARTA"]})

    def test_repository_data_files_are_in_place(self):
        self.assertTrue(os.path.isfile(os.path.join(PROJECT_DIR, "data", "doctors", "marzo.pdf")))

        # Il calendario versionato è dove lo cerca il bot con "calendar_file": "2026.json"
        with patch.dict(os.environ, {"BOT_DATA_DIR": PROJECT_DIR}):
            percorso = config.calendar_path("2026.json")
        with open(percorso) as f:
            calendario = json.load(f)
        self.assertTrue(calendario)
        for giorno, rifiuti in calendario.items():
            self.assertRegex(giorno, r"^\d{2}-\d{2}-26$")
            self.assertIsInstance(rifiuti, list)

    def test_calendar_2027_also_contains_all_2026_dates(self):
        # DAT-01: il bot legge un solo calendario, solo all'avvio. 2027.json deve contenere anche tutte
        # le date del 2026, così si può passare al nuovo file in qualsiasi giorno senza perdere dicembre
        def senza_chiavi_doppie(coppie):
            chiavi = [k for k, _ in coppie]
            self.assertEqual(len(chiavi), len(set(chiavi)), "data ripetuta nel calendario")
            return dict(coppie)

        calendari = {}
        for anno in ("2026", "2027"):
            with patch.dict(os.environ, {"BOT_DATA_DIR": PROJECT_DIR}):
                percorso = config.calendar_path(f"{anno}.json")
            with open(percorso, encoding="utf-8") as f:
                calendari[anno] = json.load(f, object_pairs_hook=senza_chiavi_doppie)

        nuovo = calendari["2027"]
        self.assertEqual({g: r for g, r in nuovo.items() if g.endswith("-26")}, calendari["2026"])
        mesi_2027 = {datetime.strptime(g, "%d-%m-%y").month for g in nuovo if g.endswith("-27")}
        self.assertEqual(mesi_2027, set(range(1, 13)))
        for giorno, rifiuti in nuovo.items():
            self.assertRegex(giorno, r"^\d{2}-\d{2}-2[67]$")
            datetime.strptime(giorno, "%d-%m-%y")  # data valida
            self.assertTrue(rifiuti)
            for rifiuto in rifiuti:
                self.assertIn(rifiuto, messages.TRASH_ICONS)

    def test_import_has_no_side_effects(self):
        cartella_vuota = tempfile.mkdtemp(prefix="trash_bot_import_")
        risultato = subprocess.run(
            [sys.executable, "-c", f"import sys; sys.path.insert(0, {PROJECT_DIR!r}); import trash_bot"],
            cwd=cartella_vuota, capture_output=True, text=True
        )
        self.assertEqual(risultato.returncode, 0, risultato.stderr)
        self.assertEqual(os.listdir(cartella_vuota), [])

    def test_main_registers_handlers_and_daily_job(self):
        with patch.object(Application, "run_polling", autospec=True) as run_polling:
            app.main()

        self.assertEqual(sources.calendar_data, CALENDARIO)
        self.assertEqual(len(logs.logger.handlers), 1)
        application = run_polling.call_args.args[0]
        comandi = sorted(c for h in application.handlers[0] if hasattr(h, "commands") for c in h.commands)
        self.assertEqual(comandi, ["biblioteca", "ecocentro", "help", "medico", "start", "stop", "trash"])
        self.assertEqual(len(application.handlers[0]), 9)
        self.assertGreater(application.update_processor.max_concurrent_updates, 1)
        self.assertIn(handlers.error_handler, application.error_handlers)
        job = application.job_queue.get_jobs_by_name("daily_trash_notification")
        self.assertEqual(len(job), 1)
        trigger = job[0].job.trigger
        self.assertIn("hour='20'", str(trigger))
        self.assertIn("minute='0'", str(trigger))
        self.assertEqual(str(trigger.timezone), "Europe/Rome")

        # Alle 20:00 di Roma sia con l'ora solare sia con l'ora legale
        from datetime import timezone
        for oggi, ora_utc in ((datetime(2026, 1, 15, 12, tzinfo=timezone.utc), 19),
                              (datetime(2026, 7, 15, 12, tzinfo=timezone.utc), 18)):
            prossimo = trigger.get_next_fire_time(None, oggi)
            self.assertEqual((prossimo.hour, prossimo.minute), (20, 0))
            self.assertEqual(prossimo.astimezone(timezone.utc).hour, ora_utc)

    def test_handlers_answer_only_in_private_chats(self):
        # UX-06: in gruppi e canali nessun handler risponde (niente cancellazioni né iscrizioni)
        with patch.object(Application, "run_polling", autospec=True) as run_polling:
            app.main()
        application = run_polling.call_args.args[0]
        utente = User(1, "Utente", False)

        def gestori(tipo_chat, testo, modificato=False):
            chat = Chat(-100 if tipo_chat != Chat.PRIVATE else 42, tipo_chat)
            entita = [MessageEntity(MessageEntity.BOT_COMMAND, 0, len(testo.split()[0]))] if testo.startswith("/") else None
            messaggio = Message(1, datetime(2026, 1, 5, 10), chat, from_user=utente, text=testo, entities=entita)
            messaggio.set_bot(application.bot)
            if tipo_chat == Chat.CHANNEL:
                campo = "edited_channel_post" if modificato else "channel_post"
            else:
                campo = "edited_message" if modificato else "message"
            update = Update(1, **{campo: messaggio})
            # Come nel dispatch: dentro un gruppo di handler viene eseguito solo il primo che accetta l'update
            return [h.callback for h in application.handlers[0] if h.check_update(update)][:1]

        with patch.object(ExtBot, "username", new_callable=PropertyMock, return_value="taino_bot"):
            for modificato in (False, True):
                self.assertEqual(gestori(Chat.PRIVATE, "/trash", modificato), [handlers.send_trash_exposure])
                self.assertEqual(gestori(Chat.PRIVATE, "/biblioteca@taino_bot", modificato), [handlers.send_biblioteca_hours])
                self.assertEqual(gestori(Chat.PRIVATE, "/help", modificato), [handlers.start])
                self.assertEqual(gestori(Chat.PRIVATE, "/stop", modificato), [handlers.stop])
                self.assertEqual(gestori(Chat.PRIVATE, "/sconosciuto", modificato), [handlers.handle_message])
                self.assertEqual(gestori(Chat.PRIVATE, "ciao", modificato), [handlers.handle_message])
                for tipo_chat in (Chat.GROUP, Chat.SUPERGROUP, Chat.CHANNEL):
                    for testo in ("/start", "/help", "/stop", "/trash@taino_bot", "/medico", "ciao"):
                        with self.subTest(chat=tipo_chat, testo=testo, modificato=modificato):
                            self.assertEqual(gestori(tipo_chat, testo, modificato), [])

    # --- Testi esatti di tutti i messaggi ---

    async def record_scenario(self, scenario, giorno, chat_id=42):
        """Esegue uno scenario e registra, in ordine, tutti i messaggi inviati o modificati dal bot."""
        chiamate = []

        def recorder(tipo):
            async def registra(*args, **kwargs):
                chiamate.append({
                    "tipo": tipo,
                    "testo": args[0] if args else kwargs.get("text"),
                    "parse_mode": kwargs.get("parse_mode"),
                    "markup": describe_markup(kwargs.get("reply_markup"))
                })
                return SimpleNamespace(message_id=100)
            return registra

        message = SimpleNamespace(reply_text=AsyncMock(side_effect=recorder("reply_text")), delete=AsyncMock())
        update = SimpleNamespace(effective_chat=SimpleNamespace(id=chat_id), message=message, effective_message=message)
        query = SimpleNamespace(
            data=None,
            answer=AsyncMock(),
            edit_message_text=AsyncMock(side_effect=recorder("edit_message_text")),
            message=SimpleNamespace(chat=SimpleNamespace(id=chat_id), reply_text=AsyncMock(side_effect=recorder("reply_text")))
        )
        callback_update = SimpleNamespace(callback_query=query)
        self.context.bot.send_message = AsyncMock(side_effect=recorder("send_message"))

        with patch.object(utils, "datetime", fake_datetime(giorno)):
            await scenario(update, callback_update)
        return chiamate

    async def collect_all_scenarios(self):
        lun, mar, mer, sab = datetime(2026, 1, 5, 18), datetime(2026, 1, 6, 10), datetime(2026, 1, 7, 10), datetime(2026, 1, 10, 10)
        estate_lun, estate_sab = datetime(2026, 6, 1, 10), datetime(2026, 6, 6, 10)
        ctx = self.context
        htet = patch("urllib.request.urlopen", fake_urlopen(HTET_HTML))
        biblioteca = patch("urllib.request.urlopen", fake_urlopen(BIBLIOTECA_HTML))
        rete_assente = patch("urllib.request.urlopen", side_effect=OSError("rete assente"))

        def reset(subscribers=(), medici=None):
            storage.subscribers = list(subscribers)
            storage.medici_utenti = dict(medici or {})
            web._page_cache.clear()
            if os.path.exists(web.PAGE_CACHE_FILE):
                os.remove(web.PAGE_CACHE_FILE)
            ctx.chat_data.clear()

        async def scelta(dato, cu):
            cu.callback_query.data = dato
            await handlers.handle_medico_choice(cu, ctx)

        scenari = []

        def add(nome, funzione, giorno, setup=None, rete=None):
            scenari.append((nome, funzione, giorno, setup or {}, rete))

        add("start", lambda u, cu: handlers.start(u, ctx), lun)
        add("stop_iscritto", lambda u, cu: handlers.stop(u, ctx), lun, {"subscribers": [42]})
        add("stop_non_iscritto", lambda u, cu: handlers.stop(u, ctx), lun)
        add("trash_nuovo_iscritto", lambda u, cu: handlers.send_trash_exposure(u, ctx), lun)
        add("trash_iscritto", lambda u, cu: handlers.send_trash_exposure(u, ctx), lun, {"subscribers": [42]})
        add("trash_niente_domani", lambda u, cu: handlers.send_trash_exposure(u, ctx), sab, {"subscribers": [42]})
        add("trash_rifiuto_sconosciuto", lambda u, cu: handlers.send_trash_exposure(u, ctx), mer, {"subscribers": [42]})
        add("notifica_serale", lambda u, cu: handlers.send_daily_notification(ctx), mar, {"subscribers": [1, 2]})
        add("ecocentro_inverno_lunedi", lambda u, cu: handlers.send_ecocentro_openings(u, ctx), lun)
        add("ecocentro_inverno_chiuso", lambda u, cu: handlers.send_ecocentro_openings(u, ctx), mar)
        add("ecocentro_inverno_sabato", lambda u, cu: handlers.send_ecocentro_openings(u, ctx), sab)
        add("ecocentro_estate_lunedi", lambda u, cu: handlers.send_ecocentro_openings(u, ctx), estate_lun)
        add("ecocentro_estate_sabato", lambda u, cu: handlers.send_ecocentro_openings(u, ctx), estate_sab)
        add("medico_domanda", lambda u, cu: handlers.send_medico_hours(u, ctx), lun)
        add("medico_scelta_marzo", lambda u, cu: scelta("medico:marzo", cu), lun)
        add("medico_scelta_htet", lambda u, cu: scelta("medico:htet", cu), mar, rete=htet)
        add("medico_cambia", lambda u, cu: scelta("medico:cambia", cu), lun, {"medici": {"42": "marzo"}})
        add("medico_marzo_martedi", lambda u, cu: handlers.send_medico_hours(u, ctx), mar, {"medici": {"42": "marzo"}})
        add("medico_marzo_sabato", lambda u, cu: handlers.send_medico_hours(u, ctx), sab, {"medici": {"42": "marzo"}})
        add("medico_htet_mercoledi", lambda u, cu: handlers.send_medico_hours(u, ctx), mer, {"medici": {"42": "htet"}}, htet)
        add("medico_htet_errore", lambda u, cu: handlers.send_medico_hours(u, ctx), mar, {"medici": {"42": "htet"}}, rete_assente)
        add("biblioteca_aperta", lambda u, cu: handlers.send_biblioteca_hours(u, ctx), mer, rete=biblioteca)
        add("biblioteca_chiusa", lambda u, cu: handlers.send_biblioteca_hours(u, ctx), mar, rete=biblioteca)
        add("biblioteca_errore", lambda u, cu: handlers.send_biblioteca_hours(u, ctx), mar, rete=rete_assente)
        add("messaggio_libero_nuovo", lambda u, cu: handlers.handle_message(u, ctx), lun)
        add("messaggio_libero_iscritto", lambda u, cu: handlers.handle_message(u, ctx), lun, {"subscribers": [42]})

        risultati = {}
        for nome, funzione, giorno, setup, rete in scenari:
            reset(**setup)
            if rete:
                with rete:
                    risultati[nome] = await self.record_scenario(funzione, giorno)
            else:
                risultati[nome] = await self.record_scenario(funzione, giorno)
        return risultati

    # --- Markdown dei testi dinamici (UX-01) ---

    def test_markdown_parser_follows_telegram_rules(self):
        # Esempi della documentazione della Bot API
        self.assertEqual(testo_visibile_markdown(r"_snake_\__case_"), "snake_case")
        self.assertEqual(testo_visibile_markdown(r"*2*\**2=4*"), "2*2=4")
        with self.assertRaises(ValueError):
            testo_visibile_markdown("_a_b_")

    async def test_all_markdown_messages_parse(self):
        risultati = await self.collect_all_scenarios()
        for nome, chiamate in risultati.items():
            for chiamata in chiamate:
                if chiamata["parse_mode"] == "Markdown":
                    with self.subTest(scenario=nome):
                        testo_visibile_markdown(chiamata["testo"])

    def test_dynamic_text_inside_bold_and_italic(self):
        # Dentro *...* e _..._ escape_markdown non basta: "_" chiude il corsivo, "\*" resta visibile
        messaggio, _ = messages.format_medico_message(
            "htet", data.MARZO_STUDI, ["Ricette: dott_newin@example.org", "Tel. 0331*956405"], "Lunedì")
        visibile = testo_visibile_markdown(messaggio)
        self.assertIn("ℹ️ Ricette: dott_newin@example.org\n", visibile)
        self.assertIn("ℹ️ Tel. 0331*956405\n", visibile)

        trash = testo_visibile_markdown(messages.format_trash_message(["RAEE * piccoli"]))
        self.assertIn("• 🔹 RAEE * piccoli\n", trash)

        info = {"orari": {}, "sede": None, "telefono": None, "email": None, "aggiornamento": "18_02_2026 [rev*2]"}
        biblioteca = testo_visibile_markdown(messages.format_biblioteca_message(info, "Lunedì"))
        self.assertTrue(biblioteca.endswith("Orari aggiornati al 18_02_2026 [rev*2]"))

    async def test_htet_contact_with_underscore_is_sent_correctly(self):
        # Basta un indirizzo con "_" sulla pagina del Comune perché Telegram rifiuti il messaggio
        storage.medici_utenti = {"42": "htet"}
        pagina = HTET_HTML.replace("dott.newin@gmail.com", "dott_newin@example.org")
        with patch("urllib.request.urlopen", fake_urlopen(pagina)), \
             patch.object(utils, "datetime", fake_datetime(datetime(2026, 1, 6, 10, 0))):
            await handlers.send_medico_hours(self.make_update(), self.context)

        self.assertIn("dott_newin@example.org", testo_visibile_markdown(self.sent_texts()[0]))

    async def test_exact_message_texts(self):
        risultati = await self.collect_all_scenarios()

        if os.environ.get("UPDATE_SNAPSHOTS"):
            os.makedirs(os.path.dirname(SNAPSHOT_FILE), exist_ok=True)
            with open(SNAPSHOT_FILE, "w", encoding="utf-8") as f:
                json.dump(risultati, f, ensure_ascii=False, indent=2)
            self.skipTest("snapshot rigenerati")

        with open(SNAPSHOT_FILE, encoding="utf-8") as f:
            attesi = json.load(f)
        self.assertEqual(sorted(risultati), sorted(attesi))
        for nome in attesi:
            with self.subTest(scenario=nome):
                self.assertEqual(risultati[nome], attesi[nome])


if __name__ == "__main__":
    unittest.main()
