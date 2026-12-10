"""In-memory Isolation Forest. Missing sensors do not become zero readings."""
import time
import threading
import numpy as np
from sklearn.ensemble import IsolationForest
from backend.app.database import get_recent_history, flatten, numeric, METRICS

BASE=['cpu_usage_percent','memory_used_percent','storage_percent']
OPTIONAL=[k for k in METRICS if k not in BASE]
class AnomalyDetector:
    def __init__(self,contamination=.05,retraining_interval=3600):
        self.contamination=contamination; self.retraining_interval=retraining_interval; self.model=None; self.is_trained=False; self.last_trained_time=0; self.features=[]; self.means={}; self.std_devs={}; self.minimums={}; self.maximums={}; self.lock=threading.RLock()
    def train(self,data,current=None):
        with self.lock:
            rows=[r for r in data if all(numeric(r.get(k)) is not None for k in BASE)]
            if len(rows)<20: return False
            features=BASE+[k for k in OPTIONAL if (current is None or numeric(current.get(k)) is not None) and sum(numeric(r.get(k)) is not None for r in rows)>=max(20,int(.9*len(rows)))]
            rows=[r for r in rows if all(numeric(r.get(k)) is not None for k in features)]
            if len(rows)<20: return False
            arr=np.array([[numeric(r[k]) for k in features] for r in rows]); model=IsolationForest(n_estimators=80,contamination=self.contamination,random_state=42,n_jobs=1); model.fit(arr)
            self.model=model; self.features=features; self.means=dict(zip(features,arr.mean(axis=0))); self.std_devs=dict(zip(features,arr.std(axis=0))); self.minimums=dict(zip(features,arr.min(axis=0))); self.maximums=dict(zip(features,arr.max(axis=0))); self.is_trained=True; self.last_trained_time=time.monotonic(); return True
    def predict(self,current_status):
        with self.lock:
            if not self.is_trained: return {'ready':False,'anomaly':False,'score':None,'message':'Collecting baseline; at least 20 valid samples required.'}
            if any(numeric(current_status.get(k)) is None for k in self.features): return {'ready':False,'anomaly':False,'score':None,'message':'A required sensor reading is unavailable.'}
            vals=[numeric(current_status[k]) for k in self.features]; arr=np.array([vals]); score=float(self.model.decision_function(arr)[0]); forest_outlier=bool(score<0)
            explanation={}
            for k,v in zip(self.features,vals):
                mean=float(self.means[k]); std=float(self.std_devs[k]); z=(v-mean)/max(std,1e-6)
                explanation[k]={'value':v,'mean':mean,'z_score':float(z),'impact':'high' if abs(z)>2 else 'normal'}
            deviations=[]
            for k,v in zip(self.features,vals):
                # Avoid treating small sensor fluctuations as outliers.
                floor=5 if k.endswith('percent') or 'temperature' in k else 1024*1024
                margin=max(floor,3*float(self.std_devs[k]))
                if v<float(self.minimums[k])-margin or v>float(self.maximums[k])+margin: deviations.append(k)
            anomaly=forest_outlier or bool(deviations)
            return {'ready':True,'anomaly':anomaly,'score':score,'forest_outlier':forest_outlier,'baseline_deviations':deviations,'message':'Statistical outlier; not a confirmed fault.' if anomaly else 'Within learned baseline.','explainability':explanation}
_detector_instance=AnomalyDetector()
def get_anomaly_detector(): return _detector_instance

def run_anomaly_detection(status=None):
    detector=get_anomaly_detector()
    if status is None:
        history=get_recent_history(1)
        if not history: return detector.predict({})
        current=history[0]
    else: current=flatten(status)
    with detector.lock:
        if not detector.is_trained or time.monotonic()-detector.last_trained_time>=detector.retraining_interval or any(numeric(current.get(k)) is None for k in detector.features):
            history=get_recent_history(501)
            if history and (status is None or history[0]['timestamp']==status.get('timestamp')): history=history[1:]
            detector.train(history,current)
        return detector.predict(current)
