from __future__ import annotations

import cv2
import torch
import torch.nn.functional as F
import torchvision.models as models
import torchvision.transforms as transforms
from PIL import Image
from ultralytics import YOLO


class JetbotAI:
    """Shared image preprocessing for JetBot models."""

    def __init__(self):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.transform = transforms.Compose(
            [
                transforms.ToTensor(),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ]
        )

    def preprocess(self, frame):
        image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width = image.shape[:2]
        start_y = int(height * 0.2)
        cropped = image[start_y:height, 0:width]
        resized = cv2.resize(cropped, (224, 224))
        image_pil = Image.fromarray(resized)
        return self.transform(image_pil).unsqueeze(0).to(self.device)


class RoadFollowingAI(JetbotAI):
    def __init__(self, model_path="best_steering_model_xy.pth"):
        super().__init__()
        self.model = models.resnet18(weights=None)
        self.model.fc = torch.nn.Linear(512, 2)
        self.model.load_state_dict(torch.load(model_path, map_location=self.device))
        self.model = self.model.to(self.device).eval()

    def predict(self, frame):
        tensor = self.preprocess(frame)
        with torch.no_grad():
            output = self.model(tensor)
        values = output.detach().cpu().numpy().flatten()
        return float(values[0]), float(values[1])


class CollisionAvoidanceAI(JetbotAI):
    def __init__(self, model_path="best_model_collision.pth"):
        super().__init__()
        self.model = models.alexnet(weights=None)
        self.model.classifier[6] = torch.nn.Linear(self.model.classifier[6].in_features, 6)
        self.model.load_state_dict(torch.load(model_path, map_location=self.device))
        self.model = self.model.to(self.device).eval()

    def predict(self, frame):
        tensor = self.preprocess(frame)
        with torch.no_grad():
            output = self.model(tensor)
        probs = F.softmax(output, dim=1).detach().cpu().numpy().flatten()
        return {f"class_{index}": float(value) for index, value in enumerate(probs)}


class ObjectDetectionAI(JetbotAI):
    def __init__(self, model_path="yolov8n.pt"):
        super().__init__()
        self.model = YOLO(model_path)
        self.model.to(self.device)

    def predict(self, frame, conf=0.5):
        results = self.model.predict(source=frame, conf=conf, verbose=False)
        return results[0]

