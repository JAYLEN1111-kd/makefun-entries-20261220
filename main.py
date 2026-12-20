# momtext20 caps lock proud
import os
TEXT = (
    "HELLO SWEETIE THIS IS MOM. THE PHONE SAYS I AM SHOUTING "
    "BUT I AM JUST PROUD. "
    "LOVE MOM. HOW DO I STOP SHOUTING"
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
