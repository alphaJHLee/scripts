"""1단계: 가구 이미지의 배경 제거 (BiRefNet).

다음 단계인 generate_promo.py 가 동일한 경로(config.BG_REMOVED_IMG)를 읽도록 통일.
"""
import torch
from PIL import Image, ImageOps
from torchvision import transforms
from transformers import AutoModelForImageSegmentation
import torch.nn.functional as F
import config


_model = None
_device = None


def _load_model():
    """모듈 import 시점이 아닌 첫 호출 시점에 모델 로드."""
    global _model, _device
    if _model is None:
        _device = "cuda" if torch.cuda.is_available() else "cpu"
        _model = AutoModelForImageSegmentation.from_pretrained(
            config.BIREFNET_MODEL_ID, trust_remote_code=True
        )
        _model.to(_device)
        _model.eval()
    return _model, _device


def remove_background(image_path, output_path):
    model, device = _load_model()

    input_size = (1024, 1024)
    transform_image = transforms.Compose([
        transforms.Resize(input_size),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    image = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    original_size = image.size
    input_tensor = transform_image(image).unsqueeze(0).to(device)

    with torch.no_grad():
        preds = model(input_tensor.half())[-1].sigmoid()
        pred = preds[0].squeeze()
        pred[pred <= 0.1] = 0

    orig_tensor = transforms.ToTensor()(image).to(device)

    pred_4d = pred.unsqueeze(0).unsqueeze(0)
    mask_resized = F.interpolate(
        pred_4d,
        size=(original_size[1], original_size[0]),
        mode="bilinear",
        align_corners=False
    ).squeeze()
    orig_tensor[:, mask_resized == 0] = 0.0

    image = transforms.ToPILImage()(orig_tensor.cpu())
    image.save(output_path, "JPEG")
    print(f"배경 제거 완료: {output_path}")


if __name__ == "__main__":
    remove_background(str(config.INPUT_FURNITURE_IMG), str(config.BG_REMOVED_IMG))
