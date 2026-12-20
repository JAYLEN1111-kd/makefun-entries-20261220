# alarmtext20 fifth snooze floor
import os
TEXT = (
    "Fifth snooze? Bold. The floor is cold, your 9 a.m. is "
    "starting without you, and yesterday-you "
    "swore we were 'morning people' now."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
