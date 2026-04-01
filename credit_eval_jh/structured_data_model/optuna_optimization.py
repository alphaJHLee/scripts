import optuna
import pandas as pd
import warnings
warnings.filterwarnings(action = 'ignore')
from datetime import datetime
import numpy as np
import time
from xgboost import XGBClassifier
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV
from sklearn.preprocessing import MinMaxScaler, OrdinalEncoder, OneHotEncoder
import category_encoders as ce
from sklearn.model_selection import train_test_split, KFold, StratifiedKFold, StratifiedShuffleSplit
from sklearn.metrics import confusion_matrix, accuracy_score, precision_score, recall_score, f1_score, roc_auc_score

"""
optuna 기반 파라미터 최적화 클래스
XGBOOST 모델을 기반으로 작성
 X_train,X_test,y_train,y_test, param_range:dict
최초 정의시 필요한 파라미터
1. X_train : pd.DataFrame 
    train 데이터셋의 변수목록
    반드시 인코딩 후 바로 model.fit을 적용할 수 있게 가공 후 입력

2. X_test : pd.DataFrame
    test 데이터셋의 변수 목록
    변수 소거 후 모형의 AR을 계산하기 위한 데이터셋으로 구성(보통 valid 데이터셋)
    train 데이터셋과 같은 구조의 데이터셋을 사용
    
3. y_train : list or pd.Series(listlike)
    train 데이터셋의 타겟 변수
    0/1 이진 정수로 변환한 후 사용
   
4. y_test
    test 데이터셋의 타겟 변수
    변수 소거 후 모형의 AR을 계산하기 위한 데이터셋으로 구성(보통 valid 데이터셋)
    0/1 이진 정수로 변환한 후 사용

5. param_range
    xgboost에서 최적화하고자 하는 파라미터정보와 범위를 입력
    optuna 최적화를 위한 파라미터 별 type과 탐색구간 범위를 입력한다.

    자료 구조
    {
      ":param_name": string #파라미터명(n_estimators, max_depth 등등) 
        {
          "min": number, #범위 최솟값, type 파라미터에 따라 int, float를 결정
          "max": number, #범위 최댓값, type 파라미터에 따라 int, float를 결정
          "type": string, # 'int' or 'float' 입력
          "log_tf": bool # 범위 내 탐색 시 logscale 적용 여부, float변수에 한해 입력
        }
    }
    ex)
    param_range = {
                   'n_estimators': {'min': 500, 'max': 1500, 'type': 'int'},
                   'learnig_rate': {'min': 0.001, 'max': 0.3, 'type': 'float', 'log_tf': True},
                   'max_depth': {'min': 4, 'max': 12, 'type': 'int'},
                   'min_child_weight': {'min': 1, 'max': 15, 'type': 'int'},
                   'reg_lambda': {'min': 1, 'max': 10, 'type': 'float'},
                   'reg_alpha': {'min': 0, 'max': 10, 'type': 'float'},
                       }
    인스턴스 생성 시 파라미터별로 입력받은 값을 이용해 optuna.distribution 객체를 생성한다. 
    xgboost 문서에서 원하는 파라미터를 위와 같은 형식으로 추가로 입력하면 된다.

##########################################################################
인스턴스 생성 시 기본 속성
1. best_param : dict 
    최적화 후 최대 성능의 파라미터 dict 
    기본값은 None이며 optimize_optuna 실행 후 최적화 파라미터가 저장된다. 

2. search_space : dict
    입력한 param_range를 optuna.distribution 객체로 변환한 dictionary

"""
class pulse_optuna:
    def __init__(self, X_train,X_test,y_train,y_test, param_range:dict):
        self.X_train = X_train
        self.X_test = X_test
        self.y_train = y_train
        self.y_test = y_test
        self.param_range = param_range
        self.best_params = None

        self.search_space = {}
        # param_range에서 입력한 값으로 optuna.distrubution 객체를 생성
        # 생성된 distribution 객체로 optuna 최적화를 진행한다.
        for key,value in param_range.items():
            if value['type'] == 'float':
                if 'log_tf' not in value.keys():
                    value['log_tf'] = False
                self.search_space[key] = optuna.distributions.FloatDistribution(value['min'], value['max'],log = value['log_tf'])
            elif value['type'] == 'int':
                self.search_space[key] = optuna.distributions.IntDistribution(value['min'], value['max'])


    """
    update_search_space : 설정한 파라미터 탐색구간을 축소하는 함수
    실행 시 클래스 내에 정의된 best_param 기준으로 범위를 줄인다.
    
    1. best_params : dict
        범위 축소를 위한 parameter 기준값 모음
    2. narrowing_coef : float
        구간 축소 계수, 기본값은 0.4
    
    ex) 초기 구간 [0,10], best_param = 3 일 경우 narrowing_coef = 0.4 입력
        축소 후 구간 = [max(0, 3-(10-0)/2 * 0.4), min(10, 3+(10-0)/2 * 0.4)]
                 = [1, 5] 
    
    """
    def update_search_space(self, best_params, narrowing_coef:float = 0.4):
        #파라미터별 구간 일괄 축소
        for param_name, best_value in best_params.items():
            # 1.type = float인 파라미터
            if isinstance(self.search_space[param_name], optuna.distributions.FloatDistribution):
                dist = self.search_space[param_name]
                range_width = dist.high - dist.low
                center = best_value
                self.search_space[param_name] = optuna.distributions.FloatDistribution(
                    max(dist.low, center - range_width * narrowing_coef / 2),
                    min(dist.high, center + range_width * narrowing_coef / 2),
                    log=dist.log,
                )
            # 2.type = int인 파라미터
            elif isinstance(self.search_space[param_name], optuna.distributions.IntDistribution):
                dist = self.search_space[param_name]
                range_width = dist.high - dist.low
                center = best_value
                self.search_space[param_name] = optuna.distributions.IntDistribution(
                    max(dist.low, int(center - (range_width * narrowing_coef / 2))),
                    min(dist.high, int(center + (range_width * narrowing_coef / 2)) + 1),
                )

    """
    optimazation_optuna : 선언한 인스턴스 객체 정보로 optuna 최적화를 수행
    시행횟수 입력 후 init단계에서 정의한 train/test 데이터셋으로 optuna 최적화를 수행한다.
    1. narrowing : bool
        True 시 입력하는 "patience" 조건에 따라 탐색구간 축소 진행
        False 시 구간 축소 없이 끝까지 진행

    2. patience : int
        범위 축소 적용을 위한 early stop 조건
        patience 횟수 동안 시행 시 성능 상승이 없다면 구간 축소를 진행
        
    3. iteration : int
        총 시행 횟수
        patience와 관계 없이 해당 값 시행시 종료
    
    4. initial_trial_params : dict
        optuna 최초 실행시 적용할 파라미터 값
        입력할 경우 해당 파라미터로 최초 실행 후 모형성능 계산
        입력하지 않을 경우 param_range 구간 내 random select로 파라미터 생성 후 실행
        ex) {'n_estimators' : 1000, 'max_depth' : 7, 'learning_rate' : 0.01, 'reg_alpha' : 3}
    
    5. gpu_tf : bool
        모형 연산 시 gpu 사용여부
        True 입력 시 환경 내 gpu로 연산
        False 입력 시 cpu로 연산
        가능하면 gpu가 있는 환경에서 gpu_tf = True로 입력 후 실행할 것
        (속도 차이 심각)
    """
    def optimize_optuna(self, patience:int, iteration:int, narrowing = True, initial_trial_params:dict = None, gpu_tf = False):

        #train / test 데이터셋 : 인스턴스 생성 시 입력한 데이터셋 이용
        X_train, X_test, y_train, y_test = self.X_train,self.X_test,self.y_train,self.y_test

        #optuna 목적함수 정의
        def objective(trial):
            #인스턴스 내 정의된 search_space로 parameter 설정
            params = {
                key: trial._suggest(name=key, distribution=dist)
                for key, dist in self.search_space.items()
            }
            #gpu 사용시 tree_method = gpu_hist로 전환
            if gpu_tf == True:
                model = XGBClassifier(
                    **params,
                    use_label_encoder=False,
                    random_state=43,
                    gpu_id = 1,
                    tree_method = 'gpu_hist'
                )
            else:
                model = XGBClassifier(
                    **params,
                    use_label_encoder=False,
                    random_state=43,
                )
            #train데이터셋으로 model.fit
            model.fit(X_train, y_train)
            #test데이터셋으로 평가
            y_pred = model.predict_proba(X_test)[:, 1]
            #최적화 기준성능은 AR(AUC기반), 다른 지표로 변경 원할시 코드 수정할 것
            return 2 * roc_auc_score(y_test, y_pred) -1

        study = optuna.create_study(direction="maximize")
        #초기 파라미터 입력시 해당값으로 초기시행
        if initial_trial_params is not None:
            study.enqueue_trial(initial_trial_params)


        if narrowing == False:
            patience = iteration+1

        #best_iteration 초기화
        best_iteration = 0
        #총시행횟수(iteration) 만큼 시행
        for trial_number in range(iteration):
            #위에서 정의한 optuna목적함수 최적화
            study.optimize(objective, n_trials=1)

            # 성능 상승 유무 확인 -> 성능 상승 시 최적화 시행값(best_iteration) 변경
            if study.best_trial.number > best_iteration:
                best_iteration = study.best_trial.number
            # 최대 성능 발견 후 patience동안 성능상승 x -> 구간 축소
            elif trial_number - best_iteration >= patience:
                # Narrow the search space
                self.update_search_space(study.best_trial.params)
                best_iteration = trial_number  # Reset the patience counter

        # 결과 출력
        print("Best parameters:", study.best_trial.params)
        print("Best ROC AUC score:", study.best_value)
        #최종 best_params 바인딩
        self.best_params = study.best_trial.params


######################################################################################################################
if __name__ == "__main__":
    print("pulse_optuna")
