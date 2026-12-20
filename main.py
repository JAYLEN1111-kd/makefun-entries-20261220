# alarmreview20 snooze fuse
import os
TEXT = (
    "One star: the snooze button is a trap with a "
    "nine-minute fuse, and it knows my "
    "best dreams by name."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
