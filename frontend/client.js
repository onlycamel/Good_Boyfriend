// CRITICAL FIX: Accept both localhost names to prevent 404 errors
const isLocal = ['localhost', '127.0.0.1'].includes(window.location.hostname);
const API_URL = isLocal ? 'http://localhost:5050' : window.location.origin;

const STATE = { jobs: JSON.parse(localStorage.getItem('jobs')||'[]') };

// --- Utils ---
const $ = (id) => document.getElementById(id);
const save = () => localStorage.setItem('jobs', JSON.stringify(STATE.jobs));

// --- Upload Logic ---
$('drop-zone').onclick = () => $('file-input').click();

$('file-input').onchange = (e) => {
    if(e.target.files[0]) {
        handleFile(e.target.files[0]);
        // Reset so you can upload the same file twice if needed
        $('file-input').value = '';
    }
};

$('drop-zone').ondragover = (e) => { e.preventDefault(); $('drop-zone').classList.add('hover'); };
$('drop-zone').ondragleave = () => $('drop-zone').classList.remove('hover');
$('drop-zone').ondrop = (e) => {
    e.preventDefault();
    $('drop-zone').classList.remove('hover');
    if(e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
};

function handleFile(file) {
    const name = file.name.toLowerCase();
    if(!file || (!name.endsWith('.csv') && !name.endsWith('.xlsx'))) {
        return alert('Only .csv and .xlsx files allowed!');
    }

    const formData = new FormData();
    formData.append('file', file);
    
    // Create temporary UI block
    const tempId = 'temp-' + Date.now();
    renderJob(tempId, file.name, 'Uploading...');

    fetch(`${API_URL}/verify`, { method: 'POST', body: formData })
        .then(res => res.json())
        .then(data => {
            const tempEl = document.getElementById(`job-${tempId}`);
            if(tempEl) tempEl.remove();

            if(data.error) return alert(data.error.message || 'Error uploading file');
            
            if(data.email_column_candidates?.length > 1) {
                let col = prompt(`Multiple email columns found: ${data.email_column_candidates.join(', ')}. Type one:`);
                if(col) { formData.append('email_column', col); handleFileWithCol(formData, file.name); }
            } else {
                addJob(data.job_id, file.name);
            }
        })
        .catch(err => {
            const tempEl = document.getElementById(`job-${tempId}`);
            if(tempEl) tempEl.remove();
            alert("Upload failed. Is the backend running?");
            console.error(err);
        });
}

function handleFileWithCol(formData, fileName) {
    fetch(`${API_URL}/verify`, { method: 'POST', body: formData })
        .then(res => res.json())
        .then(data => addJob(data.job_id, fileName));
}

// --- Job Tracking ---
function addJob(id, name) {
    STATE.jobs.push({ id, name });
    save();
    renderJob(id, name);
}

function renderJob(id, name, initialStatus = 'Starting...') {
    const el = document.createElement('div');
    el.className = 'job-block';
    el.id = `job-${id}`;
    el.innerHTML = `
        <div style="display:flex;justify-content:space-between"><strong>${name}</strong> <span class="status">${initialStatus}</span></div>
        <div class="progress-container"><div class="progress-bar" style="width:0%"></div></div>
        <div class="actions"></div>
    `;
    $('jobs').prepend(el);
    if(id.startsWith('temp-')) return;
    poll(id, el);
}

function poll(id, el) {
    const interval = setInterval(() => {
        fetch(`${API_URL}/progress?job_id=${id}`)
            .then(r => r.json())
            .then(d => {
                if(d.error) {
                    clearInterval(interval);
                    el.querySelector('.status').innerText = "Job not found";
                    return;
                }
                el.querySelector('.progress-bar').style.width = d.percent + '%';
                el.querySelector('.status').innerText = `${d.percent}% - ${d.status}`;
                if(d.percent >= 100) {
                    clearInterval(interval);
                    el.querySelector('.actions').innerHTML = `
                        <div class="download-grid">
                            <a href="${API_URL}/download?job_id=${id}&type=all" target="_blank">Download All</a>
                            <a href="${API_URL}/download?job_id=${id}&type=valid" target="_blank">Valid Only</a>
                        </div>`;
                }
            })
            .catch(() => clearInterval(interval));
    }, 1000);
}

STATE.jobs.forEach(j => renderJob(j.id, j.name));