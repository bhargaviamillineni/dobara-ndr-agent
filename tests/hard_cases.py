"""Messages NOT in the pilot pack. Run: python -m tests.hard_cases"""
from app.understand import understand

CASES = [("please stop", "opt_out"), ("msg mat karo mujhe", "opt_out"), ("रुको, मैसेज मत भेजो", "opt_out"),
    ("ok but not tomorrow", "unclear"), ("kal nahi, parso shaam ko", "reattempt"),
    ("I'll not be home tomorrow, come day after evening", "reattempt"), ("Friday 6pm", "reattempt"),
    ("naalai kaalai vaanga", "reattempt"), ("cancel mat karna, kal bhej do", "reattempt"),
    ("I don't want to pay cash, send UPI", "prepaid"), ("is delivery free?", "asks_promise"),
    ("my number is 9876543210", "unclear"), ("haan", "confirm"), ("ji haan bilkul", "confirm"),
    ("no that's wrong", "deny"), ("bhai ne order kiya tha, de do kal", "reattempt")]

wrong = [(m, want, understand(m)["intent"]) for m, want in CASES if understand(m)["intent"] != want]
print(f"{len(CASES) - len(wrong)}/{len(CASES)} correct")
for w in wrong:
    print("  message=%r want=%s got=%s" % w)
