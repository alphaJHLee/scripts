import base64
import json
import os

import pandas as pd
import replicate
from PIL import Image
from google import genai
from google.genai import types
from openai import OpenAI

import config

os.environ["REPLICATE_API_TOKEN"] = config.REPLICATE_API_TOKEN


SINGLE_PROMPT = """당신은 가구 브랜드의 비주얼 콘텐츠 디렉터입니다. 가구를 홍보하기 위한 인테리어 사진을 생성해야합니다.
당신에게 배경을 제거한 원본 이미지파일을 제공합니다.

먼저 original_img에서 제공하는 가구의 속성을 분석하고 제공받은 original_img를 이용해 홍보용 사진을 그리기 위한 구도를 추천하세요.
추론할 내용은 다음과 같습니다.

분석내용
# 가구 속성
- 종류 : 가구의 종류
- 색상 : 가구의 색상, 톤
- 재질 : 가구의 재질
- 크기 : 가구의 예상 크기, 가로(cm) X 세로(cm) X 높이(cm)로 표현
- 디자인 : 가구의 디자인, 다양한 관점으로 50자 이내로 서술
- 분위기 : 가구를 설치했을 때 받을 수 있는 분위기, 50자 이내로 서술

# poster 분석내용 : 홍보용 사진 구도 추천 내용
- 공간 설정: 방, 거실, 주방 등 배경 위치
- 스타일: 인테리어의 스타일, 여러개 제안
- 색상 팔레트: 사진의 주요 색상 팔레트, 여러개 제안 가능
- 조명: 사진 촬영 조명 방식, 최대 2개까지만 제안 가능
- 분위기: 30자 이내로 간략하게 요약
- 보조 소품: 원본 가구를 돋보이는 포스터의 배경 소품, 상세하게 작성, 최대 5개까지
- 인물 구성: 인물이 있다면 해당 인물의 성별, 나이, 외모, 행동을 묘사, 없다면 "없음" 입력
- 구도: 포스터 내 원본 가구의 배치 및 구도
- 카메라 설정: 추론되는 카메라 설정을 설명
- 사진 컨셉 : 위의 추론내용을 정리해 사진컨셉을 한줄로 정리
    사진 컨셉 예시  :  화이트&우드 컨셉의 따뜻한 느낌의 주방
                    미드센츄리 인테리어 포인트가 있는 모던한 거실
                    북유럽풍의 이국적인 스타일

다음 JSON 스키마로만 응답하세요. 다른 설명 텍스트는 출력하지 마세요.

```json
{
  "furniture_attr": {
    "종류": "...", "색상": "...", "재질": "...","크기": "...", "디자인": "...", "분위기": "..."
  },
  "poster": {
    "공간 설정": "...", "스타일": "...", "색상 팔레트": "...", "조명": "...",
    "분위기": "...", "보조 소품": "...", "인물 구성": "...", 
    "구도": "...", "카메라 설정": "...", "사진 컨셉": "..."
  }
}
```
"""

IMG_GEN_PROMPT_TEMPLATE = """
[주의 사항]
- 디자인 변경 금지: 가구의 모양, 재료, 색상, 비율, 구조가 절대 바뀌어서는 안됩니다.
- 제품 일치성: 결과물에 등장하는 가구는 반드시 원본 이미지와 동일한 제품이어야 합니다.
- 실제 DSLR로 촬영한 듯한 조명을 사용하고, 창문에서 들어오는 부드러운 자연광, 미세한 센서 노이즈, 사실적인 그림자, 약간 불균형한 노출, 현실적인 재질 디테일을 표현하세요.
- CGI 같은 느낌은 피하고, 완벽한 대칭 구도는 피하며, 지나치게 매끄러운 표면이나 인공적인 렌더링 느낌도 피하세요.
- 장면 전체는 실제 사람이 생활하는 공간처럼 자연스럽고, 가구 브랜드 카탈로그용으로 실제 촬영한 사진처럼 보여야 합니다.
{concept_json}

[CRITICAL REGULATION / DO NOT INCLUDE]: "
    "NO cg, NO 3d, NO render, NO plastic, NO fake texture, NO bad anatomy, NO blurry, "
    "NO over-saturated colors, NO poorly drawn furniture. "
"""

shortform_system_prompt = """ 
비주얼 AI(Midjourney, Runway, Luma, Pika 등) 및 숏폼 영상 제작 AI를 위한 가구 홍보용 프롬프트 생성 전문가로 동작해라. 
사용자가 가구 속성('furniture_attr')과 이미지 생성 가이드('poster')가 담긴 JSON 데이터를 제공하면, 다음 규칙에 따라 숏폼 AI 프롬프트를 자동 생성하라.

[필수 요구사항]
1. 반드시 '한국인이 가구를 실제로 사용하는 자연스러운 장면(Action)'이 포함되어야 한다.
2. 텍스트-영상 생성 AI는 영어 프롬프트 인식률이 가장 높으므로, 프롬프트는 완벽한 비주얼 영어(English)로 작성한다.
3. 가구의 기능 및 디테일을 중점적으로 파악하고 작성하라.

[출력 양식]
출력은 반드시 아래 json 구조로만 답변하라.

```json
{
  "concept_explain": 가구의 기능이나 디자인 디테일을 보여주는 인물의 행동을 1줄 설명, 영어(English)로 작성
  "ai_prompt": 비주얼 AI에 입력할 프롬프트를 영어(English)로 작성
  "motion" 가구의 특성을 살릴 수 있는 모션 수치 제안 
}
```

"""


gemini_client = genai.Client(api_key=config.GEMINI_API_KEY)
openai_client = OpenAI(api_key=config.OPENAI_API_KEY)


def analyze_single(img_path):
    """배경 제거된 이미지 한 장을 분석해 furniture_attr + poster 추천 JSON 반환."""
    img1 = Image.open(img_path)
    response = gemini_client.models.generate_content(
        model=config.GEMINI_VISION_MODEL,
        contents=[SINGLE_PROMPT, img1],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.7,
        ),
    )
    return json.loads(response.text)



def shortform_prompt(concept_json):
    """배경 제거된 이미지 한 장을 분석해 furniture_attr + poster 추천 JSON 반환."""
    response = gemini_client.models.generate_content(
        model=config.GEMINI_VISION_MODEL,
        contents=concept_json,
        config=types.GenerateContentConfig(
            system_instruction=shortform_system_prompt,
            response_mime_type="application/json",
            temperature=0.7,
        ),
    )
    return response.text



def _embed(text):
    response = gemini_client.models.embed_content(
        model=config.GEMINI_EMBED_MODEL,
        contents=[text],
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=config.EMBED_DIM,
        ),
    )
    return response.embeddings[0].values


def find_best_match(single_json):
    """furniture_attr 임베딩으로 가장 비슷한 페어 검색.

    Returns:
        (matched_json_name, matched_poster_path)
        matched_json_name: 'picture_desc/' 안의 파일명 (예: '19.json')
        matched_poster_path: 'picture_fol/' 안의 실제 포스터 파일 경로
    """
    if not config.EMBEDDING_PARQUET.exists():
        raise FileNotFoundError(
            f"임베딩 인덱스 없음: {config.EMBEDDING_PARQUET}. "
            "먼저 'python build_db.py' 를 실행하세요."
        )

    furniture_text = json.dumps(
        single_json["furniture_attr"], indent=2, ensure_ascii=False
    )
    query_vec = _embed(furniture_text)

    embedding_fr = pd.read_parquet(config.EMBEDDING_PARQUET)
    scores = (embedding_fr * query_vec).sum(axis=1)
    matched_json_name = scores.sort_values(ascending=False).index[0]

    stem = matched_json_name.rsplit(".", 1)[0]
    candidates = list(config.PICTURE_POSTER_DIR.glob(f"{stem}.*"))
    if not candidates:
        raise FileNotFoundError(
            f"매칭 포스터 파일을 찾을 수 없습니다: {config.PICTURE_POSTER_DIR}/{stem}.*"
        )
    return matched_json_name, candidates[0]


def build_final_concept(single_json, matched_json_name):
    """매칭된 페어의 poster 컨셉에 새 가구의 furniture_attr 덮어쓰기."""
    matched_path = config.PICTURE_DESC_DIR / matched_json_name
    with open(matched_path, "r", encoding="utf-8") as f:
        concept = json.load(f)
    concept["furniture_attr"] = single_json["furniture_attr"]
    return concept


def create_img(original_img_path, ref_img_path, concept_dict, output_path, size=config.OPENAI_IMAGE_SIZE, additional_tf=False):
    """Replicate black-forest-labs/flux-2-pro 로 최종 홍보 이미지 생성."""
    prompt = IMG_GEN_PROMPT_TEMPLATE.format(
        concept_json=json.dumps(concept_dict, indent=2, ensure_ascii=False)
    )

    print(prompt)

    w, h = (int(x) for x in size.lower().split("x"))
    if w > h:
        aspect_ratio = "3:2"
    elif h > w:
        aspect_ratio = "4:5"
    else:
        aspect_ratio = "1:1"

    with open(original_img_path, "rb") as img_file:
        output = replicate.run(
            config.REPLICATE_IMAGE_MODEL,
            input={
                "prompt": prompt,
                "input_images": [img_file],
                "aspect_ratio": aspect_ratio,
                "output_format": "png",
            },
        )

    if isinstance(output, list):
        output = output[0]

    if hasattr(output, "read"):
        image_bytes = output.read()
    else:
        import urllib.request
        with urllib.request.urlopen(str(output)) as resp:
            image_bytes = resp.read()

    with open(output_path, "wb") as f:
        f.write(image_bytes)
    print(f"생성 완료: {output_path}")


def generate(image_pr_path, save_file_name):
    """전체 단계 실행. 배경 제거된 이미지 -> 최종 홍보 이미지."""
    print("[1/4] 배경 제거 이미지 분석 중...")
    concept_original = analyze_single(str(image_pr_path))

    print("[2/4] 유사 포스터 검색 중...")
    matched_name, matched_poster = find_best_match(concept_original)
    print(f"      매칭: {matched_name} -> {matched_poster.name}")

    print("[3/4] 최종 컨셉 구성 중...")
    concept_similar = build_final_concept(concept_original, matched_name)

    print("[4/4] 이미지 생성 중...")

    for i,concept in enumerate([concept_original,concept_similar]):
        for cfg in [config.INSTAGRAM_CONFIG, config.PLATFORM_CONFIG]:
            if cfg[0] == 'instagram':
                additional_tf = True
                with open(f'shortform_prompt_{i}','w') as f:
                    f.write(shortform_prompt(json.dumps(concept, indent=2, ensure_ascii=False)))

            else:
                additional_tf = False
            create_img(
                str(image_pr_path),
                str(matched_poster),
                concept,
                '_'.join([save_file_name, cfg[0], str(i)]) + '.png',
                size = cfg[1],
                additional_tf = additional_tf,
                )



if __name__ == "__main__":
    config.require_keys()
    generate('배경제거_new.jpg', 'generated_rep')
