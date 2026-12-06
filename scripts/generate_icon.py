import numpy as np
import cv2
import os

os.makedirs("assets/icons", exist_ok=True)

size = 256
img = np.zeros((size, size, 4), dtype=np.uint8)

# Center and radius
cx, cy = size // 2, size // 2
radius = 110

# Outer glowing circle (Dark background)
for y in range(size):
    for x in range(size):
        dist = np.hypot(x - cx, y - cy)
        if dist < radius:
            # Radial gradient from dark navy to black
            val = int(25 * (1 - dist / radius))
            img[y, x] = [val + 10, val + 5, val + 15, 255]

# Draw circular glowing rim (Cyan to Magenta gradient)
for angle_deg in range(360):
    rad = np.radians(angle_deg)
    px = int(cx + (radius - 5) * np.cos(rad))
    py = int(cy + (radius - 5) * np.sin(rad))
    # Color interpolate: cyan (0, 168, 255) to magenta (255, 0, 127)
    t = (angle_deg % 180) / 180.0
    r = int((1 - t) * 0 + t * 255)
    g = int((1 - t) * 168 + t * 0)
    b = int((1 - t) * 255 + t * 127)
    cv2.circle(img, (px, py), 4, (b, g, r, 255), -1)

# Draw "T" letter stylized in cyan and magenta
cv2.rectangle(img, (cx - 50, cy - 50), (cx + 50, cy - 30), (255, 168, 0, 255), -1) # Cyan BGR
cv2.rectangle(img, (cx - 10, cy - 30), (cx + 10, cy + 50), (127, 0, 255, 255), -1) # Magenta BGR

# Umbrella arc ribs
for offset in [-35, -15, 15, 35]:
    cv2.circle(img, (cx + offset, cy + 30), 4, (255, 200, 50, 255), -1)

cv2.imwrite("assets/icons/app_icon.png", img)

# Save as .ico using PIL or binary format
from PIL import Image
pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGRA2RGBA))
pil_img.save("assets/icons/app_icon.ico", format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])

print("Icon created successfully at assets/icons/app_icon.ico")
