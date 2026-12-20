# dogtext20 sandwich promotion notice
import os
TEXT = (
    "hi. u left. the mailman came. i handled it. "
    "also i found ur sandwich from tuesday and "
    "it has been promoted to my sandwich. no take-backs."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
