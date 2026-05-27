"""일회성 사전 작업: 학습용 페어로 컨셉 JSON + 임베딩 인덱스 구축.

PICTURE_PROCESSED_DIR (원본 가구) + PICTURE_POSTER_DIR (포스터)
    -> PICTURE_DESC_DIR/*.json
    -> EMBEDDING_PARQUET
"""
import os
import re

import pandas as pd
from PIL import Image
from google import genai
from google.genai import types

import config


CONCEPT_PROMPT_PAIR = """당신은 가구 브랜드의 비주얼 콘텐츠 디렉터입니다. 당신에게 두가지 이미지 파일을 제공합니다.
1. original_img : 가구 원본 사진, 배경은 검은색으로 보임
2. poster : 해당 가구의 인테리어 홍보 사진.

먼저 original_img에서 제공하는 가구의 속성을 분석하고 제공받은 original_img를 이용해 poster 사진의 속성을 분석해야합니다.
포스터의 속성은 다음과 같습니다.

분석내용
# 가구 속성
- 종류 : 가구의 종류
- 색상 : 가구의 색상, 톤
- 재질 : 가구의 재질
- 크기 : 가구의 예상 크기, 가로(cm) X 세로(cm) X 높이(cm)로 표현
- 디자인 : 가구의 디자인, 다양한 관점으로 50자 이내로 서술
- 분위기 : 가구를 설치했을 때 받을 수 있는 분위기, 50자 이내로 서술

# poster 분석내용
- 공간 설정: 방, 거실, 주방 등 배경 위치
- 스타일: 인테리어의 스타일, 여러개 제안
- 색상 팔레트: 사진의 주요 색상 팔레트, 여러개 제안 가능
- 조명: 사진 촬영 조명 방식, 최대 2개까지만 제안 가능
- 분위기: 30자 이내로 간략하게 요약
- 보조 소품: 원본 가구를 돋보이는 포스터의 배경 소품, 상세하게 작성, 최대 5개까지
- 인물 구성: 인물이 있다면 해당 인물의 성별, 나이, 외모, 행동을 묘사, 없다면 "없음" 입력
- 구도: 포스터 내 원본 가구의 배치 및 구도
    1. 가구의 프레임
    2. 가구를 바라보는 각도
    3. 가구 배치 각도
    4. 기타 사진 구도
    이를 묶어 50자 이내의 하나의 줄글로 제안
- 카메라 설정: 추론되는 카메라 설정을 설명
- 사진 컨셉 : 위의 추론내용을 정리해 사진컨셉을 한줄로 정리
    사진 컨셉 예시  :  화이트&우드 컨셉의 따뜻한 느낌의 주방
                    미드센츄리 인테리어 포인트가 있는 모던한 거실
                    북유럽풍의 이국적인 스타일

다음 JSON 스키마로만 응답하세요. 다른 설명 텍스트는 출력하지 마세요.

```json
{
  "furniture_attr": {
    "종류": "가구의 종류",
    "색상": "가구의 색상,톤. 조화를 20자 이내로",
    "재질": "가구의 재질",
    "크기" : "가구의 예상 크기"
    "디자인": "가구의 디자인, 다양한 관점으로 50자 이내로 서술",
    "분위기": "가구를 설치했을 때 받을 수 있는 분위기, 50자 이내로 서술"
  },
  "poster": {
    "공간 설정": "방, 거실, 주방 등 배경 위치",
    "스타일": "인테리어의 스타일, 여러개 제안",
    "색상 팔레트": "사진의 주요 색상 팔레트, 여러개 제안 가능",
    "조명": "사진 촬영 조명 방식, 최대 2개까지만 제안 가능",
    "분위기": "30자 이내로 간략하게 요약",
    "보조 소품": "원본 가구를 돋보이는 포스터의 배경 소품, 상세하게 작성, 최대 5개까지",
    "인물 구성": "인물이 있다면 해당 인물의 성별, 나이, 외모, 행동을 묘사, 없다면 \\"없음\\" 입력",
    "구도": "포스터 내 원본 가구의 배치 및 구도",
    "카메라 설정": "추론되는 카메라 설정을 설명",
    "사진 컨셉": "한줄로 정리된 사진 컨셉"
  }
}
```
"""


# def _client():
#     return genai.Client(api_key=config.GEMINI_API_KEY)
client = genai.Client(api_key=config.GEMINI_API_KEY)

def analyze_pair(original_img_path, poster_img_path, store_nm):
    """원본+포스터 페어를 분석해 picture_desc/{store_nm}.json 으로 저장."""
    img1 = Image.open(original_img_path)
    img2 = Image.open(poster_img_path)

    response = client.models.generate_content(
        model=config.GEMINI_VISION_MODEL,
        contents=[CONCEPT_PROMPT_PAIR, img1, img2],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.3,
        ),
    )
    json_string = response.text

    out_path = config.PICTURE_DESC_DIR / f"{store_nm}.json"
    out_path.write_text(json_string, encoding="utf-8")
    print(f"분석 완료: {out_path.name}")
    return json_string


def get_embeddings(text_lst):
    response = client.models.embed_content(
        model=config.GEMINI_EMBED_MODEL,
        contents=text_lst,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=config.EMBED_DIM,
        ),
    )
    return response.embeddings


def build_descriptions():
    """picture_processed/* 를 순회하며 페어 분석 JSON 생성."""
    config.PICTURE_DESC_DIR.mkdir(parents=True, exist_ok=True)
    for filenm in os.listdir(config.PICTURE_PROCESSED_DIR):
        store_nm = re.split(r"\.", filenm)[0]
        original = config.PICTURE_PROCESSED_DIR / filenm
        poster = config.PICTURE_POSTER_DIR / filenm
        if not poster.exists():
            print(f"포스터 없음, 건너뜀: {filenm}")
            continue
        analyze_pair(str(original), str(poster), store_nm)


def build_embedding_index():
    """picture_desc/*.json 을 임베딩해 parquet 으로 저장."""
    t_dict = {}
    for filenm in sorted(os.listdir(config.PICTURE_DESC_DIR)):
        with open(config.PICTURE_DESC_DIR / filenm, "r", encoding="utf-8") as f:
            t_dict[filenm] = get_embeddings([f.read()])[0].values

    embedding_fr = pd.DataFrame(list(t_dict.values()))
    embedding_fr.columns = embedding_fr.columns.astype(str)
    embedding_fr.index = list(t_dict.keys())
    embedding_fr.to_parquet(config.EMBEDDING_PARQUET, engine="fastparquet")
    print(f"임베딩 인덱스 저장 완료: {config.EMBEDDING_PARQUET}")


if __name__ == "__main__":
    config.require_keys()
    build_descriptions()
    build_embedding_index()
