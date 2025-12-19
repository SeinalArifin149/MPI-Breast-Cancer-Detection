# mpi_worker.py (VERSI DEBUG & ANTI-CRASH)
import sys
import traceback

# Kita bungkus import biar ketahuan kalau library kurang
try:
    import argparse
    import pandas as pd
    import numpy as np
    import time
    import os
    import json
    import warnings
    
    # Cek mpi4py
    try:
        from mpi4py import MPI
    except ImportError:
        print("ERROR_FATAL: Library 'mpi4py' belum terinstall. Lakukan 'pip install mpi4py'", flush=True)
        sys.exit(1)

    import matplotlib
    matplotlib.use('Agg') 
    import matplotlib.pyplot as plt
    import seaborn as sns

    from sklearn.preprocessing import LabelEncoder, StandardScaler
    from sklearn.model_selection import train_test_split, ParameterGrid, cross_val_score
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_selection import RFE
    from sklearn.metrics import accuracy_score, confusion_matrix, roc_curve, roc_auc_score
    from imblearn.over_sampling import SMOTE

    warnings.filterwarnings('ignore')

except Exception as e:
    print(f"ERROR_FATAL: Gagal Import Library - {str(e)}", flush=True)
    traceback.print_exc()
    sys.exit(1)

# --- CONFIG ---
STATIC_FOLDER = 'static'
if not os.path.exists(STATIC_FOLDER): os.makedirs(STATIC_FOLDER)

def send_progress(step, msg):
    print(f"PROGRESS:{step}:{msg}", flush=True)

def load_data(filepath):
    print(f"LOG:Membaca file {filepath}...", flush=True)
    df = pd.read_csv(filepath)
    if 'Unnamed: 32' in df.columns: df = df.drop(['Unnamed: 32'], axis=1)
    if 'id' in df.columns: df = df.drop(['id'], axis=1)
    
    le = LabelEncoder()
    df['diagnosis'] = le.fit_transform(df['diagnosis'])
    X = df.drop('diagnosis', axis=1)
    y = df['diagnosis']
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    smote = SMOTE(random_state=42)
    X_train_res, y_train_res = smote.fit_resample(X_train_scaled, y_train)
    
    return X_train_res, y_train_res, X_test_scaled, y_test, X.columns

def save_results(model, X_test, y_test, runtime, prefix, feature_names):
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]
    acc = accuracy_score(y_test, y_pred)
    
    # Absolut Path untuk output gambar
    cwd = os.getcwd()
    static_path = os.path.join(cwd, STATIC_FOLDER)
    
    plt.figure(figsize=(5, 4))
    sns.heatmap(confusion_matrix(y_test, y_pred), annot=True, fmt='d', cmap='Blues')
    plt.title(f'Confusion Matrix ({prefix.upper()})')
    plt.savefig(os.path.join(static_path, f'{prefix}_cm.png'))
    plt.close()
    
    fpr, tpr, _ = roc_curve(y_test, y_prob)
    plt.figure(figsize=(5, 4))
    plt.plot(fpr, tpr, color='orange')
    plt.plot([0, 1], [0, 1], 'b--')
    plt.title(f'ROC Curve ({prefix.upper()})')
    plt.savefig(os.path.join(static_path, f'{prefix}_roc.png'))
    plt.close()

    importances = model.feature_importances_
    indices = np.argsort(importances)[-10:]
    plt.figure(figsize=(8, 5))
    plt.barh(range(len(indices)), importances[indices], align='center')
    plt.yticks(range(len(indices)), [feature_names[i] for i in indices])
    plt.title(f'Top Features ({prefix.upper()})')
    plt.tight_layout()
    plt.savefig(os.path.join(static_path, f'{prefix}_feat.png'))
    plt.close()

    results = {
        'runtime': round(runtime, 4),
        'accuracy': round(acc * 100, 2),
        'auc': round(roc_auc_score(y_test, y_prob), 4)
    }
    
    # Output file json
    output_file = os.path.join(cwd, f'{prefix}_result.json')
    with open(output_file, 'w') as f:
        json.dump(results, f)
    print(f"LOG:Berhasil menyimpan {output_file}", flush=True)

def run_serial(filepath):
    try:
        send_progress(10, "Serial: Loading Data & Preprocessing...")
        X_train, y_train, X_test, y_test, feats = load_data(filepath)
        
        send_progress(20, "Serial: Feature Selection (RFE)...")
        rfe = RFE(estimator=RandomForestClassifier(n_estimators=50), n_features_to_select=10)
        X_train_sel = rfe.fit_transform(X_train, y_train)
        X_test_sel = rfe.transform(X_test)
        
        param_grid = {'n_estimators': [250, 500,1000], 'max_depth': [None, 20,30]}
        grid = list(ParameterGrid(param_grid))
        
        best_score = 0
        best_model = None
        
        start_time = time.time()
        
        total_iter = len(grid)
        for i, params in enumerate(grid):
            prog = 30 + int((i / total_iter) * 60)
            send_progress(prog, f"Serial: Training Model {i+1}/{total_iter}")
            
            model = RandomForestClassifier(random_state=42, **params)
            score = cross_val_score(model, X_train_sel, y_train, cv=3).mean()
            if score > best_score:
                best_score = score
                best_model = model
                
        best_model.fit(X_train_sel, y_train)
        runtime = time.time() - start_time
        
        send_progress(95, "Serial: Saving Results...")
        save_results(best_model, X_test_sel, y_test, runtime, "serial", feats[rfe.support_])
        send_progress(100, "Serial: Selesai!")
        
    except Exception as e:
        print(f"ERROR_FATAL: Serial Crash - {str(e)}", flush=True)
        traceback.print_exc()
        sys.exit(1)

def run_mpi(filepath):
    try:
        comm = MPI.COMM_WORLD
        rank = comm.Get_rank()
        size = comm.Get_size()
        
        start_time = time.time()
        
        if rank == 0:
            send_progress(10, f"MPI: Master membagi tugas ke {size} worker...")
            X_train, y_train, X_test, y_test, feats = load_data(filepath)
            
            rfe = RFE(estimator=RandomForestClassifier(n_estimators=50), n_features_to_select=10)
            X_train_sel = rfe.fit_transform(X_train, y_train)
            X_test_sel = rfe.transform(X_test)
            
            param_grid = {'n_estimators': [50, 100, 150], 'max_depth': [None, 10, 20]}
            all_params = list(ParameterGrid(param_grid))
            chunks = np.array_split(all_params, size)
            
            data_packet = (X_train_sel, y_train, X_test_sel, y_test, feats[rfe.support_])
        else:
            chunks = None
            data_packet = None
            
        X_train_sel, y_train, X_test_sel, y_test, selected_feats = comm.bcast(data_packet, root=0)
        
        if rank == 0: send_progress(30, "MPI: Semua core sedang training paralel...")
            
        my_params = comm.scatter(chunks, root=0)
        
        local_best_score = 0
        local_best_params = None
        
        for params in my_params:
            model = RandomForestClassifier(random_state=42, **params)
            score = cross_val_score(model, X_train_sel, y_train, cv=3).mean()
            if score > local_best_score:
                local_best_score = score
                local_best_params = params
                
        all_best_scores = comm.gather(local_best_score, root=0)
        all_best_params = comm.gather(local_best_params, root=0)
        
        if rank == 0:
            send_progress(80, "MPI: Mengumpulkan hasil...")
            best_idx = np.argmax(all_best_scores)
            final_best_params = all_best_params[best_idx]
            
            final_model = RandomForestClassifier(random_state=42, **final_best_params)
            final_model.fit(X_train_sel, y_train)
            
            runtime = time.time() - start_time
            send_progress(95, "MPI: Menyimpan hasil...")
            save_results(final_model, X_test_sel, y_test, runtime, "mpi", selected_feats)
            send_progress(100, "MPI: Selesai!")
            
    except Exception as e:
        # Biar worker lain ikut mati kalau ada yang error (opsional)
        print(f"ERROR_FATAL: MPI Crash (Rank {rank}) - {str(e)}", flush=True)
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    # Wrap main execution
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument('--file', type=str, required=True)
        parser.add_argument('--mode', type=str, choices=['serial', 'mpi'], required=True)
        args = parser.parse_args()
        
        if args.mode == 'serial':
            run_serial(args.file)
        else:
            run_mpi(args.file)
            
    except Exception as e:
        print(f"ERROR_FATAL: Main Execution Crash - {str(e)}", flush=True)
        traceback.print_exc()
        sys.exit(1)