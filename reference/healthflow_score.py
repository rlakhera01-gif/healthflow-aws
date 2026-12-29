"""Non-interactive model-selection workflow matching Synthea-2-2.ipynb.

Athena features -> patient-grouped holdout evaluation -> refit -> all-row scoring
-> Parquet/S3 -> Athena prediction table -> reconciliation. QuickSight refresh is
orchestrated separately, only after this processing job completes successfully.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import time
import warnings

import boto3
import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import (average_precision_score, classification_report, confusion_matrix,
                            roc_auc_score, precision_score, recall_score, f1_score, accuracy_score)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

BUCKET = '<PROJECT_BUCKET>'
DB = 'healthflow_curated'
NUMERIC = ['age_at_discharge', 'encounter_duration_minutes', 'total_claim_cost',
           'patient_responsibility', 'prior_encounter_count', 'prior_inpatient_count',
           'condition_count', 'medication_count', 'procedure_count']
FEATURES = ['age_at_discharge', 'gender', *NUMERIC[1:]]
OUTPUT = ['encounter_id', 'patient_id', 'readmitted_30d', 'readmission_probability', 'predicted_readmission']
SEED = 42
THRESHOLD = 0.5
SELECTION_METRIC = 'average_precision'

def json_safe(value):
    if isinstance(value, dict): return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [json_safe(v) for v in value]
    if isinstance(value, (float, np.floating)) and not np.isfinite(value): return None
    if isinstance(value, np.generic): return value.item()
    return value

def checked_probabilities(probability, expected):
    probability = np.asarray(probability, dtype=float)
    if probability.shape != (expected,) or not np.isfinite(probability).all():
        raise ValueError('Prediction probabilities have invalid shape or non-finite values.')
    if not ((probability >= 0) & (probability <= 1)).all():
        raise ValueError('Prediction probabilities must be between zero and one.')
    return probability

def select_model(records):
    # Candidate order deliberately retains logistic regression on exact ties.
    names = ['Logistic regression', 'XGBoost']
    candidates = [r for r in records if r['model'] in names]
    if len(candidates) != 2 or {r['model'] for r in candidates} != set(names):
        raise ValueError('Both candidate models must complete evaluation.')
    scores = {r['model']: r[SELECTION_METRIC] for r in candidates}
    if not all(np.isfinite(v) for v in scores.values()):
        raise ValueError('Model-selection scores are invalid.')
    return max(names, key=lambda name: scores[name])

class Athena:
    def __init__(self, session): self.client = session.client('athena')

    def query(self, sql, timeout=600):
        qid = self.client.start_query_execution(QueryString=sql,
            QueryExecutionContext={'Database': DB}, WorkGroup='primary',
            ResultConfiguration={'OutputLocation': f's3://{BUCKET}/athena-results/'},
            ResultReuseConfiguration={'ResultReuseByAgeConfiguration': {'Enabled': False}})['QueryExecutionId']
        deadline = time.monotonic()+timeout
        while time.monotonic()<deadline:
            state = self.client.get_query_execution(QueryExecutionId=qid)['QueryExecution']['Status']
            if state['State']=='SUCCEEDED': return qid
            if state['State'] in ('FAILED','CANCELLED'):
                raise RuntimeError(f"Athena {qid}: {state['State']}: {state.get('StateChangeReason','')}")
            time.sleep(2)
        self.client.stop_query_execution(QueryExecutionId=qid)
        raise TimeoutError(f'Athena query exceeded {timeout} seconds: {qid}')

    def frame(self, sql):
        qid = self.query(sql)
        self.last_query_id = qid
        columns, rows = None, []
        first = True
        for page in self.client.get_paginator('get_query_results').paginate(QueryExecutionId=qid):
            if columns is None: columns = [c['Name'] for c in page['ResultSet']['ResultSetMetadata']['ColumnInfo']]
            for row in page['ResultSet']['Rows']:
                if first: first=False;continue  # Athena's single header row
                values=[v.get('VarCharValue') for v in row['Data']]
                rows.append(values+[None]*(len(columns)-len(values)))
        return pd.DataFrame(rows,columns=columns)

def prepare_frame(frame):
    df=frame.copy()
    required=set(FEATURES+['encounter_id','patient_id','readmitted_30d'])
    if not required.issubset(df): raise ValueError('Missing feature columns: '+str(sorted(required-set(df))))
    if df.empty: raise ValueError('No inpatient features; stopping before replacing predictions.')
    if df[['encounter_id','patient_id']].isna().any().any(): raise ValueError('Encounter/patient IDs contain nulls.')
    if df['encounter_id'].duplicated().any(): raise ValueError('Features contain duplicate encounter IDs.')
    for column in [*NUMERIC,'readmitted_30d']: df[column]=pd.to_numeric(df[column],errors='coerce')
    if not np.isfinite(df[NUMERIC].to_numpy(dtype=float)).all(): raise ValueError('Numeric features contain null/non-finite values; notebook preprocessing cannot train on them.')
    for column in ['encounter_id', 'patient_id', 'gender']:
        if df[column].isna().any() or df[column].astype(str).str.strip().eq('').any():
            raise ValueError(f'{column} contains null or blank values.')
    if not df['readmitted_30d'].isin([0,1]).all(): raise ValueError('Readmission labels must be 0 or 1.')
    df['readmitted_30d']=df['readmitted_30d'].astype('int64')
    if df['readmitted_30d'].nunique()!=2: raise ValueError('Training needs both readmission classes.')
    for column in ['encounter_id','patient_id','gender']: df[column]=df[column].astype(str)
    return df

def train_and_score(df):
    # Preserve the notebook's row order, features, grouped split and parameters.
    # This shared holdout selects the model; it is not a separate final test.
    X,y=df[FEATURES],df['readmitted_30d']
    train,test=next(GroupShuffleSplit(n_splits=1,test_size=.20,random_state=SEED).split(X,y,groups=df['patient_id']))
    train_people=set(df.iloc[train]['patient_id']);test_people=set(df.iloc[test]['patient_id'])
    if train_people & test_people: raise AssertionError('Patient leakage between training and test.')
    if y.iloc[train].nunique()!=2 or y.iloc[test].nunique()!=2:
        raise ValueError('Both patient-separated split portions must contain both classes.')
    pre=ColumnTransformer([('num',StandardScaler(),NUMERIC),
        ('cat',OneHotEncoder(handle_unknown='ignore', sparse_output=False),['gender'])])
    positive_weight=float((y.iloc[train]==0).sum()/(y.iloc[train]==1).sum())
    models={
        'Logistic regression': Pipeline([('preprocessor',clone(pre)),
            ('classifier',LogisticRegression(class_weight='balanced',max_iter=1000,random_state=SEED))]),
        'XGBoost': Pipeline([('preprocessor',clone(pre)),('classifier',XGBClassifier(
            n_estimators=300,max_depth=3,learning_rate=0.05,min_child_weight=5,
            subsample=0.8,colsample_bytree=0.8,reg_lambda=1.0,
            objective='binary:logistic',eval_metric='logloss',tree_method='hist',
            scale_pos_weight=positive_weight,random_state=SEED,n_jobs=2))])
    }
    y_test=y.iloc[test]

    def measure(name,probability,seconds):
        probability=checked_probabilities(probability,len(test))
        prediction=(probability>=THRESHOLD).astype(int)
        tn,fp,fn,tp=confusion_matrix(y_test,prediction,labels=[0,1]).ravel()
        return {'model':name,
            'precision':float(precision_score(y_test,prediction,zero_division=0)) if prediction.sum() else None,
            'recall':float(recall_score(y_test,prediction)), 'f1':float(f1_score(y_test,prediction)),
            'accuracy':float(accuracy_score(y_test,prediction)),
            'roc_auc':float(roc_auc_score(y_test,probability)),
            'average_precision':float(average_precision_score(y_test,probability)),
            'tn':int(tn),'fp':int(fp),'fn':int(fn),'tp':int(tp),'train_seconds':float(seconds)}

    probabilities={'Always negative':np.zeros(len(test))}
    records=[measure('Always negative',probabilities['Always negative'],0.0)]
    for name,estimator in models.items():
        started=time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter('error',ConvergenceWarning)
            estimator.fit(X.iloc[train],y.iloc[train])
        seconds=time.perf_counter()-started
        probabilities[name]=estimator.predict_proba(X.iloc[test])[:,1]
        records.append(measure(name,probabilities[name],seconds))
    winner=select_model(records)
    prob=probabilities[winner];pred=(prob>=THRESHOLD).astype(int)
    report={'evaluation':'patient-grouped holdout used for model selection before final full-data refit',
            'selected_model':winner,'selection_metric':SELECTION_METRIC,
            'tie_rule':'Logistic regression wins exact ties','seed':SEED,
            'comparison':records,'features':FEATURES,'train_rows':int(len(train)),
            'test_rows':int(len(test)),'train_patients':len(train_people),'test_patients':len(test_people),
            'overlapping_patients':0,'threshold':THRESHOLD,
            'confusion_matrix':confusion_matrix(y_test,pred,labels=[0,1]).tolist(),
            'classification_report':classification_report(y_test,pred,labels=[0,1],output_dict=True,zero_division=0),
            'roc_auc':float(roc_auc_score(y_test,prob)),
            'average_precision':float(average_precision_score(y_test,prob)),
            # Retain the previous report key for consumers; its meaning is AP.
            'pr_auc':float(average_precision_score(y_test,prob)),'pr_auc_definition':'average_precision_score',
            'dataset_sha256':hashlib.sha256(df[FEATURES+['patient_id','encounter_id','readmitted_30d']].to_csv(index=False).encode()).hexdigest(),
            'versions':{'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,
                        'sklearn':sklearn.__version__,'xgboost':xgboost.__version__},
            'candidate_parameters':{name:m.named_steps['classifier'].get_params() for name,m in models.items()},
            'limitations':['One patient-separated holdout used for selection, not an independent final test',
                          'Feature-time availability and outcome follow-up rules unchanged',
                          'Synthetic-data results do not establish clinical performance']}
    # Clone the winner so full-data refitting does not alter evaluation estimators.
    model=clone(models[winner])
    if winner=='XGBoost':
        model.set_params(classifier__scale_pos_weight=float((y==0).sum()/(y==1).sum()))
    with warnings.catch_warnings():
        warnings.simplefilter('error',ConvergenceWarning)
        model.fit(X,y)
    out=df[['encounter_id','patient_id','readmitted_30d']].copy()
    out['readmission_probability']=checked_probabilities(model.predict_proba(X)[:,1],len(df))
    out['predicted_readmission']=(out['readmission_probability']>=THRESHOLD).astype('int64')
    out=out.astype({'encounter_id':'string','patient_id':'string','readmitted_30d':'int64',
                    'readmission_probability':'float64','predicted_readmission':'int64'})
    assert out['readmission_probability'].between(0,1).all() and not out.isna().any().any()
    report['dashboard_predictions']='All encounters scored after final full-data refit; not held-out evaluation.'
    report['final_parameters']=model.named_steps['classifier'].get_params()
    return model,out[OUTPUT],json_safe(report)

def verify_tables(athena, expected):
    stats=athena.frame('''SELECT COUNT(*) n, COUNT(DISTINCT encounter_id) distinct_n,
        COUNT_IF(readmission_probability IS NULL OR readmission_probability < 0 OR readmission_probability > 1) invalid_n
        FROM healthflow_curated.readmission_predictions''').iloc[0]
    if int(stats['n'])!=expected or int(stats['distinct_n'])!=expected or int(stats['invalid_n'])!=0:
        raise ValueError('Prediction table failed row-count/uniqueness/probability validation: '+str(stats.to_dict()))
    unmatched=int(athena.frame('''SELECT COUNT(*) bad_n FROM healthflow_curated.patient_readmission_features f
        FULL OUTER JOIN healthflow_curated.readmission_predictions p
        ON f.encounter_id=p.encounter_id AND f.patient_id=p.patient_id
        WHERE f.encounter_id IS NULL OR p.encounter_id IS NULL OR f.readmitted_30d<>p.readmitted_30d
        OR p.predicted_readmission<>CASE WHEN p.readmission_probability>=0.5 THEN 1 ELSE 0 END''').iloc[0]['bad_n'])
    if unmatched: raise ValueError(f'Feature/prediction reconciliation has {unmatched} mismatches.')
    view=athena.frame('''SELECT COUNT(*) n, COUNT(DISTINCT encounter_id) distinct_n,
        COUNT_IF(actual_readmission IS NULL OR predicted_readmission IS NULL OR readmission_probability IS NULL) invalid_n
        FROM healthflow_curated.v_readmission_dashboard''').iloc[0]
    if int(view['n'])!=expected or int(view['distinct_n'])!=expected or int(view['invalid_n'])!=0:
        raise ValueError('Dashboard view does not reconcile to refreshed predictions: '+str(view.to_dict()))
    return {'prediction_rows':expected,'dashboard_rows':int(view['n']),'mismatches':0}

def main():
    if BUCKET.startswith("<"):
        raise ValueError("Reference only. No S3 bucket is configured.")
    p=argparse.ArgumentParser();p.add_argument('--job-name',required=True);args=p.parse_args()
    session=boto3.Session(region_name='us-east-1');athena=Athena(session);s3=session.client('s3')
    glue=session.client('glue')
    expected_location=f's3://{BUCKET}/curated/readmission_predictions'
    try:
        prior_table=glue.get_table(DatabaseName=DB,Name='readmission_predictions')['Table']
        if prior_table['StorageDescriptor']['Location'].rstrip('/')!=expected_location:
            raise ValueError('Prediction table points at another S3 location; stopping before any writes.')
    except glue.exceptions.EntityNotFoundException:
        pass  # The existing notebook also creates this external table if absent.
    # Read once, then train/score that feature snapshot.
    df=prepare_frame(athena.frame('SELECT * FROM healthflow_curated.patient_readmission_features'))
    feature_query_id=athena.last_query_id
    print('Feature rows:',len(df),flush=True)
    model,predictions,report=train_and_score(df)
    report.update(job_name=args.job_name,athena_query_id=feature_query_id)
    print('Selected model:',report['selected_model'],'by',SELECTION_METRIC,flush=True)
    print('Held-out evaluation:',json.dumps(report),flush=True)
    path=Path('/tmp/healthflow');path.mkdir(exist_ok=True)
    parquet=path/'readmission_predictions.parquet';predictions.to_parquet(parquet,index=False)
    check=pd.read_parquet(parquet)
    assert len(check)==len(df) and list(check.columns)==OUTPUT and not check['encounter_id'].duplicated().any()
    history=f'ml/readmission-runs/{args.job_name}/'
    # Keep a per-run prediction/model/evaluation record, separate from the table path.
    s3.upload_file(str(parquet),BUCKET,history+'readmission_predictions.parquet')
    joblib.dump(model,path/'model.joblib');s3.upload_file(str(path/'model.joblib'),BUCKET,history+'model.joblib')
    s3.put_object(Bucket=BUCKET,Key=history+'holdout-evaluation.json',Body=json.dumps(report,indent=2).encode(),ContentType='application/json')
    s3.put_object(Bucket=BUCKET,Key=history+'model-comparison.csv',
        Body=pd.DataFrame(report['comparison']).to_csv(index=False).encode(),ContentType='text/csv')
    # Record split membership without changing the predictions table schema.
    split=next(GroupShuffleSplit(n_splits=1,test_size=.20,random_state=SEED).split(
        df[FEATURES],df['readmitted_30d'],groups=df['patient_id']))
    manifest=df[['encounter_id','patient_id','readmitted_30d']].copy()
    manifest['split']='train';manifest.iloc[split[1],manifest.columns.get_loc('split')]='test'
    s3.put_object(Bucket=BUCKET,Key=history+'split-manifest.csv',
        Body=manifest.to_csv(index=False).encode(),ContentType='text/csv')
    prefix='curated/readmission_predictions/';key=prefix+'readmission_predictions.parquet'
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket=BUCKET,Prefix=prefix):
        for item in page.get('Contents',[]):
            name=item['Key'].rsplit('/',1)[-1]
            if item['Key']!=key and name and not name.startswith(('_','.')):
                raise ValueError('Unexpected extra prediction object; stopping instead of deleting data: '+item['Key'])
    # Preserve the prior current file in run history before an atomic overwrite.
    existing=s3.list_objects_v2(Bucket=BUCKET,Prefix=key).get('Contents',[])
    if any(o['Key']==key for o in existing):
        s3.copy_object(Bucket=BUCKET,Key=history+'previous_predictions.parquet',CopySource={'Bucket':BUCKET,'Key':key})
    s3.upload_file(str(parquet),BUCKET,key)
    athena.query(f'''CREATE EXTERNAL TABLE IF NOT EXISTS healthflow_curated.readmission_predictions (
        encounter_id string, patient_id string, readmitted_30d bigint,
        readmission_probability double, predicted_readmission bigint)
        STORED AS PARQUET LOCATION 's3://{BUCKET}/{prefix}' ''')
    # Ensure an existing table still points at the expected, single-file prefix.
    table=glue.get_table(DatabaseName=DB,Name='readmission_predictions')['Table']
    if table['StorageDescriptor']['Location'].rstrip('/')!=f's3://{BUCKET}/{prefix}'.rstrip('/'):
        raise ValueError('Prediction table points at another S3 location; SPICE refresh will not run.')
    validation=verify_tables(athena,len(df))
    validation.update(job_name=args.job_name,history=f's3://{BUCKET}/{history}',
                      selected_model=report['selected_model'],selection_metric=SELECTION_METRIC,
                      predicted_positive=int(predictions['predicted_readmission'].sum()),
                      actual_positive=int(predictions['readmitted_30d'].sum()))
    s3.put_object(Bucket=BUCKET,Key=history+'validation.json',Body=json.dumps(validation,indent=2).encode(),ContentType='application/json')
    print('SUCCESS: prediction tables validated:',json.dumps(validation),flush=True)

if __name__ == "__main__":
    raise SystemExit("Reference source only. Use verify.py for an offline check.")
