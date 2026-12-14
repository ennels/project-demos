"""So I thought the Animals-10 dataset was just downloadable through PyTorch, but it's not.
So I downloaded it from Kaggle, unzipped it, and had to use the "raw-img" folder during training
"""
import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, random_split
from torchvision import datasets, transforms as T
from torchvision.models import ResNet18_Weights, resnet18

device = "mps" if torch.backends.mps.is_available() else "cpu"


def is_ok(path):  # skip corrupt downloads, like in the powerpoint
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


tf = T.Compose([T.Resize(224), T.CenterCrop(224), T.ToTensor()])
data = datasets.ImageFolder("raw-img", tf, is_valid_file=is_ok)
train_set, test_set = random_split(data, [0.8, 0.2], torch.Generator().manual_seed(42))
train_dl = DataLoader(train_set, batch_size=64, shuffle=True)
test_dl = DataLoader(test_set, batch_size=64)

resnet = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
# This is the 10-output layer
resnet.fc = nn.Linear(512, 10)
model = nn.Sequential(T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]), resnet)
model.to(device)
loss_fn = nn.CrossEntropyLoss()
opt = torch.optim.SGD(model.parameters(), lr=0.001, momentum=0.9)


def run(loader, train):
    model.train(train)
    n = correct = 0
    loss_sum = 0.0
    with torch.set_grad_enabled(train):
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            logits = model(x)
            loss = loss_fn(logits, y)
            if train:
                opt.zero_grad()
                loss.backward()
                opt.step()
            n += len(y)
            loss_sum += loss.item() * len(y)
            correct += (logits.argmax(1) == y).sum().item()
    return loss_sum / n, correct / n


for epoch in range(1, 4):
    loss, acc = run(train_dl, train=True)
    print(f"epoch {epoch}: train loss {loss:.3f}, accuracy {acc:.1%}")
loss, acc = run(test_dl, train=False)
print(f"test: loss {loss:.3f}, accuracy {acc:.1%}, error {1 - acc:.1%}")

torch.onnx.export(model.cpu(), torch.rand(1, 3, 224, 224), "animals10.onnx",
                  input_names=["image"], output_names=["logits"], dynamo=False)
print("wrote animals10.onnx")
