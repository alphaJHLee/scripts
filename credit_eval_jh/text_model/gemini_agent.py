
import google.generativeai as genai
import os,re
import time
import pandas as pd
from tqdm import tqdm
import warnings

warnings.filterwarnings("ignore")

genai.configure(api_key="my_key")


USER_TEMPLATE = """
   {{
     "company_name": "{company_name}",
     "inv_amount": {inv_amount},
     "news_title": "{news_title}",
     "news_headline": "{news_headline}"
   }}
"""


class gemini_call:
    def __init__(self,model_name = 'gemini-3.1-flash-lite-preview', system_prompt = ''):
        self.model_name = model_name
        self.system_prompt = system_prompt
        self.client = genai.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt
    )

    def call_gemini_inv(self,user_msg):
        message = self.client.generate_content(
            user_msg
        )
        return message.text


def build_user_message(company_name, inv_amount, news_title, news_headline ) -> str:
    return USER_TEMPLATE.format(company_name = company_name,
                                inv_amount = inv_amount,
                                news_title = news_title,
                                news_headline = news_headline)







if __name__ == "__main__":

    system_prompt = """너는 사전에 주어진 ‘기업명','투자금액’ 을 뉴스기사를 통해 실제로 "받았는지" 판정하는 어시스턴트다......(중략)
    """

    gemini = gemini_call(model_name = 'gemini-3.1-flash-lite-preview', system_prompt= system_prompt)
    stime = time.time()

    company_name = '이스트시큐리티'
    news_title ='이스트시큐리티, 150억원 투자 유치…신사업 확장 본격화'
    news_headline = '정진일 이스트시큐리티 대표[사진 제공=이스트시큐리티]이스트시큐리티는 150억원 규모의 상장 전 투자 유치(Pre IPO)에 성공했다고 11일 밝혔다.이번 투자에는 유암코IBK금융그룹PEF, HB인베스트먼트, NH헤지자산운용이...'
    inv_amount = 100

    message = build_user_message(company_name,inv_amount,news_title,news_headline)
    res = gemini.call_gemini_inv(message)



