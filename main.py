# birthday20 celebrated in advance
import os
TEXT = (
    "I didn't forget your birthday; I remembered it so hard last month "
    "that my brain filed it under 'already celebrated' "
    "and pre-hugged you in my head."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
