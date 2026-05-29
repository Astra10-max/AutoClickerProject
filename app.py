import keyboard
import automate
from automate import Automate

print(f"automate.py loaded from: {automate.__file__}")

print("STEP 8 : app.py started")

bot = Automate()
bot.register_hotkeys()

print("UI will come later")

keyboard.wait()