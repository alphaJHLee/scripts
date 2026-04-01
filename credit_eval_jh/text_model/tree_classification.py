
import os,sys
os.chdir(r'C:\Users\ljho0\OneDrive\바탕 화면\github_jh\credit_eval_jh(앤톡)\text_model')
sys.path.append(os.getcwd())
from classification_torch import news_classification_model, news_dataset, collate_fn, base_model, batch_to_device
import torch
from torch.utils.data import DataLoader
from tqdm import tqdm
from sklearn.metrics import confusion_matrix, roc_auc_score, classification_report
from transformers import AutoTokenizer
import random
from xgboost import XGBClassifier
random.seed(42)


tokenizer = AutoTokenizer(base_model)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

def classification_by_xgboost(model : news_classification_model, train_loader:DataLoader, test_loader:DataLoader):
    model.eval()
    X_train,y_train = [], []
    X_test, y_test = [], []

    with torch.no_grad():
        for train in tqdm(train_loader):
            batch_to = batch_to_device(train, device)
            labels = train["labels"].to(device)

            X_emb = model.concat_pooling(batch_to)
            X_train.extend(X_emb.cpu().numpy())
            y_train.extend(labels.tolist())

        for test in tqdm(test_loader):
            batch_to = batch_to_device(test, device)
            labels = test["labels"].to(device)

            X_emb = model.concat_pooling(batch_to)
            X_test.extend(X_emb.cpu().numpy())
            y_test.extend(labels.tolist())

    return X_train,y_train,X_test,y_test


def tree_model(X_train:list, y_train:list, X_test:list, y_test:list):
    treemodel = XGBClassifier(n_estimators=1000, learning_rate=0.01, max_depth=8, reg_alpha=5, reg_lambda=5,
                              device = device)
    treemodel.fit(X_train, y_train)
    y_pred = treemodel.predict_proba(X_test)
    y_pred_tf = treemodel.predict(X_test)

    print(roc_auc_score(y_test, y_pred[:, 1]))
    print(confusion_matrix(y_test, y_pred_tf))
    print(classification_report(y_test, y_pred_tf))






