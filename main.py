# toddler20 broccoli bedtime treaty
import os
TEXT = (
    "I will eat ONE broccoli if it reads the "
    "bedtime story and the story is about "
    "no more broccoli EVER."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
