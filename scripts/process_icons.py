from PIL import Image
import cv2
import numpy as np

# 1. Load logo no 2
logo_path = "assets/icons/app_logo.jpg"
pil_img = Image.open(logo_path).convert("RGBA")

# Save as PNG
png_path = "assets/icons/app_icon.png"
pil_img.save(png_path, "PNG")

# Generate crisp multi-resolution .ico for Windows (.exe and taskbar)
ico_path = "assets/icons/app_icon.ico"
sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
pil_img.save(ico_path, format="ICO", sizes=sizes)

print("Saved app_icon.png and app_icon.ico successfully from logo no 2!")
