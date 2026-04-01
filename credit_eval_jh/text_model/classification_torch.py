
from tqdm import tqdm
import random
import pandas as pd
from sklearn.metrics import roc_auc_score, classification_report, confusion_matrix
random.seed(42)
from transformers import BertModel  # type: ignore
from torch import nn
from numpy.typing import NDArray
from torch.utils.data import DataLoader
from transformers import AutoTokenizer
from functools import partial
from torch.utils.data import Dataset
from transformers.pipelines import pipeline  # type: ignore
from transformers.models.auto.tokenization_auto import AutoTokenizer
from transformers.models.auto.modeling_auto import AutoModelForTokenClassification
from transformers.models.auto.modeling_auto import AutoModel
import torch
from transformers import get_linear_schedule_with_warmup
from torch.optim.lr_scheduler import LambdaLR


base_model = "kykim/bert-kor-base"


def mean_pooling(last_hidden_state, attention_masks):
    input_mask_expanded = attention_masks.unsqueeze(-1).expand(last_hidden_state.size()).float()
    return torch.sum(last_hidden_state * input_mask_expanded, 1) / torch.clamp(input_mask_expanded.sum(1), min=1e-9)


class news_classification_model(nn.Module):
    def __init__(self, base_model : str, encoder_train_tf = True):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base_model)
        #만일 모델을 여러개 사용한 구조를 만들고 싶을경우 아래와 같이 인코더 추가
        #self.encoder_headline = AutoModel.from_pretrained(base_model)

        #인코더의 파라미터를 튜닝하지 않을 경우
        if encoder_train_tf == False:
            for p in self.encoder.parameters():
                p.requires_grad = False

        self.classifier = nn.Sequential(
            nn.Linear(self.encoder.config.hidden_size * 6, self.encoder.config.hidden_size * 2),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(self.encoder.config.hidden_size * 2, int(self.encoder.config.hidden_size/2)),
            nn.ReLU(),
            nn.Dropout(0.21),
            nn.Linear(int(self.encoder.config.hidden_size/2), 1),
            )

    def concat_pooling(self, x):
        news_title = x['news_title']
        news_headline = x['news_headline']
        ner_text = x['ner_text']
        output_news_title = self.encoder(news_title['input_ids'], attention_mask=news_title['attention_mask'])
        output_news_title = output_news_title.last_hidden_state

        output_news_headline = self.encoder(news_headline['input_ids'], attention_mask=news_headline['attention_mask'])
        output_news_headline = output_news_headline.last_hidden_state

        output_ner = self.encoder(ner_text['input_ids'], attention_mask=ner_text['attention_mask'])
        output_ner = output_ner.last_hidden_state

        # cls 벡터
        output_news_title_cls = output_news_title[:,0,:]
        output_news_headline_cls = output_news_headline[:, 0, :]
        output_ner_cls = output_ner[:,0,:]

        #mean pooling 벡터
        output_news_title_pool = mean_pooling(output_news_title, news_title['attention_mask'])
        output_news_headline_pool = mean_pooling(output_news_headline, news_headline['attention_mask'])
        output_ner_pool = mean_pooling(output_ner, ner_text['attention_mask'])

        #한줄로 합치기
        output = torch.cat([output_news_title_cls,output_news_headline_cls,output_ner_cls,
                            output_news_title_pool,output_news_headline_pool,output_ner_pool],dim = -1)
        return output

    def forward(self, x):
        output = self.concat_pooling(x)
        output = self.classifier(output).squeeze()
        return output




class news_dataset(Dataset):
    def __init__(self, news_title, news_headline,ner_list, label_list):
        self.news_title = news_title
        self.news_headline = news_headline
        self.answers = ner_list
        self.labels = label_list

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        return {
            "news_title": self.news_title[idx],
            "news_headline": self.news_headline[idx],
            "ner_text": self.answers[idx],
            "label": self.labels[idx]
        }


def collate_fn(batch, tokenizer, max_length=1024):
    news_title = [x["news_title"] for x in batch]
    news_headline = [x["news_headline"] for x in batch]
    answers = [x["ner_text"] for x in batch]
    labels = torch.tensor([x["label"] for x in batch], dtype=torch.float32)

    news_title_inputs = tokenizer(
        news_title,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="pt"
    )

    news_headline_inputs = tokenizer(
        news_headline,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="pt"
    )

    a_inputs = tokenizer(
        answers,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="pt"
    )
    return {
        "news_title": news_title_inputs,
        "news_headline": news_headline_inputs,
        "ner_text": a_inputs,
        "labels": labels
    }

#tokenizing된 input 데이터셋을 gpu로 보내기 위한 모듈
def batch_to_device(batch, device):
    title_inputs = {k: v.to(device) for k, v in batch["news_title"].items()}
    headline_inputs = {k: v.to(device) for k, v in batch["news_headline"].items()}
    a_inputs = {k: v.to(device) for k, v in batch["ner_text"].items()}
    batch_to = {'news_title': title_inputs, 'news_headline': headline_inputs, 'ner_text': a_inputs}
    return batch_to


class train_scheduler:
    def __init__(self,
                 model,
                 train_loader : DataLoader,
                 test_loader : DataLoader,
                 weight_storage_path = r'check_point.pt',
                 criterion = None,
                 device = None,
                 early_stopping_step = 5
                 ):
        self.model = model
        self.train_loader = train_loader
        self.test_loader = test_loader
        self.criterion = criterion
        if criterion is None:
            self.criterion = torch.nn.BCEWithLogitsLoss()
        self.optimizer = None
        self.scheduler = None
        self.epoch = 1
        self.roc_score = 0.5
        self.epoch_step = 0
        self.early_stopping_step = early_stopping_step
        if device is None:
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        self.early_stop_round = 0
        self.weight_storage_path = weight_storage_path

    def custom_scheduler(self,
                         encoder_lr:float,
                         classifier_lr:float,
                         epoch:int,
                         weight_decay = 0.01,
                         lr_schedule_lst : list = None):

        self.optimizer = torch.optim.AdamW([
             {"params": self.model.encoder.parameters(), "lr": encoder_lr, "weight_decay" : weight_decay},
             {"params": self.model.classifier.parameters(), "lr": classifier_lr,"weight_decay" : weight_decay},
         ])
        self.epoch = epoch

        if bool(lr_schedule_lst):

            def custom_lr_rule(epoch):
                lr = 1
                for lr_schedule in lr_schedule_lst:
                    if epoch < lr_schedule[0]:
                        lr= lr_schedule[1]
                        break
                    else:
                        lr= lr_schedule_lst[-1][1]
                return lr


            self.scheduler = LambdaLR(self.optimizer, lr_lambda=custom_lr_rule)

    def train_epoch(self):
        self.model.train()
        total_loss = 0
        for batch in tqdm(self.train_loader):
            batch_to = batch_to_device(batch, self.device)
            labels = batch["labels"].to(self.device)

            self.optimizer.zero_grad()
            logits = self.model(batch_to)
            loss = self.criterion(logits, labels)

            loss.backward()
            self.optimizer.step()
            total_loss += loss.item()
        return total_loss

    def test_epoch(self):
        self.model.eval()
        y_true = []
        y_pred = []

        with torch.no_grad():
            for batch in tqdm(self.test_loader):
                batch_to = batch_to_device(batch, self.device)
                labels = batch["labels"].to(self.device)

                logits = self.model(batch_to)
                y_true.extend(labels.tolist())
                y_pred.extend(logits.tolist())

        return y_true, y_pred

    def train(self):
        for i in range(self.epoch):
            self.epoch_step = i
            print(self.optimizer.param_groups[0]['lr'])
            train_loss = self.train_epoch()
            print(f"Epoch {i + 1}, Loss: {train_loss / len(self.train_loader):.4f}")

            y_true,y_pred = self.test_epoch()
            y_pred_tf = [int(x > 0) for x in y_pred]
            roc_step = roc_auc_score(y_true, y_pred)
            print(roc_step)
            print(classification_report(y_true, y_pred_tf))
            print(confusion_matrix(y_true, y_pred_tf))

            if roc_step > self.roc_score:
                self.roc_score = roc_step
                torch.save(self.model.state_dict(), self.weight_storage_path)
            else:
                self.early_stop_round += 1
            if self.early_stop_round >= self.early_stopping_step:
                print('train end')
                break
            if self.scheduler is not None:
                self.scheduler.step()



#####################################################################################################################
if __name__ == "__main__":
    print('train_model')
