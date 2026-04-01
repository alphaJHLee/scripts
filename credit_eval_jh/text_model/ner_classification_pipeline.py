
import gc
import pandas as pd
import numpy as np
import re
from tqdm import tqdm
from numpy.typing import NDArray
from transformers.pipelines.pt_utils import KeyDataset
from datasets import Dataset
from transformers.pipelines import pipeline  # type: ignore
from transformers.models.auto.tokenization_auto import AutoTokenizer
from transformers.models.auto.modeling_auto import AutoModelForTokenClassification
import torch
from torch.utils.data import DataLoader
from functools import partial, lru_cache
from classification_torch import news_dataset, news_classification_model, base_model,collate_fn, batch_to_device
import warnings
warnings.filterwarnings('ignore')

def edit_inv_amt_to_numeric(text):

    is_dollar = True if '달러' in text or '$' in text else False

    text = text.replace(" ", "").replace(",", "").replace("원", "")
    text = text.replace("달러", "").replace("$", "")

    total_millions = 0.0

    match_eok = re.search(r'([0-9\.]+)억', text)
    if match_eok:
        total_millions += float(match_eok.group(1)) * 100

    match_cheon = re.search(r'([0-9\.]+)천', text)
    if match_cheon:
        total_millions += float(match_cheon.group(1)) * 10

    match_baek = re.search(r'([0-9\.]+)백', text)
    if match_baek:
        total_millions += float(match_baek.group(1)) * 1

    match_man = re.search(r'([0-9\.]+)만', text)
    if match_man:
        total_millions += float(match_man.group(1)) * 0.01

    if is_dollar:
        total_millions *= 1000

    return int(total_millions) if total_millions.is_integer() else total_millions
@lru_cache
def get_ner_pipeline():
    MODEL_ID = "soddokayo/klue-roberta-large-klue-ner"
    DEVICE = 0 if torch.cuda.is_available() else -1

    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    model = AutoModelForTokenClassification.from_pretrained(MODEL_ID,use_safetensors=True)

    ner_pipeline = pipeline(
        task="token-classification",
        model=model,
        tokenizer=tokenizer,
        device=DEVICE,
        aggregation_strategy="simple" # 결과 쪼개서 보고 싶으면 여기여기
    )
    return ner_pipeline
@lru_cache
def load_classification_model(path = 'classification.pt'):
    tokenizer = AutoTokenizer.from_pretrained(base_model)
    model = news_classification_model(base_model)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    model.load_state_dict(torch.load(path))
    return model,tokenizer

class ner_pipieline:
    def __init__(self):
        self.model,self.tokenizer = load_classification_model()
        self.ner_model = get_ner_pipeline()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def delete_sp_symbol(self, text):
        if isinstance(text, str):
            return re.sub('<b>','',re.sub('/','',text))
        elif isinstance(text, pd.Series):
            text = text.str.replace('/','')
            return text.str.replace('<b>', '')
        else:
            return text
    def classification_epoch(self, loader):
        self.model.eval()
        y_pred = []

        with torch.no_grad():
            for batch in tqdm(loader):
                batch_to = batch_to_device(batch, self.device)

                logits = self.model(batch_to)
                if len(logits.shape) == 0:
                    y_pred.append(float(logits))
                else:
                    y_pred.extend(logits.tolist())
        gc.collect()
        torch.cuda.empty_cache()
        return y_pred

    def ner_predict(self,company_name : str|list, news_title : str|list, news_headline: str|list):
        if isinstance(company_name, str):
            company_name = [company_name]

        if isinstance(news_title, str):
            news_title = [news_title]
        if isinstance(news_headline, str):
            news_headline = [news_headline]

        if (len(news_title) == len(news_headline) == len(company_name)) == False:
            raise ValueError("news_title and news_headline list must have same length")
        company_name, news_title, news_headline = pd.Series(company_name), pd.Series(news_title), pd.Series(news_headline)

        news_title = self.delete_sp_symbol(news_title)
        news_headline = self.delete_sp_symbol(news_headline)


        news_data = pd.concat([company_name, news_title, news_headline],axis=1)
        news_data.columns = ['company_name', 'news_title', 'news_headline']
        news_data = news_data[news_data[['news_title','news_headline','company_name']].apply(
            lambda x: x[2] in x[0] + ' '+ x[1], axis=1)].reset_index(drop=True)

        if len(news_data) == 0:
            return pd.DataFrame([], columns = ['company_name', 'news_title', 'news_headline', 'ner_rsults',
       'ner_results', 'ner_text', 'y_pred', 'y_pred_tf'])
        else:
            dataset = news_dataset(news_data.news_title.to_list(), news_data.news_headline.to_list(),
                                   np.zeros(len(news_data)),
                                   np.zeros(len(news_data)))

            for col_nm in ['news_title', 'news_headline']:
                out_lst = []

                x = self.ner_model(KeyDataset(dataset, col_nm), batch_size= 32)

                for out in tqdm(x, total=len(dataset)):
                    out_lst.append(out)

                news_data[col_nm + '_ner'] = [[edit_inv_amt_to_numeric(x['word']) for x in res if
                                               x['entity_group'] == 'QT' and re.search('억|만', x['word'])] for res in
                                              out_lst]
                gc.collect()
                torch.cuda.empty_cache()


            news_data['ner_results'] = news_data[['news_title_ner','news_headline_ner']].apply(lambda x : list(x[0]) + list(x[1]), axis=1)
            data = news_data.drop(columns = ['news_title_ner','news_headline_ner']).explode('ner_results').drop_duplicates()
            data = data[(data.ner_results.notna()) & (data.ner_results != 0)]


            data['ner_text'] = data['company_name'] + ' ' + data['ner_results'].astype(float).astype(str)
            data['news_title'] = '질문 : ' + data['ner_text'] + '\n' + data['news_title']
            data['news_headline'] = '질문 : ' + data['ner_text'] + '\n' + data['news_headline']
            data.reset_index(drop=True, inplace=True)
            return data

    def classification(self,company_name : str|list, news_title : str|list, news_headline: str|list):
        data = self.ner_predict(company_name, news_title, news_headline)
        if len(data) == 0:
            return data
        else:
            dataset = news_dataset(data.news_title, data.news_headline, data.ner_text,
                               np.zeros(len(data)))
            loader = DataLoader(
                dataset,
                batch_size=16,
                shuffle=False,
                pin_memory=True,
                drop_last=False,
                collate_fn=partial(collate_fn, tokenizer=self.tokenizer, max_length=1024)
            )
            data['y_pred'] = self.classification_epoch(loader)
            data['y_pred_tf'] = (data['y_pred'] >= 0).astype(int)
            return data



if __name__ == "__main__":

    company_name = '이스트시큐리티'
    news_title ='이스트시큐리티, 150억원 투자 유치…신사업 확장 본격화'
    news_headline = '정진일 이스트시큐리티 대표[사진 제공=이스트시큐리티]이스트시큐리티는 150억원 규모의 상장 전 투자 유치(Pre IPO)에 성공했다고 11일 밝혔다.이번 투자에는 유암코IBK금융그룹PEF, HB인베스트먼트, NH헤지자산운용이...'


    news_pipe = ner_pipieline()
    print(news_pipe.classification(company_name, news_title, news_headline))