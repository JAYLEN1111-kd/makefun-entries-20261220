# packet20 chili crisp jammy egg
import os
TEXT = (
    "Sizzle chili crisp and garlic in butter until crackling, toss with "
    "the noodles and starchy water till glossy, then crown with a jammy "
    "egg, scallions, and lime."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
