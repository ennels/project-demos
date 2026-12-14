# Transfer Learning to ONNX: Animals-10

AICC 250 · Computer Vision · Fall 2026

Trains an image classifier in PyTorch, exports it to ONNX, and runs the ONNX file in OpenCV 5 with no PyTorch at prediction time.

## Approach

1. **Data** — The Animals-10 dataset from Kaggle: photos of 10 animals, one folder per class. A fixed 80/20 train/test split (seed 42). Each image is resized and center-cropped to 224×224.
2. **Model** — ResNet-18 with ImageNet weights. The last layer is replaced with a new 10-output layer. Training runs for 3 epochs with SGD (learning rate 0.001, momentum 0.9, batch size 64).
3. **Export** — `train_export.py` writes `animals10.onnx`. The ImageNet normalization is part of the exported model, so the ONNX file takes plain RGB values from 0 to 1.
4. **Predict in OpenCV** — `opencv_predict.py` loads the file with `cv2.dnn.readNetFromONNX`. It repeats the same resize and center crop, builds the input with `blobFromImage`, and turns the output into probabilities.

## Results

| Epoch | Train loss | Train accuracy |
|---|---|---|
| 1 | 0.400 | 89.3% |
| 2 | 0.124 | 96.9% |
| 3 | 0.082 | 97.9% |

On the held-out 20%: loss 0.108, accuracy 96.9%, error 3.1%.

In OpenCV, the model labeled 16 of 16 cat and dog photos correctly. Those 8 cat photos and 8 dog photos came from the web, not from the dataset.

![Final run: 16 of 16 correct](terminal_run2.jpg)

## The 0/16 run

My first run got 0 of 16. Every cat came back as "horse" and every dog as "chicken", with 94% to 100% confidence.

The confidence values were the same as in the correct run. So the model was right and my label list was wrong. The model's outputs follow the alphabetical order of the dataset folder names, and my list was in a different order. With the list in the correct order, the same ONNX file gets 16 of 16.

![First run: 0 of 16 correct](terminal_run1.jpg)

## Run

```
pip install -r requirements.txt
python train_export.py
python opencv_predict.py
```

Before you run it:

- Download Animals-10 from Kaggle and put its `raw-img` folder next to the scripts. The folder names in the download are Italian. The `LABELS` list in `opencv_predict.py` assumes the 10 folders have the English names, so rename them first.
- Put test photos in two folders, `cats/` and `dogs/`.

With uv: `uv run train_export.py`, then `uv run opencv_predict.py`.

The dataset, the ONNX file (about 45 MB), and the test photos are not in the repo.

## Stack

Python, PyTorch, torchvision, ONNX, OpenCV 5 (DNN module)
