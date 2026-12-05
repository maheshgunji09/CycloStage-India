"""Retrospective wind forecasts with exact-time targets and storm-disjoint splits."""
from collections import defaultdict
from datetime import datetime,timedelta
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.compose import TransformedTargetRegressor
import model
from stage_study import tracks,split


def examples(rows,horizon):
    index={(r["storm"],datetime.fromisoformat(r["time"])):r for r in rows if r["wind"] is not None and not r.get("quality_note")}
    groups=defaultdict(list)
    for (storm,t),now in index.items():
        history=[index.get((storm,t-timedelta(hours=h))) for h in (6,3,0)]
        future=index.get((storm,t+timedelta(hours=horizon)))
        if not future or not all(history) or split(storm)=="presentation":continue
        features=[r["wind"] for r in history]+[now["lat"],now["lon"]]
        groups[split(storm)].append(dict(storm=storm,time=now["time"],valid=future["time"],wind=now["wind"],
                                         actual=future["wind"],features=features))
    return groups


def metrics(rows,pred):
    actual=np.array([r["actual"]-r["wind"] for r in rows])
    error=pred-actual
    return dict(n=len(rows),mae=float(np.abs(error).mean()),rmse=float(np.sqrt(np.mean(error**2))),
                direction=float(np.mean(np.sign(np.round(pred))==np.sign(actual))))


def train():
    report={}
    for horizon in [6,12,24]:
        g=examples(tracks(),horizon)
        x=[r["features"] for r in g["train"]];y=[r["actual"]-r["wind"] for r in g["train"]]
        models={"Persistence":None,"Ridge":make_pipeline(StandardScaler(),Ridge(alpha=5)),
                "Time-delay neural network":TransformedTargetRegressor(regressor=make_pipeline(StandardScaler(),
                    MLPRegressor(hidden_layer_sizes=(8,),activation="tanh",solver="lbfgs",alpha=3,max_iter=1000,random_state=26070)),transformer=StandardScaler())}
        run=dict(counts={k:len(v) for k,v in g.items()},models={})
        for name,reg in models.items():
            if reg is not None:reg.fit(x,y)
            result={}
            for key in ("validation","test","external"):
                rows=g[key]
                if not rows:continue
                pred=reg.predict([r["features"] for r in rows]) if reg is not None else np.zeros(len(rows))
                result[key]=metrics(rows,pred)
                if key=="test":
                    result["issued"]=[{**{k:v for k,v in r.items() if k!="features"},"delta":float(d),"predicted":float(r["wind"]+d)} for r,d in zip(rows,pred)]
            run["models"][name]=result
        run["selected"]=min(run["models"],key=lambda k:run["models"][k]["validation"]["mae"])
        report[str(horizon)]=run
    model._save("forecast_study.json",report)


if __name__=="__main__":train()
