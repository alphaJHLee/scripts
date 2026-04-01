import warnings
warnings.filterwarnings(action='ignore')
import re
from xgboost import XGBClassifier
import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler
from sklearn.preprocessing import OrdinalEncoder
import category_encoders as ce
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score



def edit_feature_df(df, cat_groupby = True):
    """ feature_importance의 누적합을 보기 위한 함수 """

    """ cat_groupby = True인 경우 : 
        category 변수들의 경우 인코딩 변수의 feature_importance를 합한다 """
    if cat_groupby:
        df['feature_name'] = df['feature_name'].map(lambda x: re.sub('_\d+', '', x))
        df = df.groupby('feature_name', as_index=False)['feature_importance'].sum().sort_values('feature_importance',
                                                                                                    ascending=False)
    #누적합 백분위 계산
    df['feature_imp_cumsum'] = df.feature_importance.cumsum().round(4)
    df.feature_imp_cumsum = df.feature_imp_cumsum / df.feature_importance.sum() * 100
    df['feature_imp_cumsum'] = df.feature_imp_cumsum.round(4)
    return df


"""
train_model : 
feature_importance 기준 중요성이 낮은 변수의 제거를 통한 변수 최적화 함수
feature_importance 기준은 total_gain, 다른 지표로 변경 원할 시 코드 수정 필요


INPUT_PARAMETER

1. model 
    모형객체(여기선 XGBClassifier 전용객체)
    필요한 하이퍼파라미터를 미리 선언한 모형을 입력
    ex) model = XGBClassifier(n_estimation = 100,learnig_rate = 0.2, random_state = 43)
        train_model(model, **arg, **kwarg)

2. X_train : pd.DataFrame
    train 데이터셋의 변수목록
    반드시 인코딩 후 바로 model.fit을 적용할 수 있게 가공 후 입력
   
3. X_test : pd.DataFrame
    test 데이터셋의 변수 목록
    변수 소거 후 모형의 AR을 계산하기 위한 데이터셋으로 구성(보통 valid 데이터셋)
    train 데이터셋과 같은 구조의 데이터셋을 사용
    
4. y_train : list or pd.Series(listlike)
    train 데이터셋의 타겟 변수
    0/1 이진 정수로 변환한 후 사용
   
5. y_test
    test 데이터셋의 타겟 변수
    변수 소거 후 모형의 AR을 계산하기 위한 데이터셋으로 구성(보통 valid 데이터셋)
    0/1 이진 정수로 변환한 후 사용

6. ar_thold : float(0,1)
    테스트 데이터셋 기준 AR성능지표의 earlystop 조건
    AR성능지표의 하락폭이 해당값 이상일 경우 변수소거 중단
    보통은 최대한 다 변수소거를 해본 후 최적의 변수개수/조합을 확인하므로 0.5 이상으로 넉넉히 잡고 돌린다.
    
7. importance_ratio : float(0,100)
    feature_importance 누적합 기준 변수소거 조건
    feature_importance 누적합 조건이 입력값 이상일 경우 변수 소거
    ex) importance_ratio = 97 입력 시
    ->매 단계 feature_importance_cumsum >= 97인 변수를 제거
     
8. max_var_cnt : int 
    변수 개수 기준 earlystop 조건
    소거 후 변수개수가 해당값 이하로 떨어질 경우 변수소거 중단
    

RETURN : 
1. cloned_model
    최종 변수 소거 후 모형
    model.fit이 완료된 모형으로 바로 predict 적용 가능

2. return_lst : list
    step별 변수목록(list)와 테스트 데이터셋 AR지표를 반환
    변수 소거 단계별 AR지표의 변화를 보고 변수를 선정하기 위해 반환

"""
def train_model(model, X_train, X_test, y_train, y_test, ar_thold=0.004, importance_ratio=95, max_var_cnt=90):
    return_lst = [] # step별 결과지표 리스트 정의
    
    fdf, col_lst_t = pd.DataFrame([]), []

    original_Xtrain, original_ytrain = X_train.copy(), y_train.copy()

    #초기 모형 학습
    model.fit(original_Xtrain, original_ytrain)

    print('기본 AR : ')
    a, a1, ar = calc_ar(model, X_test, y_test) #초기 테스트데이터셋 AR 계산

    #모형의 feature_importance df 생성 후 누적합 계산 , fi 기준은 total_gain
    feature_importance_df = pd.DataFrame(model.get_booster().get_score(importance_type = 'total_gain').items()).sort_values(1, ascending = False).reset_index(drop=True)

    feature_importance_df.columns = ['feature_name', 'feature_importance']
    feature_importance_df = edit_feature_df(feature_importance_df, cat_groupby = False)

    import copy
    cloned_model = copy.deepcopy(model) # 모형의 임시 백업, xgboost객체는 copy를 지원하지 않는다.
    i = importance_ratio # 입력한 변수소거 기준값
    while True:
        # 누적합이 변수소거 기준값보다 높은 변수를 제거
        col_lst = feature_importance_df[feature_importance_df.feature_imp_cumsum <= i].feature_name
        print(len(col_lst))

        # 소거 후 남은 변수만 남기고 model.fit
        X_train, X_test = X_train[col_lst], X_test[col_lst]

        original_Xtrain, original_ytrain = X_train.copy(), y_train.copy()

        model.fit(original_Xtrain, original_ytrain)

        # 소거된 모형으로 fi 정의
        feature_importance_df = pd.DataFrame(
            model.get_booster().get_score(importance_type='total_gain').items()).sort_values(1,
                                                                                             ascending=False).reset_index(
            drop=True)
        feature_importance_df.columns = ['feature_name', 'feature_importance']
        feature_importance_df = edit_feature_df(feature_importance_df, cat_groupby=False)
        _,__, ar_tmp = calc_ar(model, X_test, y_test) # 테스트데이터셋 AR 계산
        
        if ar_tmp <= ar - ar_thold: # 소거 후 성능하락폭이 ar_thold(입력값) 이상일 경우 중지
            break
        else:
            cloned_model = copy.deepcopy(model)
            fdf = feature_importance_df.copy()
            col_lst_t = col_lst.copy()
            #소거 후 변수목록과 성능지표 추가
            return_lst.append({'AR' : ar_tmp, 'col_lst' : col_lst.to_list()})
            # 변수개수가 max_var_cnt(입력값) 이하로 떨어질 경우 중지
            if len(col_lst_t) <= max_var_cnt:
                break
            #소거 후 AR이 오히려 오를 경우 해당 ar을 기준값으로 대체
            #소거 후 성능이 오히려 상승하는 케이스 다수 존재
            elif ar_tmp > ar:
                ar = ar_tmp

    return cloned_model, return_lst


"""
AR계산을 위한 함수
일반적으로 통용되는 AR 계산식은 2 * roc_auc_curve(y_true, y_pred) -1

해당 ar계산은 10분위 AR 방식. 
AUC 기반 AR과 거의 비례한다.
"""
def calc_ar(model, X_test, y_test):
    a = pd.concat(
        [pd.DataFrame(model.predict_proba(X_test), columns=['aa1', 'mean']), y_test.reset_index(drop=True)],
        axis=1)
    a['mean'] = np.log((a['mean']) / (1 - a['mean']))

    # a['grade'] = a['mean'].apply(nine_grade_allocation)
    qcut_num = 10
    name_of_ratio_column = 'mean'

    a[f'qcut_{str(qcut_num)}'], _ = pd.qcut(a[name_of_ratio_column], qcut_num,
                                            [str(i) + '분위' for i in range(1, qcut_num + 1)], retbins=True,
                                            precision=3)

    a1 = a[['qcut_10', 'default_tf', 'aa1']].pivot_table(index='qcut_10', columns='default_tf', aggfunc='count')
    a1.columns = ['n', 'y']
    # a1['ii'] = a1['ii'].astype(int) / 10
    a1['y_inv'] = a1['y'].values[::-1]
    a1['y_inv_cum'] = a1['y_inv'].cumsum() / a1['y'].sum()
    a1['y_inv_cum_area'] = (a1['y_inv_cum'] + a1['y_inv_cum'].shift(1).fillna(0)) * 0.1 / 2
    print((a1.y_inv_cum_area.sum() - 0.5) / 0.45)
    return a, a1, (a1.y_inv_cum_area.sum() - 0.5) / 0.45




######################################################################################################################
if __name__ == '__main__':
    print('model_feature_selection')