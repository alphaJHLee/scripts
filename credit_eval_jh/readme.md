----------------------------------------------------------------
## 파일목록
----------------------------------------------------------------
#### 1. structured_data_model
- 정형데이터 모형 프로세스
- tree모델 최적화 모듈, xgboost 사용
- 신용평가 모형 생성에 사용

###### model_feature_selection.py
- tree 모형 생성 시 사용할 최적화 변수목록을 선정하는 모듈
- 통계모형의 stepwise 기반 변수선정법을 tree 모형에 적용
- 기준지표로 auc를 사용, 변경 가능

###### optuna_optimization.py
- optuna 기반 하이퍼파라미터 최적화 모듈
- iteration별 파라미터 구간의 축소기법 적용(early_stop 대용) 
- 기준지표로 auc를 사용, 변경 가능


#### 2. text_model
- 텍스트 분류모형
- 자연어 모델은 huggingface의 기성 모델 사용
- 뉴스 데이터 기반 기업의 투자 유치 유무, 금액 추출 / 공시자료 기반 default 리스크 추출 등
- 결과는 기업 신용평가 모형에 변수로 사용

###### classification_torch.py
- 기업명, 투자금액을 포함하는 질문과 뉴스기사를 입력받아 투자유무(0,1)을 판별
- 인코딩 + mlp 구조
- 자연어 인코딩은 huggingface 상용모형을 사용하되 train시 같이 튜닝
- train시 epoch별 learning_rate 커스텀 조정

###### ner_classification_pipeline.py
- ner + classification 구조의 투자유치 기업 추출 모형
- ner 모형으로 "quantity" 개체명을 추출한 뒤 이것이 실제 기업의 투자 유치 금액인지 classification으로 판별
- 투자 유무가 1인 기업의 투자금액, 기사 수를 정형데이터로 가공하여 타 모형에 사용

###### gemini_agent.py
- 상용 llm api를 사용하기 위한 모듈
- 자체생성 모형의 결과와의 비교를 위해 주로 사용
- 대용량 기준 gemini flash 3.1 lite의 성능(특히 가성비)가 가장 좋아 사용

###### tree_classification.py
- 모델 train 시 인코딩 모델의 fine tuning 성능을 확인하기 위해 중간에 사용
- 추후 인코딩 모형의 고정 후 분류 모형의 업데이트를 위해 사용
- xgboost의 모형 생성 속도가 빨라 train시 실무에서 사용

