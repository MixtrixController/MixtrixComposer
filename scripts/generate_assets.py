import numpy as np
import cv2
import wave
import struct
import math
import os

os.makedirs("assets/library", exist_ok=True)

# Generate Arced-Spectrum-3D-Cubes (height=200, width=800)
h, w = 200, 800
img1 = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    for y in range(h):
        r = int(127 * (1 + math.sin(x * 0.03 + y * 0.05)))
        g = int(127 * (1 + math.sin(x * 0.04 - y * 0.02 + 2)))
        b = int(127 * (1 + math.cos(x * 0.02 + y * 0.04 + 4)))
        # Add cube-like grid lines
        if x % 40 < 3 or y % 20 < 2:
            r = min(255, r + 60)
            g = min(255, g + 60)
            b = min(255, b + 60)
        img1[y, x] = [b, g, r]
cv2.imwrite("assets/library/Arced-Spectrum-3D-Cubes.png", img1)

# Generate Audio-Spectrum (height=200, width=800)
img2 = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    bar_h = int(h * 0.4 * (1 + 0.8 * math.sin(x * 0.08) * math.cos(x * 0.03)))
    for y in range(h):
        dist_from_center = abs(y - h // 2)
        if dist_from_center < bar_h:
            hue = int((x * 0.5) % 180)
            img2[y, x] = [255, int(dist_from_center * 255 / h), 200]
# Convert HSV to BGR
hsv = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    bar_h = int(h * 0.42 * (1 + 0.7 * math.sin(x * 0.05) + 0.3 * math.sin(x * 0.15)))
    for y in range(h):
        if abs(y - h // 2) < bar_h:
            hsv[y, x] = [int((x * 0.6) % 180), 240, 255]
        else:
            hsv[y, x] = [0, 0, 15]
img2 = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
cv2.imwrite("assets/library/Audio-Spectrum.png", img2)

# Generate best-abstract.png
img3 = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    for y in range(h):
        v1 = math.sin(x * 0.02 + y * 0.03)
        v2 = math.cos(math.sqrt(x**2 + y**2) * 0.04)
        v3 = math.sin(math.sqrt((x - w/2)**2 + (y - h/2)**2) * 0.05)
        val = (v1 + v2 + v3) / 3.0
        r = int(127 + 127 * math.sin(val * 4))
        g = int(127 + 127 * math.sin(val * 4 + 2))
        b = int(127 + 127 * math.sin(val * 4 + 4))
        img3[y, x] = [b, g, r]
cv2.imwrite("assets/library/best-abstract.png", img3)

# Generate Blades.png
img4 = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    for y in range(h):
        angle = math.atan2(y - h/2, (x % 200) - 100)
        radius = math.hypot(y - h/2, (x % 200) - 100)
        pattern = math.sin(angle * 6 + radius * 0.1)
        intensity = int(max(0, min(255, 128 + 127 * pattern)))
        # Cyan-blue blade
        img4[y, x] = [intensity, int(intensity * 0.7), int(intensity * 0.2)]
cv2.imwrite("assets/library/Blades.png", img4)

# Generate Blossom.png
img5 = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    for y in range(h):
        angle = math.atan2(y - h/2, (x % 150) - 75)
        radius = math.hypot(y - h/2, (x % 150) - 75)
        petals = math.cos(angle * 8) * 30 + 40
        if radius < petals:
            r = int(255 - radius * 2)
            g = int(50 + radius * 1.5)
            b = int(200 - radius)
            img5[y, x] = [max(0, b), max(0, g), max(0, r)]
        else:
            img5[y, x] = [10, 5, 20]
cv2.imwrite("assets/library/Blossom.png", img5)

# Generate Cyber-Grid.png
img6 = np.zeros((h, w, 3), dtype=np.uint8)
for x in range(w):
    for y in range(h):
        gx = (x % 30 == 0)
        gy = (y % 15 == 0)
        if gx or gy:
            img6[y, x] = [255, 200, 0] # bright cyan
        else:
            # gradient floor
            fade = int(255 * (y / h))
            img6[y, x] = [int(fade * 0.4), int(fade * 0.1), int(fade * 0.3)]
cv2.imwrite("assets/library/Cyber-Grid.png", img6)

# Generate sample audio: sample_beat.wav (10 seconds, 44100Hz)
samplerate = 44100
duration = 10.0 # seconds
t = np.linspace(0, duration, int(samplerate * duration), endpoint=False)
# Kick beat every 0.5s + synth melody
beat_freq = 2.0
kick = np.exp(-((t % 0.5) * 30)) * np.sin(2 * np.pi * 60 * t)
melody = 0.3 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 660 * t)
wave_data = np.clip((kick + melody) * 0.7, -1.0, 1.0)
int_data = (wave_data * 32767).astype(np.int16)

with wave.open("assets/sample_beat.wav", "w") as wav_file:
    wav_file.setnchannels(1)
    wav_file.setsampwidth(2)
    wav_file.setframerate(samplerate)
    wav_file.writeframes(int_data.tobytes())

print("Sample assets successfully generated!")
