import os
import uuid
import threading
import csv
import openpyxl
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from verifier import verify_email_address

# Configuration
UPLOAD_FOLDER = 'storage'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

JOBS = {}

def read_excel(filepath):
    """Reads Excel file and yields rows as dictionaries. Auto-closes the file."""
    wb = None
    try:
        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
        sheet = wb.active
        rows = sheet.iter_rows(values_only=True)
        
        try:
            header = next(rows) # Get header row
        except StopIteration:
            return [], []
            
        # Filter out None headers and clean them
        headers = [str(h).strip() for h in header if h is not None]
        
        data = []
        for row in rows:
            # Create dict from row, matching headers
            row_data = {}
            for i, cell in enumerate(row):
                if i < len(headers):
                    val = str(cell) if cell is not None else ""
                    row_data[headers[i]] = val
            data.append(row_data)
            
        return headers, data
    except Exception as e:
        print(f"Error reading Excel: {e}")
        return [], []
    finally:
        # CRITICAL FIX: Close the workbook to release the Windows file lock
        if wb:
            wb.close()

def process_file_in_background(job_id, filepath, email_col, is_excel):
    """The Universal Background Worker (CSV + Excel)"""
    try:
        JOBS[job_id]['status'] = 'Processing'
        output_path = os.path.join(UPLOAD_FOLDER, f"{job_id}_processed.csv")
        
        # 1. READ DATA
        if is_excel:
            headers, rows = read_excel(filepath)
            total = len(rows)
        else:
            # CSV Path
            with open(filepath, 'r', encoding='utf-8-sig', errors='replace') as f:
                reader = csv.DictReader(f)
                headers = reader.fieldnames if reader.fieldnames else []
                rows = list(reader)
                total = len(rows)

        JOBS[job_id]['total'] = total
        
        # 2. VERIFY & WRITE OUTPUT
        # We always output CSV because it's faster to write and universal
        output_headers = headers + ['Verification Status', 'Quality Score']
        
        with open(output_path, mode='w', encoding='utf-8', newline='') as outfile:
            writer = csv.DictWriter(outfile, fieldnames=output_headers)
            writer.writeheader()
            
            for index, row in enumerate(rows):
                email = row.get(email_col, '')
                
                # --- Verification ---
                status, score = verify_email_address(email)
                # --------------------
                
                row['Verification Status'] = status
                row['Quality Score'] = score
                writer.writerow(row)
                
                # Update progress
                if total > 0:
                    percent = int(((index + 1) / total) * 100)
                    JOBS[job_id]['progress'] = percent
                    JOBS[job_id]['status'] = f'Verifying {index + 1}/{total}'

        JOBS[job_id]['status'] = 'Completed'
        JOBS[job_id]['progress'] = 100
        JOBS[job_id]['output_file'] = output_path

    except Exception as e:
        JOBS[job_id]['status'] = f'Failed: {str(e)}'
        print(f"Job {job_id} failed: {e}")

@app.route('/verify', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    # Strict extension check
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ['.csv', '.xlsx']:
        return jsonify({'error': 'Only .csv and .xlsx files are supported'}), 400

    job_id = str(uuid.uuid4())
    filepath = os.path.join(UPLOAD_FOLDER, f"{job_id}{ext}")
    file.save(filepath)

    is_excel = (ext == '.xlsx')
    email_col = request.form.get('email_column')
    
    # Auto-detection logic
    if not email_col:
        headers = []
        if is_excel:
            h, _ = read_excel(filepath) # This now safely closes the file
            headers = h
        else:
            with open(filepath, 'r', encoding='utf-8-sig', errors='replace') as f:
                reader = csv.reader(f)
                try:
                    headers = next(reader)
                except StopIteration:
                    pass

        # Find column
        candidates = [h for h in headers if 'email' in h.lower() or 'mail' in h.lower()]
        if len(candidates) >= 1:
            email_col = candidates[0]
        elif len(candidates) == 0:
            # Clean up the file if we can't process it
            try: os.remove(filepath) 
            except: pass
            return jsonify({'error': 'No email column found. Please name your column "Email" or "Contact Email".'}), 400

    # Initialize Job
    JOBS[job_id] = {
        'status': 'Starting',
        'progress': 0,
        'total': 0,
        'filename': file.filename
    }

    # Start background thread
    thread = threading.Thread(target=process_file_in_background, args=(job_id, filepath, email_col, is_excel))
    thread.daemon = True
    thread.start()

    return jsonify({'job_id': job_id, 'status': 'started'})

@app.route('/progress', methods=['GET'])
def get_progress():
    job_id = request.args.get('job_id')
    job = JOBS.get(job_id)
    if not job:
        return jsonify({'error': 'Job not found'}), 404
    return jsonify(job)

@app.route('/download', methods=['GET'])
def download_results():
    job_id = request.args.get('job_id')
    job = JOBS.get(job_id)
    if not job or job['status'] != 'Completed':
        return jsonify({'error': 'Job not ready'}), 404
    
    return send_file(job['output_file'], as_attachment=True, download_name=f"verified_{job['filename']}.csv")

if __name__ == '__main__':
    print("Praxis Engine Backend Initialized on Port 5050...")
    app.run(host='0.0.0.0', port=5050, debug=True)