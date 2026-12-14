"""This runs animals10.onnx in OpenCV 5 on the photos in cats/ and dogs/,
which I downloaded off of Google."""
from pathlib import Path

import cv2
import numpy as np

# Output order is the "raw-img" folder names, sorted alphabetically
# I had to translate these all to English, because the original names were
# in Italian for some reason...
LABELS = ["butterfly", "cat", "chicken", "cow", "dog",
          "elephant", "horse", "sheep", "spider", "squirrel"]

net = cv2.dnn.readNetFromONNX("animals10.onnx")
correct = total = 0
for path in sorted(Path("cats").iterdir()) + sorted(Path("dogs").iterdir()):
    img = cv2.imread(str(path))
    if img is None:  # in other words, if it's not a valid image file
        continue
    # same specs as the training transform
    h, w = img.shape[:2]
    size = (int(224 * w / h), 224) if h < w else (224, int(224 * h / w))
    img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    top, left = round((size[1] - 224) / 2), round((size[0] - 224) / 2)
    img = img[top:top + 224, left:left + 224]
    blob = cv2.dnn.blobFromImage(img, 1 / 255, (224, 224), swapRB=True)

    net.setInput(blob)
    logits = net.forward().reshape(-1)
    p = np.exp(logits - logits.max())
    p /= p.sum()
    guess = LABELS[p.argmax()]
    print(f"{path.parent.name}/{path.name}: {guess} ({p.max():.0%})")
    total += 1
    correct += guess == path.parent.name[:-1]  # cats -> cat, dogs -> dog

print(f"\n{correct}/{total} correct, error rate {1 - correct / total:.0%}")
