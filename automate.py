import pyautogui
import pytesseract
import keyboard
import threading
import time
import gspread
import re
import difflib
from PIL import ImageOps
from twilio.rest import Client
from oauth2client.service_account import ServiceAccountCredentials

from config import (
    ACCOUNT_SID,
    AUTH_TOKEN,
    TWILIO_NUMBER,
    YOUR_NUMBER,
    MOVE_DURATION,
    MOVE_DELAY,
    ERLS_CLICK,
    ERLS_CLICK_DELAY,
    OCR_REGION,
    OCR_SCALE,
    OCR_CONFIG,
    ELITE_MODE,
    RUN_BUTTON,
    FIGHT_BUTTON,
    BAG_BUTTON,
    MENU_DELAY,
    POKEBALL_DELAY,
    MAIN_LOOP_DELAY,
)


class Automate:
    """
    Pokemon automation controller.

    Usage
    -----
    from automate import Automate

    bot = Automate()          # connects to Sheets + Twilio
    bot.register_hotkeys()    # F8=start, F9=stop, ESC=stop
    bot.start_automation()    # or call directly without hotkeys
    """

    # ------------------------------------------------------------------ #
    #  CONSTRUCTION                                                        #
    # ------------------------------------------------------------------ #

    def __init__(self):
        # --- Tesseract ---
        pytesseract.pytesseract.tesseract_cmd = (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        )
        print("STEP 1 : Automate initialising")

        # --- Twilio ---
        self.twilio_client = Client(ACCOUNT_SID, AUTH_TOKEN)
        self.twilio_number  = TWILIO_NUMBER
        self.your_number    = YOUR_NUMBER
        print("STEP 2 : Twilio client ready")

        # --- Google Sheets ---
        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]
        print("STEP 3 : Authenticating Google Sheets…")
        credentials = ServiceAccountCredentials.from_json_keyfile_name(
            "credentials.json", scope
        )
        gc          = gspread.authorize(credentials)
        self.sheet  = gc.open("Poke_Status").sheet1
        print("STEP 4 : Google Sheets connected")

        # --- Pokemon database ---
        self.pokemon_caught: dict[str, bool] = {}
        print("STEP 5 : Loading Pokémon records…")
        self._load_pokemon_database()
        print("STEP 6 : Pokémon database loaded")

        # --- Runtime state ---
        self.running      = False
        self.erls_active  = False
        self._hotkeys_registered = False

        print("================================")
        print("Automate instance ready.")
        print("Call .register_hotkeys() then .start_automation(),")
        print("or call .start_automation() directly.")
        print("================================")

    # ------------------------------------------------------------------ #
    #  POKEMON DATABASE                                                    #
    # ------------------------------------------------------------------ #

    def _load_pokemon_database(self) -> None:
        records = self.sheet.get_all_records()
        for row in records:
            name   = row["Pokemon"]
            caught = str(row["Caught?"]).strip().upper() == "TRUE"
            self.pokemon_caught[name] = caught
        print("\nLoaded Pokémon Database:")
        print(self.pokemon_caught)

    def get_closest_pokemon_name(self, detected_text: str) -> str | None:
        matches = difflib.get_close_matches(
            detected_text,
            list(self.pokemon_caught.keys()),
            n=1,
            cutoff=0.7,
        )
        return matches[0] if matches else None

    # ------------------------------------------------------------------ #
    #  NOTIFICATIONS                                                       #
    # ------------------------------------------------------------------ #

    def send_sms(self, message_text: str) -> None:
        self.twilio_client.messages.create(
            body=message_text,
            from_=self.twilio_number,
            to=self.your_number,
        )
        print("SMS Sent")

    def make_call(self, message_text: str) -> None:
        self.twilio_client.calls.create(
            twiml=(
                f"<Response><Say>{message_text}</Say></Response>"
            ),
            from_=self.twilio_number,
            to=self.your_number,
        )
        print("Call Sent")

    # ------------------------------------------------------------------ #
    #  GOOGLE SHEETS WRITE                                                 #
    # ------------------------------------------------------------------ #

    def mark_pokemon_caught(self, pokemon_name: str) -> None:
        records = self.sheet.get_all_records()
        for index, row in enumerate(records):
            if row["Pokemon"] == pokemon_name:
                self.sheet.update_cell(index + 2, 3, True)
                print(f"{pokemon_name} marked as caught")
                break

    # ------------------------------------------------------------------ #
    #  SCREEN HELPERS                                                      #
    # ------------------------------------------------------------------ #

    def check_erls_popup(self) -> bool:
        try:
            popup = pyautogui.locateOnScreen("erls_popup.png", confidence=0.8)
            return popup is not None
        except pyautogui.ImageNotFoundException:
            return False

    def _capture_and_ocr(self) -> str:
        """Screenshot → grayscale → resize → OCR → cleaned string."""
        image = pyautogui.screenshot(region=OCR_REGION)
        image.save("ocr_region.png")                   # optional debug
        image = ImageOps.grayscale(image)
        image = image.resize(
            (image.width * OCR_SCALE, image.height * OCR_SCALE)
        )
        raw = pytesseract.image_to_string(image, config=OCR_CONFIG)
        return self._clean_ocr(raw)

    @staticmethod
    def _clean_ocr(raw: str) -> str:
        text = raw.strip().replace("\n", "")
        text = re.sub(r"[^A-Za-z\[\] ]", "", text)
        return " ".join(text.split())

    def _resolve_pokemon_name(self, ocr_text: str) -> str:
        matched = self.get_closest_pokemon_name(ocr_text)
        if matched:
            print(f"Corrected OCR: {matched}")
            return matched
        return ocr_text

    # ------------------------------------------------------------------ #
    #  MOVEMENT THREAD                                                     #
    # ------------------------------------------------------------------ #

    def _movement_loop(self) -> None:
        while self.running:
            keyboard.press("a")
            time.sleep(MOVE_DURATION)
            keyboard.release("a")
            time.sleep(MOVE_DELAY)

            keyboard.press("d")
            time.sleep(MOVE_DURATION)
            keyboard.release("d")
            time.sleep(MOVE_DELAY)

    # ------------------------------------------------------------------ #
    #  MAIN AUTOMATION THREAD                                              #
    # ------------------------------------------------------------------ #

    def _automation_loop(self) -> None:
        print("Automation Started")

        while self.running:

            # ── ERLS check ──────────────────────────────────────────────
            if self.check_erls_popup():
                print("ERLS DETECTED")
                self.running     = False
                self.erls_active = True
                self.make_call("Special encounter detected")
                print("Clicking Special Encounter")
                while self.erls_active:
                    pyautogui.click(*ERLS_CLICK)
                    time.sleep(ERLS_CLICK_DELAY)
                break

            # ── OCR ──────────────────────────────────────────────────────
            text = self._capture_and_ocr()
            text = self._resolve_pokemon_name(text)

            is_elite = "[E]" in text
            text     = " ".join(text.replace("[E]", "").split())

            print(f"\nDetected Pokémon: {repr(text)}")

            # ── Elite handling ───────────────────────────────────────────
            if is_elite:
                print("Elite Detected")
                if ELITE_MODE == "RUN":
                    print("Running From Elite")
                    pyautogui.click(*RUN_BUTTON)
                    time.sleep(1)
                    continue
                elif ELITE_MODE == "FIGHT":
                    print("Fighting Elite")
                    # fall through to normal battle logic below

            # ── Valid Pokémon check ──────────────────────────────────────
            if text not in self.pokemon_caught:
                print("Invalid Detection — Skipping…")
                time.sleep(MAIN_LOOP_DELAY)
                continue

            if self.pokemon_caught[text]:
                # Already caught → fight to advance
                print("Already Caught — Fighting")
                pyautogui.click(*FIGHT_BUTTON)
                time.sleep(MENU_DELAY)
                pyautogui.click(*FIGHT_BUTTON)

            else:
                # Not caught → throw Pokéballs until battle ends
                print("Not Caught — Starting Catch Loop")
                self._catch_loop(text)

            time.sleep(MAIN_LOOP_DELAY)

        print("Automation Stopped")

    def _catch_loop(self, target: str) -> None:
        """Keep throwing Pokéballs until the OCR text changes (battle over)."""
        while self.running:
            # Open bag → throw ball
            pyautogui.click(*BAG_BUTTON)
            time.sleep(MENU_DELAY)
            pyautogui.click(*BAG_BUTTON)
            print("Pokéball Thrown")

            time.sleep(POKEBALL_DELAY)

            # Re-read screen
            text_check = self._capture_and_ocr()
            matched    = self.get_closest_pokemon_name(text_check)
            if matched:
                text_check = matched
            text_check = " ".join(text_check.replace("[E]", "").split())

            print(f"Current OCR: {repr(text_check)}")

            if text_check != target:
                print("Battle Ended")
                self.send_sms(f"New Pokemon Caught: {target}")
                self.mark_pokemon_caught(target)
                self.pokemon_caught[target] = True
                break

    # ------------------------------------------------------------------ #
    #  PUBLIC CONTROL API                                                  #
    # ------------------------------------------------------------------ #

    def start_automation(self) -> None:
        """Start the OCR + movement threads."""
        if self.running:
            print("Already running.")
            return
        self.running     = True
        self.erls_active = False

        threading.Thread(target=self._automation_loop, daemon=True).start()
        threading.Thread(target=self._movement_loop,   daemon=True).start()
        print("Threads started.")

    def stop_automation(self) -> None:
        """Stop all automation threads."""
        self.running     = False
        self.erls_active = False
        print("Automation Stopped")

    def register_hotkeys(self) -> None:
        """Bind F8 / F9 / ESC hotkeys. Safe to call once per instance."""
        if self._hotkeys_registered:
            return
        keyboard.add_hotkey("F8",  self.start_automation)
        keyboard.add_hotkey("F9",  self.stop_automation)
        keyboard.add_hotkey("esc", self.stop_automation)
        self._hotkeys_registered = True
        print("Hotkeys registered  (F8=Start  F9=Stop  ESC=Emergency Stop)")