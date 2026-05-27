"""공통 설정: 환경변수 기반 API 키, 경로, 모델명.

API 키는 프로젝트 루트의 `.env` 파일 또는 셸 환경변수에서 로드합니다.
`.env.example` 을 참고해 `.env` 를 생성하세요. (`.env` 는 .gitignore 처리됨)
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass  # python-dotenv 미설치 시 셸 환경변수만 사용


GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
REPLICATE_API_TOKEN = os.environ.get("REPLICATE_API_TOKEN")


def require_keys():
    missing = []
    if not GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not REPLICATE_API_TOKEN:
        missing.append("REPLICATE_API_TOKEN")
    if missing:
        raise RuntimeError(
            f"환경변수 미설정: {', '.join(missing)}. "
            "PowerShell에서 $env:KEY_NAME = 'value' 로 설정 후 다시 실행하세요."
        )


# ---- 경로 ---------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent

# 학습용 페어 데이터 (원본 가구 사진 + 동일 인덱스의 포스터)
PICTURE_PROCESSED_DIR = PROJECT_ROOT / "picture_processed"
PICTURE_POSTER_DIR = PROJECT_ROOT / "picture_fol"

# 페어 분석 JSON 저장 경로 + 임베딩 인덱스
PICTURE_DESC_DIR = PROJECT_ROOT / "picture_desc"
EMBEDDING_PARQUET = PROJECT_ROOT / "embedding_frame.parquet"

# 최종 생성 이미지
GENERATED_IMG = PROJECT_ROOT / "generated.png"


# ---- 모델 ---------------------------------------------------------------
BIREFNET_MODEL_ID = "ZhengPeng7/BiRefNet"

# 주의: 아래 모델명은 원본 prompt_setting.py 그대로입니다.
# 실제 호출 시 404가 나면 다음으로 교체하세요:
#   GEMINI_VISION_MODEL = "gemini-2.5-flash"
#   GEMINI_EMBED_MODEL  = "gemini-embedding-001"
#   OPENAI_IMAGE_MODEL  = "gpt-image-1"
GEMINI_VISION_MODEL = "gemini-3.1-flash-lite"
GEMINI_EMBED_MODEL = "gemini-embedding-2"
EMBED_DIM = 1536

OPENAI_IMAGE_MODEL = "gpt-image-1"
OPENAI_IMAGE_SIZE = "1024x1024"
OPENAI_IMAGE_QUALITY = "high"

GEMINI_IMAGE_MODEL = "gemini-3.1-flash-image-preview"

REPLICATE_IMAGE_MODEL = "black-forest-labs/flux-2-pro"


INSTAGRAM_CONFIG = 'instagram',"1024x1536"
PLATFORM_CONFIG = 'platform',"1024x1024"