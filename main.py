# wifi20 router campfire cousin
import os
TEXT = (
    "When the Wi-Fi dies, we will gather around the router like a campfire, "
    "tell buffering ghost stories, and send one brave cousin to the library "
    "with a shopping list that just says 'the entire internet, please.'"
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
