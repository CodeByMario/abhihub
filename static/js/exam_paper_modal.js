/**
 * Exam Paper Camera, Crop, Filter & Upload Modal (extracted from home.html)
 * Expects window._userProfileCache, window._timetableExams, and window._csrfToken.
 */
window._examPaperState = {
  selectedExamId: null,
  frontImg: null,
  backImg: null,
  rawCanvas: null,
  croppedCanvas: null,
  filteredCanvas: null,
  filterBrightness: 0,
  filterContrast: 0,
  filterDocScan: false,
  isCropping: false,
  cropRect: null
};

async function verifyExamPaper(docId, scheduleId, btn) {
  if (!btn) return;
  btn.disabled = true;
  btn.innerHTML = '<i class="fas fa-circle-check" style="color:var(--sk-glyph-green);"></i> Verified Accurate';
  btn.style.borderColor = 'var(--sk-glyph-green)';
  btn.style.color = 'var(--sk-glyph-green)';
  try {
    await fetch('/api/exam-feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ schedule_id: scheduleId, feedback: 'verified_accurate', document_id: docId })
    });
  } catch (e) {}
}

function parseSemInteger(val) {
  if (!val) return 1;
  const str = String(val).trim().toUpperCase();
  const roman = { I: 1, II: 2, III: 3, IV: 4, V: 5, VI: 6, VII: 7, VIII: 8, FIRST: 1, SECOND: 2, THIRD: 3 };
  if (roman[str]) return roman[str];
  const n = parseInt(str.replace(/[^0-9]/g, ''), 10);
  return (n >= 1 && n <= 8) ? n : 1;
}

function formatBytes(bytes) {
  if (!bytes) return '0 KB';
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  return parseFloat((bytes / Math.pow(1024, i)).toFixed(1)) + ' ' + ['B', 'KB', 'MB'][i];
}

function populateExamSubjectDropdowns(preferredId) {
  const selA = document.getElementById('examPaperSelectA');
  const selB = document.getElementById('examPaperSelectB');
  if (!selA || !selB) return;
  selA.innerHTML = '';
  selB.innerHTML = '';

  const exams = window._timetableExams || [];
  if (!exams.length) {
    const opt = new Option('Current Semester Exam Paper', 'default');
    selA.add(opt);
    selB.add(opt.cloneNode(true));
    return;
  }

  exams.forEach(ex => {
    const suffix = ex.already_uploaded ? ` (Shared by ${ex.uploader_name || 'Peer'})` : '';
    selA.add(new Option(ex.label + suffix, ex.id));
    selB.add(new Option(ex.label + suffix, ex.id));
  });

  const targetId = preferredId || (exams.find(e => e.is_completed) || exams[0]).id;
  window._examPaperState.selectedExamId = targetId;
  selA.value = targetId;
  selB.value = targetId;
  updateExamPaperMetaCard();
}

function getSelectedExamData() {
  const exams = window._timetableExams || [];
  return exams.find(e => e.id === window._examPaperState.selectedExamId) || exams[0] || {
    id: 'default',
    subject_id: '',
    subject_name: 'Engineering Course',
    subject_code: '',
    exam_type: 'THEORY',
    semester: (window._userProfileCache && window._userProfileCache.semester) || '1',
    already_uploaded: false
  };
}

function updateExamPaperMetaCard() {
  const ex = getSelectedExamData();
  const prof = window._userProfileCache || {};

  const setText = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
  setText('examPaperCollegeVal', prof.college_abbr || prof.college_name || 'Autonomous College');
  setText('examPaperBranchVal', prof.branch_name || 'Engineering');
  setText('examPaperSemVal', `Sem ${ex.semester || prof.semester || 'V'} · 2026`);
  setText('examPaperCodeVal', ex.subject_code || ex.exam_type || 'THEORY');

  const titleEl = document.getElementById('examPaperTitleVal');
  if (titleEl) {
    titleEl.value = `${prof.college_abbr || 'CAMPUS'} - ${ex.subject_name}${ex.subject_code ? ` (${ex.subject_code})` : ''} - 2026 ${ex.exam_type || 'ESE'} Question Paper`;
  }

  const dupAlert = document.getElementById('examPaperDuplicateNotice');
  const dupText = document.getElementById('examPaperDuplicateNoticeText');
  const dupLink = document.getElementById('examPaperDuplicateLink');
  const confirmBtn = document.getElementById('examPaperConfirmBtn');
  const confirmText = document.getElementById('examPaperConfirmText');

  if (ex.already_uploaded) {
    if (dupAlert) dupAlert.style.display = 'flex';
    if (dupText) dupText.innerHTML = `This question paper was already uploaded by <strong>${ex.uploader_name || 'a peer'}</strong>. View and verify their paper instead.`;
    if (dupLink && ex.existing_paper_id) {
      dupLink.href = `/resources/${ex.existing_paper_id}`;
      dupLink.style.display = 'inline-flex';
    }
    if (confirmBtn) confirmBtn.disabled = true;
    if (confirmText) confirmText.textContent = 'Already Uploaded';
  } else {
    if (dupAlert) dupAlert.style.display = 'none';
    if (confirmBtn) confirmBtn.disabled = false;
    if (confirmText) confirmText.textContent = 'Upload Paper';
  }
}

function syncExamSubjectSelection(val) {
  window._examPaperState.selectedExamId = val;
  ['examPaperSelectA', 'examPaperSelectB'].forEach(id => {
    const el = document.getElementById(id);
    if (el && el.value !== val) el.value = val;
  });
  updateExamPaperMetaCard();
}

function openExamPaperUploadModal(examId) {
  const modal = document.getElementById('examPaperUploadModal');
  if (!modal) return;
  populateExamSubjectDropdowns(examId);
  Object.assign(window._examPaperState, {
    frontImg: null, backImg: null, rawCanvas: null, croppedCanvas: null, filteredCanvas: null,
    filterBrightness: 0, filterContrast: 0, filterDocScan: false, isCropping: false
  });
  document.getElementById('examPaperStepA').style.display = 'block';
  document.getElementById('examPaperStepB').style.display = 'none';
  document.getElementById('examPaperStepC').style.display = 'none';
  document.getElementById('examPaperStepD').style.display = 'none';
  document.getElementById('examPaperCropSection').style.display = 'none';
  document.getElementById('examPaperThumbWrap').style.display = 'block';
  modal.style.display = 'flex';
}

function closeExamPaperUploadModal() {
  const modal = document.getElementById('examPaperUploadModal');
  if (modal) modal.style.display = 'none';
}

function canvasFromImage(img, maxWidth = 1920) {
  let w = img.width, h = img.height;
  if (w > maxWidth || h > maxWidth) {
    if (w > h) { h = Math.round((h * maxWidth) / w); w = maxWidth; }
    else { w = Math.round((w * maxWidth) / h); h = maxWidth; }
  }
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(img, 0, 0, w, h);
  return canvas;
}

function joinFrontAndBackCanvases(c1, c2) {
  const targetH = Math.max(c1.height, c2.height);
  const w1 = Math.round(c1.width * (targetH / c1.height));
  const w2 = Math.round(c2.width * (targetH / c2.height));
  const canvas = document.createElement('canvas');
  canvas.width = w1 + w2 + 16;
  canvas.height = targetH;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#e8e8ed';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(c1, 0, 0, w1, targetH);
  ctx.drawImage(c2, w1 + 16, 0, w2, targetH);

  if (canvas.width > 2400) {
    const s = 2400 / canvas.width;
    const scaled = document.createElement('canvas');
    scaled.width = 2400;
    scaled.height = Math.round(canvas.height * s);
    scaled.getContext('2d').drawImage(canvas, 0, 0, scaled.width, scaled.height);
    return scaled;
  }
  return canvas;
}

function renderFilteredWorkingCanvas() {
  const s = window._examPaperState;
  const srcCanvas = s.croppedCanvas || s.rawCanvas;
  if (!srcCanvas) return;

  const canvas = document.createElement('canvas');
  canvas.width = srcCanvas.width;
  canvas.height = srcCanvas.height;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(srcCanvas, 0, 0);

  const b = s.filterBrightness, c = s.filterContrast, isDoc = s.filterDocScan;
  if (b !== 0 || c !== 0 || isDoc) {
    const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const data = imgData.data;
    const cFactor = (259 * (c + 255)) / (255 * (259 - c));
    const bOffset = b * 1.3;
    for (let i = 0; i < data.length; i += 4) {
      const r = data[i], g = data[i + 1], bl = data[i + 2];
      if (isDoc) {
        let gray = cFactor * ((0.299 * r + 0.587 * g + 0.114 * bl) + bOffset - 128) + 128;
        gray = gray > 175 ? Math.min(255, gray + (255 - gray) * 0.85) : Math.max(0, gray * 0.75);
        data[i] = data[i + 1] = data[i + 2] = gray;
      } else {
        data[i] = Math.min(255, Math.max(0, cFactor * (r + bOffset - 128) + 128));
        data[i + 1] = Math.min(255, Math.max(0, cFactor * (g + bOffset - 128) + 128));
        data[i + 2] = Math.min(255, Math.max(0, cFactor * (bl + bOffset - 128) + 128));
      }
    }
    ctx.putImageData(imgData, 0, 0);
  }

  s.filteredCanvas = canvas;
  const thumbImg = document.getElementById('examPaperThumb');
  if (thumbImg) thumbImg.src = canvas.toDataURL('image/jpeg', 0.82);

  canvas.toBlob(blob => {
    const sizeEl = document.getElementById('examPaperFileSize');
    if (blob && sizeEl) sizeEl.textContent = formatBytes(blob.size);
  }, 'image/jpeg', 0.82);
}

function setExamFilter(type) {
  const s = window._examPaperState;
  s.filterDocScan = type === 'clean';
  s.filterBrightness = type === 'clean' ? 15 : type === 'contrast' ? 5 : 0;
  s.filterContrast = type === 'clean' ? 30 : type === 'contrast' ? 35 : 0;
  const bSlider = document.getElementById('examBrightnessSlider');
  const cSlider = document.getElementById('examContrastSlider');
  if (bSlider) bSlider.value = s.filterBrightness;
  if (cSlider) cSlider.value = s.filterContrast;
  renderFilteredWorkingCanvas();
}

function onFilterSliderChange() {
  const s = window._examPaperState;
  const bSlider = document.getElementById('examBrightnessSlider');
  const cSlider = document.getElementById('examContrastSlider');
  if (bSlider) s.filterBrightness = parseInt(bSlider.value, 10);
  if (cSlider) s.filterContrast = parseInt(cSlider.value, 10);
  renderFilteredWorkingCanvas();
}

function readImageFromInput(input, onLoad) {
  const file = input.files && input.files[0];
  if (!file) return;
  if (!file.type || !file.type.startsWith('image/')) {
    alert('Only images (JPG, PNG, WEBP) are accepted.');
    input.value = '';
    return;
  }
  const img = new Image();
  const reader = new FileReader();
  reader.onload = e => { img.onload = () => onLoad(img); img.src = e.target.result; };
  reader.readAsDataURL(file);
}

function handleExamPaperCapture(input) {
  readImageFromInput(input, img => {
    window._examPaperState.frontImg = img;
    window._examPaperState.rawCanvas = canvasFromImage(img);
    window._examPaperState.croppedCanvas = null;
    renderFilteredWorkingCanvas();
    const badge = document.getElementById('examPaperThumbBadge');
    if (badge) badge.textContent = 'Page 1 (Front)';
    document.getElementById('examPaperStepA').style.display = 'none';
    document.getElementById('examPaperStepB').style.display = 'block';
  });
}

function handleExamPaperBackCapture(input) {
  readImageFromInput(input, img => {
    window._examPaperState.backImg = img;
    window._examPaperState.rawCanvas = joinFrontAndBackCanvases(canvasFromImage(window._examPaperState.frontImg), canvasFromImage(img));
    window._examPaperState.croppedCanvas = null;
    renderFilteredWorkingCanvas();
    const backStatus = document.getElementById('examPaperBackStatus');
    if (backStatus) { backStatus.style.display = 'block'; backStatus.textContent = 'Page 2 added · Joint image created'; }
    const badge = document.getElementById('examPaperThumbBadge');
    if (badge) badge.textContent = 'Front + Back';
    const addBtn = document.getElementById('examPaperAddBackBtn');
    if (addBtn) addBtn.textContent = 'Change Page 2';
  });
}

let _activeCropDrag = null;

function toggleCropTool() {
  const s = window._examPaperState;
  const cropSec = document.getElementById('examPaperCropSection');
  const thumbWrap = document.getElementById('examPaperThumbWrap');
  const cropCanvas = document.getElementById('examCropCanvas');
  if (!cropSec || !thumbWrap || !cropCanvas) return;

  s.isCropping = !s.isCropping;
  if (s.isCropping) {
    const srcCanvas = s.croppedCanvas || s.rawCanvas;
    if (!srcCanvas) return;
    cropSec.style.display = 'block';
    thumbWrap.style.display = 'none';
    const scale = Math.min(1, 480 / srcCanvas.width);
    cropCanvas.width = Math.round(srcCanvas.width * scale);
    cropCanvas.height = Math.round(srcCanvas.height * scale);
    cropCanvas.getContext('2d').drawImage(srcCanvas, 0, 0, cropCanvas.width, cropCanvas.height);

    const mx = Math.round(cropCanvas.width * 0.08), my = Math.round(cropCanvas.height * 0.08);
    s.cropRect = { x: mx, y: my, w: cropCanvas.width - mx * 2, h: cropCanvas.height - my * 2, scale };
    updateCropBoxUI();
    initCropInteractions();
  } else {
    cropSec.style.display = 'none';
    thumbWrap.style.display = 'block';
  }
}

function updateCropBoxUI() {
  const r = window._examPaperState.cropRect;
  const box = document.getElementById('examCropBox');
  if (!box || !r) return;
  box.style.left = r.x + 'px';
  box.style.top = r.y + 'px';
  box.style.width = r.w + 'px';
  box.style.height = r.h + 'px';
}

function initCropInteractions() {
  const box = document.getElementById('examCropBox');
  const canvas = document.getElementById('examCropCanvas');
  if (!box || !canvas || box._hasListeners) return;
  box._hasListeners = true;

  box.addEventListener('pointerdown', e => {
    const s = window._examPaperState;
    if (!s.cropRect) return;
    e.preventDefault();
    e.stopPropagation();
    const handle = e.target.dataset.handle || null;
    _activeCropDrag = { type: handle ? 'handle' : 'move', handle, startX: e.clientX, startY: e.clientY, startRect: { ...s.cropRect } };
    try { (handle ? e.target : box).setPointerCapture(e.pointerId); } catch (err) {}
  });

  document.addEventListener('pointermove', e => {
    if (!_activeCropDrag) return;
    const s = window._examPaperState;
    const c = document.getElementById('examCropCanvas');
    if (!s.cropRect || !c) return;
    const dx = e.clientX - _activeCropDrag.startX, dy = e.clientY - _activeCropDrag.startY;
    const sr = _activeCropDrag.startRect;
    if (_activeCropDrag.type === 'move') {
      s.cropRect.x = Math.round(Math.max(0, Math.min(c.width - sr.w, sr.x + dx)));
      s.cropRect.y = Math.round(Math.max(0, Math.min(c.height - sr.h, sr.y + dy)));
    } else {
      const h = _activeCropDrag.handle;
      let { x, y, w, h: hgt } = sr;
      if (h.includes('w')) { const d = Math.min(sr.w - 40, Math.max(-sr.x, dx)); x += d; w -= d; }
      if (h.includes('e')) w = Math.max(40, Math.min(c.width - sr.x, sr.w + dx));
      if (h.includes('n')) { const d = Math.min(sr.h - 40, Math.max(-sr.y, dy)); y += d; hgt -= d; }
      if (h.includes('s')) hgt = Math.max(40, Math.min(c.height - sr.y, sr.h + dy));
      Object.assign(s.cropRect, { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(hgt) });
    }
    updateCropBoxUI();
  });

  const endDrag = () => { _activeCropDrag = null; };
  document.addEventListener('pointerup', endDrag);
  document.addEventListener('pointercancel', endDrag);
}

function applyExamCrop() {
  const s = window._examPaperState;
  const srcCanvas = s.croppedCanvas || s.rawCanvas;
  if (!s.cropRect || !s.cropRect.scale || !srcCanvas) return;
  const sc = s.cropRect.scale;
  const rx = Math.round(s.cropRect.x / sc), ry = Math.round(s.cropRect.y / sc);
  const rw = Math.round(s.cropRect.w / sc), rh = Math.round(s.cropRect.h / sc);
  const dest = document.createElement('canvas');
  dest.width = rw; dest.height = rh;
  const ctx = dest.getContext('2d');
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, rw, rh);
  ctx.drawImage(srcCanvas, rx, ry, rw, rh, 0, 0, rw, rh);
  s.croppedCanvas = dest;
  toggleCropTool();
  renderFilteredWorkingCanvas();
}

function resetExamCrop() {
  window._examPaperState.croppedCanvas = null;
  toggleCropTool();
  renderFilteredWorkingCanvas();
}

async function submitExamPaperUpload() {
  const s = window._examPaperState;
  const working = s.filteredCanvas || s.croppedCanvas || s.rawCanvas;
  if (!working) { alert('Please choose or capture an image first.'); return; }
  const ex = getSelectedExamData();
  if (ex.already_uploaded) { alert('This paper has already been shared.'); return; }

  const prof = window._userProfileCache || {};
  const titleVal = document.getElementById('examPaperTitleVal')?.value.trim() || `${prof.college_abbr || 'CAMPUS'} - ${ex.subject_name} - 2026 Question Paper`;

  document.getElementById('examPaperStepB').style.display = 'none';
  document.getElementById('examPaperStepC').style.display = 'block';

  try {
    working.toBlob(async blob => {
      if (!blob) {
        alert('Error preparing image for upload.');
        document.getElementById('examPaperStepC').style.display = 'none';
        document.getElementById('examPaperStepB').style.display = 'block';
        return;
      }
      const fd = new FormData();
      fd.append('upload_document', blob, `${ex.subject_code ? ex.subject_code.toLowerCase() : 'paper'}_question_paper.jpg`);
      fd.append('subject', ex.subject_name || 'Engineering Subject');
      fd.append('subject_id', ex.subject_id || '');
      fd.append('subject_code', ex.subject_code || '');
      fd.append('college_id', prof.college_id || '');
      fd.append('branch_id', prof.branch_id || '');
      fd.append('semester', parseSemInteger(ex.semester || prof.semester));
      fd.append('Year', '2026');
      fd.append('year', '2026');
      fd.append('type', 'papers');
      fd.append('document_type', 'papers');
      fd.append('exam_type', ex.exam_type || 'THEORY');
      fd.append('title', titleVal);
      fd.append('description', 'Exam Question Paper uploaded via Exam Sync');
      fd.append('program', prof.program || 'b.tech');
      fd.append('csrf_token', window._csrfToken || '');

      const res = await fetch('/upload', { method: 'POST', headers: { 'X-Requested-With': 'XMLHttpRequest' }, body: fd });
      const data = await res.json();
      if (data && data.success) {
        if (ex.id) { sessionStorage.setItem('paper_uploaded_' + ex.id, '1'); ex.already_uploaded = true; ex.uploader_name = 'You'; }
        document.getElementById('examPaperStepC').style.display = 'none';
        document.getElementById('examPaperStepD').style.display = 'block';
      } else {
        alert(data.message || 'Upload failed. Please try again.');
        document.getElementById('examPaperStepC').style.display = 'none';
        document.getElementById('examPaperStepB').style.display = 'block';
      }
    }, 'image/jpeg', 0.82);
  } catch (err) {
    alert('Network or server error during upload.');
    document.getElementById('examPaperStepC').style.display = 'none';
    document.getElementById('examPaperStepB').style.display = 'block';
  }
}

document.addEventListener('DOMContentLoaded', function () {
  try {
    const firstCompleted = (window._timetableExams || []).find(e => e.is_completed && !e.already_uploaded);
    if (firstCompleted) {
      const seenKey = 'completed_exam_prompt_seen_' + firstCompleted.id;
      const uploadedKey = 'paper_uploaded_' + firstCompleted.id;
      if (!sessionStorage.getItem(seenKey) && !sessionStorage.getItem(uploadedKey)) {
        setTimeout(() => { openExamPaperUploadModal(firstCompleted.id); sessionStorage.setItem(seenKey, '1'); }, 1000);
      }
    }
  } catch (e) {}
});
