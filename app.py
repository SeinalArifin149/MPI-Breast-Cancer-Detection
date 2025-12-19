# app.py (VERSI FIX: GDOWN + ABSOLUTE PATHS)
from flask import Flask, render_template_string, Response, stream_with_context
import os
import subprocess
import json
import time
import sys
import gdown # <-- Library baru untuk download drive

app = Flask(__name__)

# --- KONFIGURASI BARU (GDOWN) ---
DATASET_FILENAME = 'data.csv'
SCRIPT_FILENAME = 'mpi_worker.py'
STATIC_FOLDER = 'static'

# ID File dari link Google Drive yang abang kasih
# Link asli: https://drive.google.com/file/d/1i2KDTVSUUE3C8f-VaNV6T2tyaUEZVt1F/view?usp=sharing
GDRIVE_FILE_ID = '1i2KDTVSUUE3C8f-VaNV6T2tyaUEZVt1F'

if not os.path.exists(STATIC_FOLDER): os.makedirs(STATIC_FOLDER)

# Fungsi Download Otomatis
def ensure_dataset_exists():
    if not os.path.exists(DATASET_FILENAME):
        print(f"LOG: File {DATASET_FILENAME} tidak ditemukan. Mendownload dari Google Drive...", flush=True)
        url = f'https://drive.google.com/uc?id={GDRIVE_FILE_ID}'
        try:
            gdown.download(url, DATASET_FILENAME, quiet=False)
            print("LOG: Download selesai!", flush=True)
        except Exception as e:
            print(f"LOG: Gagal download - {e}", flush=True)

# HTML Template (SAMA PERSIS SEPERTI SEBELUMNYA)
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>MPI vs Serial Benchmark</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://code.jquery.com/jquery-3.6.0.min.js"></script>
    <style>
        body { background: #f8f9fa; padding: 30px; }
        .card { box-shadow: 0 4px 8px rgba(0,0,0,0.1); border:none; }
        .progress { height: 25px; margin-bottom: 10px; }
        #results-area { display: none; }
        .log-box { 
            background: #212529; color: #0f0; 
            font-family: 'Consolas', monospace; font-size: 0.85em; 
            padding: 15px; border-radius: 5px; 
            height: 250px; overflow-y: scroll; 
            margin-top: 10px;
        }
        .timer-badge { font-size: 1.2em; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <h1 class="text-center mb-4">🚀 Benchmark: Serial vs MPI Parallel</h1>
        
        <div class="card p-4 mb-4" id="control-panel">
            <h5 class="text-center">Dataset: <code>{{ filename }}</code> (Auto Download GDrive)</h5>
            
            <div class="d-grid gap-2 col-6 mx-auto mt-3">
                <button id="btn-start" class="btn btn-primary btn-lg" onclick="startBenchmark()">
                    🔥 Mulai Benchmark
                </button>
            </div>

            <div id="progress-area" class="mt-4" style="display:none;">
                <div class="d-flex justify-content-between align-items-center mb-2">
                    <label>Status: <span id="status-text" class="fw-bold">Menyiapkan...</span></label>
                    <span class="badge bg-warning text-dark timer-badge" id="timer-display">00:00</span>
                </div>
                
                <div class="progress">
                    <div id="prog-bar" class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 0%">0%</div>
                </div>
                
                <p class="mb-1 mt-3 fw-bold">System Log (Live Terminal):</p>
                <div class="log-box" id="system-log">
                    <div>Menunggu perintah start...</div>
                </div>
            </div>
        </div>

        <div id="error-area" class="alert alert-danger" style="display:none;">
            <h4>❌ Terjadi Kesalahan</h4>
            <p id="error-msg">Proses berhenti.</p>
            <button class="btn btn-danger btn-sm" onclick="location.reload()">Reset</button>
        </div>

        <div id="results-area">
            <h3 class="text-center mb-3">🏆 Hasil Akhir</h3>
            <div class="row text-center">
                <div class="col-md-6">
                    <div class="card p-3 mb-3 border-danger">
                        <h4>🐢 Serial</h4>
                        <h2 class="text-danger" id="res-serial-time">0s</h2>
                        <p>Akurasi: <span id="res-serial-acc">0</span>%</p>
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="card p-3 mb-3 border-success">
                        <h4>🐇 MPI (Parallel)</h4>
                        <h2 class="text-success" id="res-mpi-time">0s</h2>
                        <p>Akurasi: <span id="res-mpi-acc">0</span>%</p>
                    </div>
                </div>
            </div>
            
            <div class="alert alert-info text-center">
                <strong>MPI Lebih Cepat:</strong> <span id="res-diff" class="fw-bold">0%</span>
            </div>

            <div class="row mt-4">
                <div class="col-md-4"><div class="card p-2"><img id="img-cm" class="img-fluid" alt="CM"></div></div>
                <div class="col-md-4"><div class="card p-2"><img id="img-roc" class="img-fluid" alt="ROC"></div></div>
                <div class="col-md-4"><div class="card p-2"><img id="img-feat" class="img-fluid" alt="Feat"></div></div>
            </div>
            
            <div class="text-center mt-4">
                <a href="/" class="btn btn-outline-secondary">Reset Halaman</a>
            </div>
        </div>
    </div>

    <script>
        var timerInterval;
        var startTime;

        function startTimer() {
            startTime = Date.now();
            timerInterval = setInterval(function() {
                var elapsed = Math.floor((Date.now() - startTime) / 1000);
                var minutes = Math.floor(elapsed / 60);
                var seconds = elapsed % 60;
                var timeString = (minutes < 10 ? "0" + minutes : minutes) + ":" + (seconds < 10 ? "0" + seconds : seconds);
                $('#timer-display').text(timeString);
            }, 1000);
        }

        function stopTimer() {
            clearInterval(timerInterval);
        }

        function logToBox(msg) {
            var box = $('#system-log');
            box.append('<div>> ' + msg + '</div>');
            box.scrollTop(box[0].scrollHeight); 
        }

        function startBenchmark() {
            $('#btn-start').prop('disabled', true);
            $('#progress-area').show();
            $('#error-area').hide();
            $('#control-panel').removeClass('mb-4'); 
            
            logToBox("Inisialisasi...");
            startTimer();

            var source = new EventSource("/run_benchmark");

            source.onmessage = function(event) {
                var data = event.data;
                
                if (data.startsWith("DONE:")) {
                    stopTimer();
                    var jsonStr = data.substring(5);
                    try {
                        var result = JSON.parse(jsonStr);
                        showResults(result);
                        source.close();
                        $('#prog-bar').removeClass('progress-bar-animated').addClass('bg-success').css('width', '100%').text('100%');
                        $('#status-text').text("Selesai!");
                        logToBox("SUKSES: Hasil ditampilkan.");
                    } catch (e) {
                        logToBox("ERROR Parsing JSON: " + e);
                        $('#error-msg').text("Gagal membaca hasil JSON dari Python script.");
                        $('#error-area').show();
                        stopTimer();
                        source.close();
                    }
                } 
                else if (data.startsWith("ERROR:")) {
                    var errorMsg = data.substring(6);
                    logToBox("FATAL ERROR: " + errorMsg);
                    $('#error-msg').text(errorMsg);
                    $('#error-area').show();
                    $('#status-text').text("Gagal!");
                    $('#prog-bar').addClass('bg-danger');
                    stopTimer();
                    source.close();
                }
                else if (data.startsWith("PROGRESS:")) {
                    var parts = data.split(":"); 
                    var pct = parts[1];
                    var msg = parts[2];
                    $('#prog-bar').css('width', pct + '%').text(pct + '%');
                    $('#status-text').text(msg);
                    logToBox(msg);
                }
                else if (data.startsWith("LOG:")) {
                    logToBox(data.substring(4));
                }
            };

            source.onerror = function(event) {
                if (event.eventPhase == EventSource.CLOSED) return;
                logToBox("Koneksi terputus.");
                stopTimer();
                source.close();
            };
        }

        function showResults(res) {
            $('#results-area').slideDown();
            $('#res-serial-time').text(res.serial.runtime + ' s');
            $('#res-serial-acc').text(res.serial.accuracy);
            $('#res-mpi-time').text(res.mpi.runtime + ' s');
            $('#res-mpi-acc').text(res.mpi.accuracy);
            var diff = ((res.serial.runtime - res.mpi.runtime) / res.serial.runtime * 100).toFixed(1);
            $('#res-diff').text(diff + '%');
            var ts = new Date().getTime();
            $('#img-cm').attr('src', '/static/mpi_cm.png?' + ts);
            $('#img-roc').attr('src', '/static/mpi_roc.png?' + ts);
            $('#img-feat').attr('src', '/static/mpi_feat.png?' + ts);
        }
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    # Cek & Download dataset saat halaman dibuka
    ensure_dataset_exists()
    
    if os.path.exists(DATASET_FILENAME):
        return render_template_string(HTML_TEMPLATE, filename=DATASET_FILENAME)
    else:
        return f"<h3>Gagal mendownload dataset {DATASET_FILENAME} dari Google Drive! Cek koneksi internet.</h3>"

@app.route('/run_benchmark')
def run_benchmark():
    def generate():
        # Dapatkan Full Path (Absolute Path) biar worker tidak nyasar
        cwd = os.getcwd()
        full_path_data = os.path.join(cwd, DATASET_FILENAME)
        full_path_script = os.path.join(cwd, SCRIPT_FILENAME)
        python_exe = sys.executable

        # Cek keberadaan file (Sekali lagi biar aman)
        if not os.path.exists(full_path_data):
            yield f"data: LOG:Mencoba download dataset ulang...\n\n"
            ensure_dataset_exists()

        if not os.path.exists(full_path_script):
            yield f"data: ERROR:Script {SCRIPT_FILENAME} tidak ditemukan di {cwd}\n\n"
            return

        yield f"data: LOG:Working Directory: {cwd}\n\n"

        # --- PHASE 1: SERIAL ---
        yield "data: PROGRESS:5:Menyiapkan Serial Process...\n\n"
        
        # Hapus file hasil lama biar gak ketipu cache
        if os.path.exists('serial_result.json'): os.remove('serial_result.json')
        if os.path.exists('mpi_result.json'): os.remove('mpi_result.json')

        cmd_serial = [python_exe, '-u', full_path_script, '--file', full_path_data, '--mode', 'serial']
        
        process = subprocess.Popen(cmd_serial, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd)
        
        for line in process.stdout:
            line = line.strip()
            if "PROGRESS:" in line: yield f"data: {line}\n\n"
            elif line: yield f"data: LOG:Serial > {line}\n\n"
        
        if process.wait() != 0:
            yield "data: ERROR:Proses Serial gagal.\n\n"
            return

        # Cek apakah serial_result.json tercipta
        if not os.path.exists('serial_result.json'):
            yield "data: ERROR:Serial selesai tapi file output tidak ada.\n\n"
            return

        # --- PHASE 2: MPI ---
        yield "data: PROGRESS:0:Menyiapkan MPI (Parallel)...\n\n"
        yield f"data: LOG:Menjalankan mpiexec pada {full_path_script}\n\n"
        
        # Command MPI dengan Absolute Paths
        cmd_mpi = [
            'mpiexec', 
            '--use-hwthread-cpus', 
            '--oversubscribe', 
            '-n', '4', 
            python_exe, '-u', full_path_script, # Script dengan path lengkap
            '--file', full_path_data,           # Data dengan path lengkap
            '--mode', 'mpi'
        ]
        
        process_mpi = subprocess.Popen(cmd_mpi, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd)

        mpi_log_count = 0
        for line in process_mpi.stdout:
            line = line.strip()
            if "PROGRESS:" in line: 
                yield f"data: {line}\n\n"
                mpi_log_count += 1
            elif line: 
                yield f"data: LOG:MPI > {line}\n\n"
                mpi_log_count += 1
                
        ret_mpi = process_mpi.wait()
        
        if ret_mpi != 0:
            yield f"data: ERROR:MPI gagal (Exit Code {ret_mpi}).\n\n"
            return

        # Jika MPI selesai tapi tidak ada log sama sekali
        if mpi_log_count == 0:
            yield "data: LOG:WARNING: Tidak ada output dari MPI. Cek instalasi mpi4py.\n\n"

        # --- PHASE 3: BACA HASIL ---
        if not os.path.exists('mpi_result.json'):
            yield "data: ERROR:MPI selesai tapi 'mpi_result.json' TIDAK DITEMUKAN. Kemungkinan script crash silent atau path salah.\n\n"
            return

        try:
            with open('serial_result.json', 'r') as f: serial_res = json.load(f)
            with open('mpi_result.json', 'r') as f: mpi_res = json.load(f)
            final_json = json.dumps({'serial': serial_res, 'mpi': mpi_res})
            yield f"data: DONE:{final_json}\n\n"
        except Exception as e:
            yield f"data: ERROR:Gagal baca JSON - {str(e)}\n\n"

    return Response(stream_with_context(generate()), mimetype='text/event-stream')

if __name__ == '__main__':
    app.run(debug=True, port=5000, threaded=True)